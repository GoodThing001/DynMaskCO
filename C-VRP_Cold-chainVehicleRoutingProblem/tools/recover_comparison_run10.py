"""Explicitly authorized recovery of the stopped run10 batch, never automatic."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import comparison_run10_remote as r

LOCAL=r.LOCAL/'recovery_r1'
REMOTE=r.REMOTE+'/recovery_r1'
WORK=r.REMOTE+'/recovery_preparation/workspace'


def prepare(c):
    plan=json.loads((r.LOCAL/'plan.json').read_text());start=json.loads((r.LOCAL/'started.json').read_text())
    deadline=dt.datetime.fromisoformat(start['utc'])+dt.timedelta(seconds=7200)
    manifest=r.m.query(c,"import pathlib,json,hashlib;w=pathlib.Path("+repr(WORK)+");d=w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS/alns';assert (d/'__init__.py').is_file();print(json.dumps({str(p.relative_to(w)):hashlib.sha256(p.read_bytes()).hexdigest() for p in d.rglob('*.py')}))")
    LOCAL.mkdir(exist_ok=False)
    for method in r.METHODS:
        for seed in [1000,1001,1002]:
            key=method+'_'+str(seed);cfg=json.loads((r.LOCAL/'budget'/key/'configuration.json').read_text())
            if method=='ALNS':cfg['source'].update(manifest)
            r.write(LOCAL/'budget'/key/'configuration.json',cfg)
    plan.update(workspace=WORK,entry=WORK+'/'+r.EXT.name+'/tools/run_dev72_unit.py',
        original_solve_deadline_utc=deadline.isoformat(),status='PLAN_ONLY_NOT_RESERVED_NOT_STARTED',
        retry_scope='only first ALNS unit retries a prior import failure; other71 units have never started',
        expected_new_configurations=3,exact_duplicate_configurations=15,
        original_failure='01_c207_1001_ALNS; ALNS legacy import path absent; no search or validation data read')
    r.write(LOCAL/'plan.json',plan)
    ledger=r.ledger_module();state=ledger.read(ledger.DEFAULT_LEDGER)
    counts={}
    for method in r.METHODS:
        b=state['buckets'][method+'|0'];new=0
        for seed in [1000,1001,1002]:
            cfg=ledger.read(LOCAL/'budget'/(method+'_'+str(seed))/'configuration.json');h=ledger.key(ledger.normalized(cfg))
            if not any(ledger.key(ledger.normalized(x['settings']))==h for group in [b['legacy'],b['reservations']] for x in group.values()):new+=1
        counts[method]=dict(current=ledger.used(b),proposed_new=new,after=ledger.used(b)+new,cap=12)
    r.write(LOCAL/'budget_plan.json',dict(status='NOT_RESERVED',counts=counts,MASKCO_budget_modified=False))
    print(json.dumps(dict(prepared=True,new=sum(x['proposed_new'] for x in counts.values()),deadline=deadline.isoformat(),not_started=True)))


def start(c):
    if (LOCAL/'started.json').exists():raise ValueError('This finite recovery has already started')
    plan=json.loads((LOCAL/'plan.json').read_text());deadline=dt.datetime.fromisoformat(plan['original_solve_deadline_utc'])
    remaining=int((deadline-dt.datetime.now(dt.timezone.utc)).total_seconds())
    if remaining<75:raise RuntimeError('Original7200s absolute deadline expired or insufficient; no extension')
    ledger=r.ledger_module();paths=ledger.discover();ledger.bootstrap(paths=paths);receipts=[]
    state=ledger.read(ledger.DEFAULT_LEDGER)
    needed=json.loads((LOCAL/'budget_plan.json').read_text())['counts']
    for method in r.METHODS:
        if ledger.used(state['buckets'][method+'|0'])+needed[method]['proposed_new']>12:
            raise RuntimeError('Current validation budget insufficient; no recovery launch')
    for method in r.METHODS:
        for seed in [1000,1001,1002]:
            folder=LOCAL/'budget'/(method+'_'+str(seed));cfg=ledger.read(folder/'configuration.json')
            result=ledger.reserve(cfg,folder/'receipt.json',paths=paths);receipts.append(result)
    (LOCAL/'ledger_snapshot.json').write_bytes(ledger.DEFAULT_LEDGER.read_bytes())
    for method in r.METHODS:
        for seed in [1000,1001,1002]:
            key=method+'_'+str(seed)
            for name in ['configuration.json','receipt.json']:r.upload(c,LOCAL/'budget'/key/name,REMOTE+'/budget/'+key+'/'+name)
    for name in ['ledger_snapshot.json','plan.json']:r.upload(c,LOCAL/name,REMOTE+'/'+name)
    py=r.m.OLD+'/envs/AttentionModel/bin/python';cmd=[py,'-B',WORK+'/'+r.EXT.name+'/tools/run_dev72_batch.py','--plan',REMOTE+'/plan.json']
    remaining=int((deadline-dt.datetime.now(dt.timezone.utc)).total_seconds())
    if remaining<75:raise RuntimeError('Original deadline reached during registration; do not launch')
    shell='\n'.join(['#!/bin/bash','ulimit -c 0',
        'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        'cd '+shlex.quote(WORK),'timeout --signal=INT --kill-after=30s '+str(remaining-30)+'s taskset -c '+str(plan['cpu'])+' '+shlex.join(cmd)+' > '+shlex.quote(REMOTE+'/batch.log')+' 2>&1',
        'code=$?','printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/batch.exit'),'exit "$code"'])
    (LOCAL/'batch_job.sh').write_text(shell+'\n',encoding='utf-8',newline='\n');r.upload(c,LOCAL/'batch_job.sh',REMOTE+'/batch_job.sh')
    r.write(LOCAL/'started.json',dict(command=cmd,cpu=plan['cpu'],utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        absolute_deadline=deadline.isoformat(),new_configurations=sum(not x['duplicate_configuration'] for x in receipts),
        duplicates=sum(x['duplicate_configuration'] for x in receipts),single_attempt=True))
    r.m.ssh.execute(c,'tmux new-session -d -s compare_run10_recovery_r1 bash '+shlex.quote(REMOTE+'/batch_job.sh'))
    print(json.dumps(dict(started=True,deadline=deadline.isoformat(),remaining_s=remaining)))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','start']);a=ap.parse_args()
    c,_=r.m.ssh.connect(r.ROOT/'.vscode/sftp.json')
    try:globals()[a.action](c)
    finally:c.close()
