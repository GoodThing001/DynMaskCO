"""Single bounded sequential execution of the registered 72 independent units."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=json.loads(a.plan.read_text());root=a.plan.parent;began=time.monotonic();deadline=began+7200
    def dump(name,value):
        (root/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    with (root/'batch_started.json').open('x') as f:
        json.dump(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),cpu=plan['cpu'],seconds=7200,units=72,single_attempt=True),f)
    import psutil
    psutil.Process().cpu_affinity([plan['cpu']]);psutil.cpu_percent(percpu=True)
    completed=[];initials={};status='COMPLETE';fatal=None
    for task in plan['tasks']:
        remaining=deadline-time.monotonic()
        if remaining<75:
            status='BATCH_TIME_LIMIT';break
        name=task['unit_id'];out=root/'units'/name
        cfg=root/'budget'/task['configuration_key']/'configuration.json'
        receipt=cfg.with_name('receipt.json');ledger=root/'ledger_snapshot.json'
        cmd=[task['python'],'-B',plan['entry'],'--configuration',str(cfg),'--receipt',str(receipt),
            '--ledger-snapshot',str(ledger),'--case',task['case'],'--out',str(out),'--cpu',str(plan['cpu'])]
        if task.get('checkpoint'):cmd+=['--checkpoint',task['checkpoint']]
        dump('current_unit.json',dict(task=task,command=cmd,started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),batch_elapsed_s=time.monotonic()-began))
        env=dict(os.environ,CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',PYTHONHASHSEED=str(task['seed']))
        log=root/'logs'/(name+'.log');log.parent.mkdir(exist_ok=True)
        start=time.monotonic();code=None
        with log.open('x') as f:
            proc=subprocess.Popen(cmd,cwd=plan['workspace'],env=env,stdout=f,stderr=subprocess.STDOUT)
            try:code=proc.wait(timeout=min(180,remaining-10))
            except subprocess.TimeoutExpired:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
                code=124
        elapsed=time.monotonic()-start
        result=json.loads((out/'result.json').read_text()) if (out/'result.json').exists() else None
        record=dict(task=task,command=cmd,exit=code,process_wall_s=elapsed,
            status=result['status'] if result else 'UNIT_RUNTIME_TIMEOUT' if code==124 else 'ENTRY_FAILURE',
            eligible=result.get('eligible_primary_result',False) if result else False,
            cpu_usage_percent_shared=psutil.cpu_percent(percpu=True)[plan['cpu']],
            memory_available_bytes=psutil.virtual_memory().available,utc=dt.datetime.now(dt.timezone.utc).isoformat())
        if code==70:
            status='COMMON_ENTRY_FAILURE';fatal=json.loads((out/'common_failure.json').read_text())
        elif code not in [0,124]:
            status='COMMON_PROCESS_FAILURE';fatal=dict(unit=name,exit=code)
        if result and result.get('initial'):
            score=result['initial']['net_benefit_U'];old=initials.setdefault(task['case'],score)
            if abs(score-old)>1e-7:
                status='COMMON_INITIALIZER_MISMATCH';fatal=dict(case=task['case'],expected=old,actual=score,unit=name)
        completed.append(record)
        with (root/'unit_events.jsonl').open('a') as f:f.write(json.dumps(record)+'\n');f.flush()
        dump('progress.json',dict(completed=len(completed),total=72,eligible=sum(x['eligible'] for x in completed),status=status,
            elapsed_s=time.monotonic()-began,last_unit=name))
        print(json.dumps(dict(completed=len(completed),unit=name,status=record['status'],eligible=record['eligible'],batch_status=status)),flush=True)
        if fatal:break
    if len(completed)<72 and status=='COMPLETE':status='NOT_COMPLETE'
    dump('batch_complete.json',dict(status=status,units_attempted=len(completed),units_total=72,
        eligible_units=sum(x['eligible'] for x in completed),elapsed_s=time.monotonic()-began,
        fatal=fatal,formal_test_enabled=False,automatic_retries=0,utc=dt.datetime.now(dt.timezone.utc).isoformat()))


if __name__=='__main__':main()
