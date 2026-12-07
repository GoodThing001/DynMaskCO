"""Start the isolated native-tail pilot once, or follow its registered session."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import sys

from pilot import ARMS, CASES

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/name) for name in ('round13','round15')]
from remote_readiness import connect, remote_python
from host_access import PYTHON, transport
from deploy_smoke import RESOURCE, mkdir

transport.LOCAL = HERE
REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/native_tail_pilot01')
SESSION = 'maskco_native_tail_pilot01'
VENDOR = '/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched01/vendor'


def write(path, data):
    path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')


def state(client):
    code = f'''import os,json,psutil,subprocess
from pathlib import Path
p=Path({str(REMOTE)!r})
def load(path):
    return json.loads(path.read_text()) if path.is_file() else None
workers=[]
for q in psutil.process_iter(['name','cmdline']):
    if q.pid!=os.getpid() and 'python' in (q.info['name'] or '').lower() and any({str(REMOTE)!r} in x for x in q.info['cmdline'] or []):
        workers.append(dict(pid=q.pid,cpu=q.cpu_affinity()))
print(json.dumps(dict(exists=p.exists(),state=load(p/'state.json'),exit_code=load(p/'chain.exit'),
    active=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,
    workers=workers,complete_blocks=sum((p/'matrix'/c/'complete.json').is_file() for c in {CASES!r}))))'''
    return json.loads(remote_python(client,code))


def resources(client):
    sample = json.loads(remote_python(client,RESOURCE))
    bound = remote_python(client,'''import os,json,psutil
bound=set()
for p in psutil.process_iter(['name']):
    if p.pid!=os.getpid() and 'python' in (p.info['name'] or '').lower():
        try:
            cpus=p.cpu_affinity()
            if len(cpus)<=8: bound.update(cpus)
        except (psutil.NoSuchProcess,psutil.AccessDenied):
            pass
print(json.dumps(sorted(bound)))''')
    sample['other_pinned_python_cpus'] = json.loads(bound)
    return sample


def launch(client, bundle, output):
    sample = resources(client)
    write(output/'resources.json',sample)
    bound = set(sample['other_pinned_python_cpus'])
    eligible = [r for r in sample['cores'] if r['max_sibling_load'] < 40 and not bound.intersection(r['siblings'])]
    if len(eligible)<2 or sample['available_ram_GiB']<4 or sample['free_disk_GiB']<2:
        raise RuntimeError('Two separate available physical cores and output space are required')
    cpus = [r['cpu'] for r in eligible[:2]]
    plan = dict(cpus=cpus,cases=CASES,arms=ARMS,seconds=60,prefix=58,seed=72319,confirmation_days_used=0)
    write(output/'launch_plan.json',plan)
    with client.open_sftp() as sftp:
        mkdir(sftp,REMOTE)
        for path in sorted(bundle.rglob('*')):
            if path.is_file():
                target = REMOTE/'bundle'/path.relative_to(bundle).as_posix()
                mkdir(sftp,target.parent)
                sftp.put(str(path),str(target))
        with sftp.file(str(REMOTE/'plan.json'),'w') as stream:
            stream.write(json.dumps(plan,indent=2)+'\n')
        command = ['env',f'PYTHONPATH={VENDOR}','JAX_PLATFORMS=cpu','CUDA_VISIBLE_DEVICES=',
                   'OMP_NUM_THREADS=1','OPENBLAS_NUM_THREADS=1','MKL_NUM_THREADS=1',
                   'taskset','-c',str(cpus[0]),PYTHON,'-B',str(REMOTE/'bundle/pilot_chain.py'),'--root',str(REMOTE)]
        script = '\n'.join(('#!/bin/bash','set +e',
            shlex.join(command)+' > '+shlex.quote(str(REMOTE/'chain.log'))+' 2>&1',
            'result_code=$?', 'printf "%s\\n" "$result_code" > '+shlex.quote(str(REMOTE/'chain.exit')),
            'exit "$result_code"',''))
        with sftp.file(str(REMOTE/'run.sh'),'w') as stream:
            stream.write(script)
    transport.remote_exec(client,shlex.join(['tmux','new-session','-d','-s',SESSION,'bash',str(REMOTE/'run.sh')]))
    write(output/'launch.json',dict(session=SESSION,remote=str(REMOTE),cpus=cpus))


def retrieve(client, output, full):
    with client.open_sftp() as sftp:
        attachments = ['plan.json','chain.log','chain.exit','state.json','build.log','resource_before_matrix.json']
        for stage, cases in [('smoke',CASES[:1]),('matrix',CASES)]:
            for case in cases:
                attachments.extend([f'{stage}/{case}.log',f'{stage}/{case}.exit'])
                if full:
                    attachments.extend(f'{stage}/{case}/{name}.json' for name in ('plan','complete',*ARMS))
        for name in attachments:
            target = output/name
            target.parent.mkdir(parents=True,exist_ok=True)
            try:
                sftp.get(str(REMOTE/name),str(target))
            except FileNotFoundError:
                if full:
                    raise


def main(args):
    args.output.mkdir(parents=True,exist_ok=False)
    with connect() as client:
        observed = state(client)
        write(args.output/'observed_before.json',observed)
        if args.mode=='launch':
            if observed['exists'] or observed['active'] or observed['workers']:
                raise RuntimeError('Follow the registered pilot instead of starting another')
            launch(client,args.bundle,args.output)
            observed = state(client)
        if args.mode=='pull' and ((observed['state'] or {}).get('status') != 'COMPLETE' or observed['exit_code']!=0):
            raise RuntimeError('Matrix completion and exit 0 are required for full retrieval')
        write(args.output/'observed.json',observed)
        if observed['exists']:
            retrieve(client,args.output,args.mode=='pull')
        print(json.dumps(observed))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('launch','poll','pull'),required=True)
    parser.add_argument('--bundle',type=Path,default=HERE/'bundle02')
    parser.add_argument('--output',type=Path,required=True)
    main(parser.parse_args())
