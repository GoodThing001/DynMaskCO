"""Three simultaneous, independently versioned, train-only CUDA experiments."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import posixpath
import shlex
import static_rrp_remote as ssh

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel'

def dump(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def start(c,settings,r):
    LOCAL.mkdir(parents=True,exist_ok=False)
    parent=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    probe='''import pathlib,subprocess,json,psutil,time
r=pathlib.Path(PARENT)
gpu=subprocess.check_output(['nvidia-smi','--id=1','--query-gpu=index,uuid,name,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True).strip().split(', ')
assert int(gpu[3])>18000 and int(gpu[4])<10,'The selected GPU is not idle; do not preempt'
guard=json.loads((r/'gpu_pilot_budget_guard_plan.json').read_text());rows=[]
for e in guard['entries']:
 if e['method'] not in ['AttentionModel','POMO','DeepACO']:continue
 p=psutil.Process(e['pid']);assert p.create_time()==e['created'] and p.cmdline()==e['command']
 cpu=int(e['command'][e['command'].index('--cpu')+1]);assert p.cpu_affinity()==[cpu]
 rows.append(dict(method=e['method'],cpu=cpu,deadline=e['deadline'],remaining_s=int(e['deadline']-time.time()),shares_owned_cpu_pid=p.pid))
assert len(rows)==3 and min(e['remaining_s'] for e in rows)>180
print(json.dumps(dict(gpu=gpu,rows=rows,available_memory_GB=psutil.virtual_memory().available/2**30,cpu_usage=psutil.cpu_percent(interval=2,percpu=True))))'''.replace('PARENT',repr(parent))
    resource=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(probe)))
    dump(LOCAL/'resource_at_start.json',resource)
    files=[EXT/'scripts/comparison_methods_gpu_v3/train_gpu.py']
    sources={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    plan=dict(schema='cuda-parallel-v3-train-only',remote=r,parent_payload=parent+'/payload.zip',
        parent_payload_sha256=hashlib.sha256((ROOT/'CC_Compare/results/ten_methods_20261021/run02/remote_payload.zip').read_bytes()).hexdigest(),
        source=sources,physical_gpu=1,maximum_gpus=1,additional_cpu_cores=0,aggregate_distinct_cpu_pool=[90,91,92,95],
        starts=16,fresh_seed=1000,author_bytes_read_only=True,formal_test_enabled=False,validation_allowed=False,
        original_deadlines_not_extended=True,parallel_wall_clock_budget=True,
        identity_warning='Independent GPU trajectory-batch recipe; never merge CPU and GPU epochs or claim exact backend resume',
        two_epoch_acceptance_required=True,conditional_extended_epochs=[20,50],resource=resource)
    allocations=[]
    for row in resource['rows']:
        method=row['method'];deadline=datetime.datetime.fromtimestamp(row['deadline'],datetime.timezone.utc).isoformat()
        cmd=[r+'/envs/'+method+'/bin/python','-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_gpu_v3/train_gpu.py',
            '--method',method,'--out',r+'/outputs/'+method,'--cpu',str(row['cpu']),'--starts','16','--seconds',str(row['remaining_s']-60),'--deadline-utc',deadline]
        allocations.append(dict(**row,command=cmd))
    plan['allocations']=allocations;dump(LOCAL/'sealed_launch_plan.json',plan)
    f=c.open_sftp()
    try:
        ssh.parents(f,posixpath.dirname(r));f.mkdir(r);f.mkdir(r+'/overlay')
        for p in files:
            relative=p.relative_to(ROOT).as_posix();dest=r+'/overlay/'+relative;ssh.parents(f,posixpath.dirname(dest))
            with f.file(dest,'wx') as x:x.write(p.read_bytes())
        with f.file(r+'/launch_plan.json','wx') as x:x.write(json.dumps(plan))
    finally:f.close()
    bootstrap='''import pathlib,json,hashlib,zipfile,subprocess,os,time,datetime,sys
r=pathlib.Path(REMOTE);plan=json.loads((r/'launch_plan.json').read_text());w=r/'workspace';w.mkdir();o=r/'outputs';o.mkdir()
parent=pathlib.Path(plan['parent_payload']);assert hashlib.sha256(parent.read_bytes()).hexdigest()==plan['parent_payload_sha256']
with zipfile.ZipFile(parent) as z:
 assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
 z.extractall(w)
manifest=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in manifest.items())
for n,h in plan['source'].items():
 blob=(r/'overlay'/n).read_bytes();assert hashlib.sha256(blob).hexdigest()==h
 dest=w/n;dest.parent.mkdir(parents=True,exist_ok=True)
 with dest.open('xb') as f:f.write(blob)
for n in manifest:
 if n.startswith(('CC_Compare/models/','MASKCO_code/')):os.chmod(w/n,0o444)
env=os.environ.copy();env.update(PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='1',CUBLAS_WORKSPACE_CONFIG=':4096:8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
for a in plan['allocations']:
 method=a['method'];venv=r/'envs'/method
 subprocess.run(['/home/hzeng/miniconda3/envs/MASKCO_env/bin/python','-B','-m','venv','--system-site-packages',str(venv)],check=True,env=env)
 with (o/(method+'_pip_freeze.txt')).open('x') as f:subprocess.run([str(venv/'bin/python'),'-B','-m','pip','freeze','--all'],stdout=f,check=True,env=env)
test="import torch,json;torch.set_num_threads(1);x=torch.randn(128,128,device='cuda',requires_grad=True);loss=(x@x.T).square().mean();loss.backward();torch.cuda.synchronize();assert torch.isfinite(x.grad).all() and x.grad.norm()>0;print(json.dumps(dict(torch=torch.__version__,cuda=torch.version.cuda,gpu=torch.cuda.get_device_name(0),gradient_norm=float(x.grad.norm()))))"
py=plan['allocations'][0]['command'][0]
with (o/'real_cuda_gradient.json').open('x') as f:subprocess.run(['taskset','-c','92',py,'-B','-c',test],stdout=f,check=True,env=env)
jobs=[]
for a in plan['allocations']:
 remaining=int(a['deadline']-time.time());assert remaining>120
 log=(o/(a['method']+'.log')).open('x')
 command=['timeout','-k','60s',str(remaining)+'s','taskset','-c',str(a['cpu']),*a['command']]
 p=subprocess.Popen(command,cwd=w,env=env,stdout=log,stderr=subprocess.STDOUT)
 jobs.append((a,p,log))
with (r/'started.json').open('x') as f:json.dump([dict(method=a['method'],pid=p.pid,command=a['command']) for a,p,_ in jobs],f,indent=2)
with (o/'resource_monitor.jsonl').open('x',buffering=1) as monitor:
 while jobs:
  raw=subprocess.check_output(['nvidia-smi','--id=1','--query-gpu=index,utilization.gpu,memory.used,memory.free,power.draw','--format=csv,noheader,nounits'],text=True).strip()
  row=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),gpu=raw,methods=[])
  for a,p,log in jobs[:]:
   progress=o/a['method']/'progress.json';state=json.loads(progress.read_text()) if progress.exists() else dict(method=a['method'],initializing=True)
   row['methods'].append(state)
   if p.poll() is not None:
    (o/(a['method']+'.exit')).write_text(str(p.returncode));log.close();jobs.remove((a,p,log))
  monitor.write(json.dumps(row)+'\\n')
  if jobs:time.sleep(10)
(r/'all.done').write_text('done')
'''.replace('REMOTE',repr(r))
    f=c.open_sftp()
    try:
        with f.file(r+'/bootstrap.py','wx') as x:x.write(bootstrap)
    finally:f.close()
    shell='CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 taskset -c 92 '+ssh.PYTHON+' -B '+shlex.quote(r+'/bootstrap.py')+' > '+shlex.quote(r+'/bootstrap.log')+' 2>&1'
    ssh.execute(c,'tmux new-session -d -s compare_gpu_v3_parallel '+shlex.quote(shell))
    dump(LOCAL/'remote_start.json',dict(remote=r,tmux='compare_gpu_v3_parallel',launched=True,processes=3,one_gpu=1,validation_started=False))
    print('Three independent CUDA train experiments dispatched in parallel')

def status(c,r,revision=1):
    code='''import pathlib,json,subprocess,psutil
r=pathlib.Path(REMOTE);revision=REVISION;folder='outputs_r2' if revision==2 else 'outputs';out=dict(revision=revision,done=(r/('r2_all.done' if revision==2 else 'all.done')).exists(),methods=[])
for m in ['AttentionModel','POMO','DeepACO']:
 p=r/folder/m;x=dict(method=m)
 for n in ['progress.json','acceptance.json','next_update_resume.json','failure.json','timeout.json']:
  q=p/n
  if q.exists():x[n]=json.loads(q.read_text())
 q=r/folder/(m+'.exit')
 if q.exists():x['exit']=q.read_text()
 out['methods'].append(x)
q=r/('r2_bootstrap.log' if revision==2 else 'bootstrap.log')
out['bootstrap_tail']=q.read_text()[-2000:] if q.exists() else None
out['gpu']=subprocess.getoutput('nvidia-smi --id=1 --query-gpu=index,name,utilization.gpu,memory.used,memory.free --format=csv,noheader')
out['owned_processes']=[]
for proc in psutil.process_iter(['pid','cmdline','status']):
 try:
  argv=proc.info['cmdline'] or []
  if any(x.startswith(str(r)+'/') for x in argv):out['owned_processes'].append(proc.info)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
out['private_envs']=[dict(method=m,ready=(r/'envs'/m/'bin/python').exists()) for m in ['AttentionModel','POMO','DeepACO']]
q=r/folder/'resource_monitor.jsonl'
if q.exists():
 raw=q.read_text();lines=raw.split(chr(92)+'n') if revision==1 else raw.splitlines();samples=[]
 for line in lines[-30:]:
  try:samples.append(json.loads(line))
  except json.JSONDecodeError:pass
 values=[float(x['gpu'].split(', ')[1]) for x in samples]
 out['gpu_recent_utilization']=dict(samples=len(values),mean=sum(values)/len(values) if values else None,maximum=max(values) if values else None)
print(json.dumps(out))'''.replace('REMOTE',repr(r)).replace('REVISION',str(revision))
    report=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dump(LOCAL/('status_r'+str(revision)+'_'+now+'.json'),report)
    compact=dict(revision=revision,done=report['done'],gpu=report['gpu'],recent_utilization=report.get('gpu_recent_utilization'),bootstrap_tail=report['bootstrap_tail'],methods=[],owned_processes=[dict(pid=x['pid'],status=x['status'],executable=(x['cmdline'] or [''])[0]) for x in report['owned_processes']],private_envs=report['private_envs'])
    for row in report['methods']:
        x={k:v for k,v in row.items() if k not in ['acceptance.json','next_update_resume.json']}
        if 'next_update_resume.json' in row:x['next_update_exact']=row['next_update_resume.json']['passed']
        if 'acceptance.json' in row:x['acceptance_passed']=row['acceptance.json']['passed']
        compact['methods'].append(x)
    print(json.dumps(compact))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','status-r2','mask-tests','mask-status','mask-tests-r2','mask-status-r2','mask-tests-deterministic','mask-status-deterministic','evidence-r2','source-r2']);a=p.parse_args()
    c,s=ssh.connect(ROOT/'.vscode/sftp.json')
    r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_gpu_v3_20261021/run01'
    try:
        if a.action=='start':start(c,s,r)
        elif a.action in ['mask-tests','mask-tests-r2','mask-tests-deterministic']:
            suffix='_deterministic' if a.action.endswith('-deterministic') else '_r2' if a.action.endswith('-r2') else ''
            files=[EXT/'scripts/comparison_methods_gpu_v3'/name for name in ['gpu_masks.py','rollout_gpu.py','train_gpu_r2.py','test_gpu_masks.py']]
            f=c.open_sftp();manifest={}
            try:
                for file in files:
                    relative=file.relative_to(ROOT).as_posix()
                    if file.name=='test_gpu_masks.py':relative=relative[:-3]+suffix+'.py'
                    target=r+'/workspace/'+relative;blob=file.read_bytes()
                    if file.name=='test_gpu_masks.py' and suffix=='_deterministic':blob=blob.replace(b'torch.set_num_threads(1);',b'torch.use_deterministic_algorithms(True);torch.set_num_threads(1);')
                    digest=hashlib.sha256(blob).hexdigest()
                    try:
                        with f.file(target) as x:existing=x.read()
                    except FileNotFoundError:
                        with f.file(target,'wx') as x:x.write(blob)
                    else:
                        if hashlib.sha256(existing).hexdigest()!=digest:raise ValueError('Never overwrite a deployed GPU source')
                    manifest[relative]=digest
                entry=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_gpu_v3/test_gpu_masks'+suffix+'.py'
                cmd=['timeout','360s','taskset','-c','95',r+'/envs/POMO/bin/python','-B',entry,'--out',r+'/outputs/gpu_mask_semantics'+suffix+'.json']
                script='\n'.join(['#!/bin/bash','set -u','export CUDA_VISIBLE_DEVICES=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
                    'cd '+shlex.quote(r+'/workspace'),' '.join(shlex.quote(x) for x in cmd)+' > '+shlex.quote(r+'/outputs/gpu_mask_semantics'+suffix+'.log')+' 2>&1',
                    'echo $? > '+shlex.quote(r+'/outputs/gpu_mask_semantics'+suffix+'.exit'),''])
                with f.file(r+'/gpu_mask_semantics'+suffix+'.sh','wx') as x:x.write(script)
            finally:f.close()
            dump(LOCAL/('gpu_mask_semantics'+suffix+'_start.json'),dict(command=cmd,source=manifest,additional_cpu_cores=0,shared_cpu=95))
            ssh.execute(c,'tmux new-session -d -s compare_gpu_v3_mask_tests'+suffix+' bash '+shlex.quote(r+'/gpu_mask_semantics'+suffix+'.sh'))
            print('GPU mask equality tests started on all 228 train case-conditions')
        elif a.action in ['mask-status','mask-status-r2','mask-status-deterministic']:
            suffix='_deterministic' if a.action.endswith('-deterministic') else '_r2' if a.action.endswith('-r2') else ''
            f=c.open_sftp()
            try:
                for name in ['gpu_mask_semantics'+suffix+ext for ext in ['.log','.exit','.json']]:
                    try:
                        with f.file(r+'/outputs/'+name) as x:raw=x.read().decode('utf-8')
                    except FileNotFoundError:continue
                    if name.endswith('.json'):
                        result=json.loads(raw);print(json.dumps({k:v for k,v in result.items() if k!='records'}))
                    else:print(name+': '+raw[-2500:])
                    local=LOCAL/name
                    if name!='gpu_mask_semantics.log' and not local.exists():local.write_text(raw,encoding='utf-8')
            finally:f.close()
        elif a.action=='source-r2':
            sources={}
            for method in ['AttentionModel','POMO','DeepACO']:
                identity=json.loads((LOCAL/'r2_initial_evidence_v2'/method/'identity.json').read_text(encoding='utf-8'))
                for relative,digest in identity['source'].items():
                    if relative in sources and sources[relative]!=digest:raise ValueError('Conflicting runtime source identities')
                    sources[relative]=digest
            target=LOCAL/'r2_source_at_run';target.mkdir(exist_ok=False);f=c.open_sftp()
            try:
                for relative,digest in sources.items():
                    from pathlib import PurePosixPath
                    rel=PurePosixPath(relative)
                    if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe source identity path')
                    dest=target/relative;dest.parent.mkdir(parents=True,exist_ok=True)
                    f.get(r+'/workspace/'+relative,str(dest))
                    if hashlib.sha256(dest.read_bytes()).hexdigest()!=digest:raise ValueError('Runtime source SHA differs: '+relative)
                for method in ['AttentionModel','POMO','DeepACO']:
                    f.get(r+'/outputs/'+method+'_pip_freeze.txt',str(target/(method+'_pip_freeze.txt')))
                f.get(r+'/workspace/CC_Compare/configs/SOURCE_PINS.json',str(target/'SOURCE_PINS.json'))
            finally:f.close()
            dump(LOCAL/'r2_source_manifest.json',dict(files=sources,source_snapshot_verified=True,parent_payload_sha256=json.loads((LOCAL/'sealed_launch_plan.json').read_text())['parent_payload_sha256']))
            print(json.dumps(dict(runtime_source_files_verified=len(sources),isolated_dependency_freezes=3)))
        elif a.action=='evidence-r2':
            folder=LOCAL/'r2_initial_evidence_v2';folder.mkdir(exist_ok=False);manifest={};f=c.open_sftp()
            try:
                for method in ['AttentionModel','POMO','DeepACO']:
                    dest=folder/method;dest.mkdir()
                    for name in ['identity.json','next_update_resume.json','interrupt_step1.pt']:
                        f.get(r+'/outputs_r2/'+method+'/'+name,str(dest/name))
                        manifest[str((dest/name).relative_to(LOCAL))]=hashlib.sha256((dest/name).read_bytes()).hexdigest()
                    report=json.loads((dest/'next_update_resume.json').read_text())
                    if manifest[str((dest/'interrupt_step1.pt').relative_to(LOCAL))]!=report['checkpoint_sha256']:raise ValueError('CUDA checkpoint SHA differs from actual next-step proof')
                    with f.file(r+'/outputs_r2/'+method+'/training.jsonl','rb') as x:prefix=x.readline()+x.readline()
                    (dest/'training_first_two.jsonl').write_bytes(prefix)
                    records=[json.loads(line) for line in prefix.decode('utf-8').splitlines()]
                    if len(records)!=2 or [x['update'] for x in records]!=[1,2]:raise ValueError('Two complete actual training rows required')
                    manifest[str((dest/'training_first_two.jsonl').relative_to(LOCAL))]=hashlib.sha256(prefix).hexdigest()
                    print(json.dumps(dict(method=method,next_update_exact=report['passed'],real_gradients=[x['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay'] for x in records],strict_routes=sum(len(x['scores']) for x in records))))
                for name in ['gpu_mask_semantics.log','gpu_mask_semantics_r2.log','gpu_mask_semantics_r2.json','real_cuda_gradient.json']:
                    f.get(r+'/outputs/'+name,str(folder/name))
            finally:f.close()
            dump(LOCAL/'r2_initial_evidence_manifest.json',dict(files=manifest,checkpoint_sha_matches_next_update_proof=True,formal_tests=False))
        else:status(c,r,2 if a.action=='status-r2' else 1)
    finally:c.close()
if __name__=='__main__':main()
