"""Resource-only admission queue for already preregistered jobs. Never restart a started job."""
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime,timezone
import static_profit_remote as base


def main():
    directory=base.EXT/'results/static_delivery/algorithm_crossfold_20261021'
    plan=json.loads((base.EXT/'configs/static_delivery/crossfold_prereg_v1.json').read_text(encoding='utf-8'))
    if (directory/'corrective_runtime_v2.json').exists():
        plan=json.loads((directory/'corrective_runtime_v2.json').read_text(encoding='utf-8'))
    queue_name='admission_queue_v2.json' if 'excluded_jobs' in plan else 'admission_queue.json'
    (directory/(queue_name+'.pid.json')).write_text(json.dumps(dict(pid=os.getpid(),started_utc=datetime.now(timezone.utc).isoformat())),encoding='utf-8')
    started=time.monotonic();events=[];pending=[j for j in plan['jobs'] if j['phase']=='pipeline']
    while pending and time.monotonic()-started<7200:
        client,settings=base.ssh.connect(base.ROOT/'.vscode/sftp.json')
        try:
            info=base.resource_probe(client);own_gpus=set();active_cores=set();sftp=client.open_sftp()
            for p in (base.EXT/'results/static_delivery/algorithm_dev_20261021/remote').glob('dev*/started.json'):
                r=json.loads(p.read_text(encoding='utf-8'));remote=base.paths(settings,p.parent.name)[0]
                try:sftp.stat(remote+'/run.exit')
                except FileNotFoundError:
                    active_cores.update(r['cores'])
                    if r.get('gpu_index') is not None:own_gpus.add(r['gpu_index'])
            sftp.close()
            idle=[i for i in info['affinity'] if i<92 and i not in active_cores and info['cpu_percent'][i]<10]
            eligible=[]
            for line in info['gpu_summary'].strip().splitlines():
                gpu=line.split(', ')
                if int(gpu[0]) not in own_gpus and '5090' in gpu[1] and float(gpu[4])>=16000 and float(gpu[5])<=30:eligible.append(int(gpu[0]))
        finally:client.close()
        for job in pending[:]:
            local=base.EXT/'results/static_delivery/algorithm_dev_20261021/remote'/job['label']
            if (local/'started.json').exists():pending.remove(job)
        if pending and eligible and len(idle)>=4:
            job=pending[0];gpu=eligible[0]
            command=[sys.executable,'-B',str(Path(__file__).with_name('static_profit_crossfold_remote.py')),
                'start','--label',job['label'],'--phase','pipeline','--fold',str(job['fold']),'--gpu-index',str(gpu)]
            result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
            event=dict(utc=datetime.now(timezone.utc).isoformat(),job=job['label'],gpu=gpu,
                admission_exit=result.returncode,stdout=result.stdout,stderr=result.stderr,
                basis='resource only; no validation outcomes inspected')
            events.append(event)
            if result.returncode==0:
                pending.remove(job);print(json.dumps(dict(started=job['label'],fold=job['fold'],gpu=gpu)),flush=True)
            elif (local/'stage.json').exists():
                # Failure after staging requires inspection, never automatic restaging/retry.
                break
        (directory/queue_name).write_text(json.dumps(dict(events=events,pending=[j['label'] for j in pending],
            elapsed_s=time.monotonic()-started,last_probe=info,no_result_based_selection=True),indent=2),encoding='utf-8')
        if pending:time.sleep(30)
    print(json.dumps(dict(queue_complete=not pending,pending=[j['label'] for j in pending])),flush=True)


if __name__=='__main__':main()
