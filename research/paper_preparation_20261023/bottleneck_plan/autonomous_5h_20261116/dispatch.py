"""Single-submission conditional execution of the approved scheduling study."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import traceback

ROOT=Path(__file__).resolve().parent
def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def now(): return dt.datetime.now(dt.timezone.utc)
def save(path,value):
    with path.open('x',encoding='utf-8') as f: json.dump(value,f,ensure_ascii=False,indent=2)
def remaining(): return (dt.datetime.fromisoformat(read(ROOT/'authorization.json')['deadline_utc'])-now()).total_seconds()
def event(kind,**kwargs):
    row=dict(utc=now().isoformat(),event=kind,**kwargs)
    with (ROOT/'execution_events.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)


def finish(decision,status='COMPLETE',error=None):
    auth=read(ROOT/'authorization.json')
    states={}
    for phase in ('screen','dev','confirm'):
        p=ROOT/'online'/phase/'summary.json'
        states[phase]=read(p)['status'] if p.exists() else ('NOT_COMPLETE' if (p.parent/'phase_start.json').exists() else 'NOT_RUN')
    result=dict(status=status,decision=decision,stage_status=states,closed_utc=now().isoformat(),
        wall_used_s=(now()-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds(),remaining_s=max(0,remaining()),
        error=error,method_final=False,publication_ready=False)
    save(ROOT/'campaign_close.json',result);event('campaign_closed',**result)
    subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'write_results.py')],cwd=ROOT,check=True)


def main():
    auth=read(ROOT/'authorization.json');budget=read(ROOT/'budget_request.json')
    if (auth['status'],auth['token'],auth['wall_s'])!=('AUTHORIZED','USER_AUTONOMOUS_5H_20261116',18000):
        raise PermissionError('Approved bounded execution required')
    if (ROOT/'campaign_start.json').exists(): raise RuntimeError('Already submitted; observe existing campaign')
    if remaining()<18000-2600: raise TimeoutError('Preparation allowance expired')
    if read(ROOT/'preflight.json')['status']!='PASS': raise RuntimeError('Preflight required')
    save(ROOT/'campaign_start.json',dict(utc=now().isoformat(),remaining_s=remaining()))
    try:
        phases=('screen','dev','confirm')
        for i,phase in enumerate(phases):
            if remaining()<sum(budget['stages'][p]['wall_s'] for p in phases[i:])+600:
                finish('STOP_BUDGET_BEFORE_'+phase.upper());return
            event('stage_controller_start',phase=phase,remaining_s=remaining())
            subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'online/dispatch.py'),phase],cwd=ROOT,check=True)
            result=read(ROOT/'online'/phase/'summary.json')
            if result['status']!='COMPLETE': finish('NOT_COMPLETE','NOT_COMPLETE');return
            subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'update_tree.py'),phase],cwd=ROOT,check=True)
            expected={'screen':'RUN_DEVELOPMENT','dev':'RUN_CONFIRMATION','confirm':'CONFIRMATION_SUPPORTED'}[phase]
            if result['decision']!=expected or phase=='confirm': finish(result['decision']);return
            if phase=='screen':
                if result['selected'] not in ('RR_RESERVE','REHEAT'): raise ValueError('Invalid selected policy')
                save(ROOT/'online/selected.json',dict(variant=result['selected'],component='FULL',feedback='RESET_BOTH'))
    except BaseException:
        error=traceback.format_exc();event('controller_exception',error=error)
        if not (ROOT/'campaign_close.json').exists(): finish('NOT_COMPLETE','NOT_COMPLETE',error)
        raise


if __name__=='__main__': main()
