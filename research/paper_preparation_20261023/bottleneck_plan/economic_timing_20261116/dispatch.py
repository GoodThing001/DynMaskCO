"""Submit the registered campaign once and close each conditional branch."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import traceback

ROOT=Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n')


def now():
    return dt.datetime.now(dt.timezone.utc)


def remaining():
    auth=read(ROOT/'authorization.json')
    return (dt.datetime.fromisoformat(auth['deadline_utc'])-now()).total_seconds()


def event(name,**data):
    record=dict(utc=now().isoformat(),event=name,**data)
    with (ROOT/'execution_events.jsonl').open('a',encoding='utf8') as stream:
        stream.write(json.dumps(record,ensure_ascii=False)+'\n')
    print(json.dumps(record,ensure_ascii=False),flush=True)


def run(relative,*args):
    event('stage_controller_start',controller=relative,args=args,remaining_s=remaining())
    subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/relative),*args],check=True,cwd=ROOT)


def finish(decision,status='COMPLETE',error=None):
    auth=read(ROOT/'authorization.json')
    used=(now()-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    stages={}
    for name,path in [('A','screen/probe/summary.json'),('B','online/dev/summary.json'),('C','online/confirm/summary.json')]:
        folder=(ROOT/path).parent
        stages[name]=read(ROOT/path) if (ROOT/path).exists() else {
            'status':'NOT_COMPLETE' if (folder/'phase_start.json').exists() else 'NOT_RUN'}
    close=dict(status=status,decision=decision,closed_utc=now().isoformat(),wall_used_s=used,
               remaining_s=max(0,remaining()),stage_status={k:v['status'] for k,v in stages.items()},
               completed=sum(v.get('valid',0) for v in stages.values()),
               completed_count_is_lower_bound=any(v['status']=='NOT_COMPLETE' for v in stages.values()),
               independent_confirmation=stages['C'].get('decision',stages['C']['status']),
               method_final=False,publication_ready=False,error=error)
    save(ROOT/'campaign_close.json',close)
    event('campaign_closed',**close)
    subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'write_results.py')],check=True,cwd=ROOT)


def main():
    auth=read(ROOT/'authorization.json')
    if (auth['status'],auth['wall_s'])!=('AUTHORIZED',18000):
        raise PermissionError('The current campaign authorization is required')
    if (ROOT/'campaign_start.json').exists():
        raise RuntimeError('Campaign already submitted; observe the same existing controller')
    if remaining()<18000-3300:
        raise TimeoutError('Preparation allowance expired before submission')
    if read(ROOT/'preflight.json')['status']!='PASS':
        raise RuntimeError('Local acceptance and budget preflight required')
    save(ROOT/'campaign_start.json',dict(utc=now().isoformat(),remaining_s=remaining()))
    try:
        run('screen/dispatch.py')
        screen=read(ROOT/'screen/probe/summary.json')
        if screen['status']!='COMPLETE':
            finish('NOT_COMPLETE','NOT_COMPLETE'); return
        selected=screen['selected']
        if selected not in ('CORE','FULL'):
            raise ValueError('Unregistered component selected')
        save(ROOT/'online/selected.json',dict(component=selected,source='screen/probe/summary.json',
             selection_contrast='CORE_SPLIT-FULL_SPLIT'))
        if remaining()<6600+5400+300:
            finish('STOP_BUDGET_BEFORE_DEVELOPMENT'); return
        run('online/dispatch.py','dev')
        dev=read(ROOT/'online/dev/summary.json')
        if dev['status']!='COMPLETE':
            finish('NOT_COMPLETE','NOT_COMPLETE'); return
        if dev['decision']!='RUN_CONFIRMATION':
            finish(dev['decision']); return
        if remaining()<5400+300:
            finish('STOP_BUDGET_BEFORE_CONFIRMATION'); return
        run('online/dispatch.py','confirm')
        confirm=read(ROOT/'online/confirm/summary.json')
        finish(confirm['decision'],confirm['status'])
    except BaseException:
        error=traceback.format_exc()
        event('controller_exception',error=error)
        if not (ROOT/'campaign_close.json').exists():
            finish('NOT_COMPLETE','NOT_COMPLETE',error)
        raise


if __name__=='__main__':
    if len(sys.argv)>1:
        raise ValueError('Use the campaign controller without phase arguments')
    main()
