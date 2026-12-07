"""Run one bounded mechanism campaign and its registered conditional stages."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def now():
    return dt.datetime.now(dt.timezone.utc)


def remaining():
    return (dt.datetime.fromisoformat(read(ROOT/'authorization.json')['deadline_utc'])-now()).total_seconds()


def event(name, **data):
    row = dict(utc=now().isoformat(), event=name, **data)
    with (ROOT/'execution_events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    print(json.dumps(row, ensure_ascii=False), flush=True)


def run(relative, *args):
    event('stage_controller_start', controller=relative, args=args, remaining_s=remaining())
    subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT/relative), *args],
                   cwd=ROOT, check=True)


def finish(decision, status='COMPLETE', error=None):
    stages = {}
    for name, relative in [('A','mechanism/probe'), ('B','online/dev'), ('C','online/confirm')]:
        folder = ROOT/relative
        stages[name] = read(folder/'summary.json') if (folder/'summary.json').exists() else dict(
            status='NOT_COMPLETE' if (folder/'phase_start.json').exists() else 'NOT_RUN')
    closed = now()
    auth = read(ROOT/'authorization.json')
    receipt = dict(status=status, decision=decision, closed_utc=closed.isoformat(),
        wall_used_s=(closed-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds(),
        remaining_s=max(0,remaining()), stage_status={k:v['status'] for k,v in stages.items()},
        selected_feedback=stages['A'].get('selected'),
        independent_confirmation=stages['C'].get('decision', stages['C']['status']),
        method_final=False, publication_ready=False, error=error)
    save(ROOT/'campaign_close.json', receipt)
    event('campaign_closed', **receipt)
    subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT/'write_results.py')], check=True, cwd=ROOT)


def main():
    auth = read(ROOT/'authorization.json')
    if (auth['status'],auth['token'],auth['wall_s']) != ('AUTHORIZED','AUTHORIZE_ECONOMIC_FEEDBACK_RESUME03_20261116',18880):
        raise PermissionError('Current bounded execution authorization required')
    if (ROOT/'campaign_start.json').exists():
        raise RuntimeError('Already submitted: observe the same existing campaign')
    if remaining() < 18880-700:
        raise TimeoutError('Preparation allowance expired')
    if read(ROOT/'preflight.json')['status'] != 'PASS':
        raise RuntimeError('Local semantics and budget acceptance required')
    save(ROOT/'campaign_start.json', dict(utc=now().isoformat(), remaining_s=remaining()))
    try:
        run('mechanism/dispatch.py')
        mechanism = read(ROOT/'mechanism/probe/summary.json')
        if mechanism['status'] != 'COMPLETE':
            finish('NOT_COMPLETE','NOT_COMPLETE'); return
        if mechanism['decision'] != 'RUN_DEVELOPMENT':
            finish(mechanism['decision']); return
        if mechanism['selected'] not in ('ARCHIVE_ONLY','BEST_ONLY'):
            raise ValueError('Unregistered feedback selection')
        save(ROOT/'online/selected.json', dict(component='FULL', feedback=mechanism['selected'],
            source='mechanism/probe/summary.json'))
        if remaining() < 6700+5600+500:
            finish('STOP_BUDGET_BEFORE_DEVELOPMENT'); return
        run('online/dispatch.py','dev')
        dev = read(ROOT/'online/dev/summary.json')
        if dev['status'] != 'COMPLETE':
            finish('NOT_COMPLETE','NOT_COMPLETE'); return
        if dev['decision'] != 'RUN_CONFIRMATION':
            finish(dev['decision']); return
        if remaining() < 5600+500:
            finish('STOP_BUDGET_BEFORE_CONFIRMATION'); return
        run('online/dispatch.py','confirm')
        confirm = read(ROOT/'online/confirm/summary.json')
        finish(confirm['decision'],confirm['status'])
    except BaseException:
        error = traceback.format_exc()
        event('controller_exception', error=error)
        if not (ROOT/'campaign_close.json').exists():
            finish('NOT_COMPLETE','NOT_COMPLETE',error)
        raise


if __name__ == '__main__':
    if len(sys.argv) > 1:
        raise ValueError('Campaign controller takes no phase arguments')
    main()
