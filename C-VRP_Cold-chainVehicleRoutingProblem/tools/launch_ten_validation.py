"""Own bounded, independent local validation processes with precharged budgets."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT,EXTENSION_ROOT as EXT
STUDY=ROOT/'CC_Compare/results/ten_methods_20261021/run01'
METHODS=['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8')

def main():
    rows=[]
    for method in METHODS:
        train=STUDY/method/'train_full38';complete=json.loads((train/'training_complete.json').read_text())
        history=json.loads((train/'training_history.json').read_text())
        assert complete['steps']==38 and len(set(r['case'] for r in history))==38
        assert complete['checkpoint_sha256']==sha(train/'checkpoint.pt')
        rows.append(dict(method=method,checkpoint=str(train/'checkpoint.pt'),sha256=sha(train/'checkpoint.pt')))
    # A fixed final epoch across methods, never a best-of-validation selection.
    seal=STUDY/'complete_epoch_selection_before_validation.json'
    if seal.exists():raise ValueError('fresh launcher required; do not restart an existing panel')
    save(seal,dict(selection='fixed complete train epoch 38; independent of validation score',rows=rows,test_enabled=False))
    load=psutil.cpu_percent(interval=2,percpu=True)
    available=psutil.Process().cpu_affinity()
    idle=sorted((i for i in available if load[i]<30),key=lambda i:load[i])
    if len(idle)<6:raise RuntimeError('need six idle local CPU cores; no other process will be stopped')
    cores=idle[:6]
    save(STUDY/'local_validation_resource_probe.json',dict(cpu_percent=load,assigned=cores,
        available_memory_GB=psutil.virtual_memory().available/2**30,
        backend='explicit CPU',threads_per_method=1,maximum_concurrent_methods=6))
    procs=[]
    for method,cpu in zip(METHODS,cores):
        env=STUDY/'envs'/method/'Scripts/python.exe'
        receipt=STUDY/'budget'/(method+'_full38.json')
        train=STUDY/method/'train_full38'
        subprocess.run([sys.executable,'-B',str(EXT/'scripts/comparison_methods/validation_registry.py'),
            '--method',method,'--checkpoint',str(train/'checkpoint.pt'),'--out',str(receipt),
            '--study',str(STUDY/'budget')],check=True)
        out=STUDY/method/'validation_full38'
        cmd=[str(env),'-B',str(EXT/'scripts/comparison_methods/run_construct.py'),'validation',
            '--method',method,'--out',str(out),'--checkpoint',str(train/'checkpoint.pt'),
            '--budget-receipt',str(receipt),'--device','cpu','--cpu',str(cpu),'--seconds','60',
            '--starts','4','--fold','0','--seed','1000']
        save(STUDY/method/'validation_full38_command.json',dict(command=cmd,timeout_s=400,cpu=cpu))
        log=(STUDY/method/'validation_full38.log').open('x',encoding='utf-8')
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        procs.append((method,proc,log,time.perf_counter()))
    finished={}
    while len(finished)<len(procs):
        for method,proc,log,start in procs:
            if method in finished:continue
            code=proc.poll()
            if code is None and time.perf_counter()-start>400:
                proc.kill();proc.wait();code=124
            if code is not None:
                log.close();finished[method]=dict(exit_code=code,elapsed_s=time.perf_counter()-start)
                save(STUDY/'complete_epoch_process_status.json',finished)
                print(json.dumps(dict(method=method,**finished[method])),flush=True)
        time.sleep(1)
    return int(any(v['exit_code'] for v in finished.values()))

if __name__=='__main__':sys.exit(main())
