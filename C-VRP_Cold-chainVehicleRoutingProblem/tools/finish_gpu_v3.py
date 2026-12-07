"""Bounded GPU completion audit and SHA-verified retrieval, no training launch."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path,PurePosixPath
import shlex
import time
import static_rrp_remote as ssh

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel'
def write(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def start(c,r):
    f=c.open_sftp();manifest={}
    try:
        for name in ['audit_gpu_v3_delivery.py','plot_comparison_v2.py']:
            local=EXT/'tools'/name;relative='C-VRP_Cold-chainVehicleRoutingProblem/tools/'+name
            with f.file(r+'/workspace/'+relative,'wx') as x:x.write(local.read_bytes())
            manifest[relative]=hashlib.sha256(local.read_bytes()).hexdigest()
        script='''import pathlib,subprocess,time,os,json,hashlib,psutil
r=pathlib.Path(REMOTE);until=time.time()+10800
while not (r/'r2_all.done').exists():
 assert time.time()<until,'Bounded GPU training wait expired'
 time.sleep(20)
assert all((r/'outputs_r2'/(m+'.exit')).exists() for m in ['AttentionModel','POMO','DeepACO'])
idle=None
for attempt in range(30):
 u=psutil.cpu_percent(interval=3,percpu=True)
 for core in [95,90,92,91]:
  siblings=[int(x) for x in pathlib.Path('/sys/devices/system/cpu/cpu'+str(core)+'/topology/thread_siblings_list').read_text().strip().split(',')]
  if all(u[x]<5 for x in siblings):idle=core;break
 if idle is not None:break
 time.sleep(10)
assert idle is not None,'No idle core from the already owned four-core pool; do not preempt'
env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
py='/home/hzeng/envs/MASKCO_env/bin/python';tools=r/'workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools'
with (r/'gpu_delivery_resource.json').open('x') as f:json.dump(dict(cpu=idle,usage=u,trainers_must_exit_first=True),f)
with (r/'gpu_delivery_audit.log').open('x') as f:
 result=subprocess.run(['timeout','3600s','taskset','-c',str(idle),py,'-B',str(tools/'audit_gpu_v3_delivery.py'),'--root',str(r)],cwd=r/'workspace',env=env,stdout=f,stderr=subprocess.STDOUT)
(r/'gpu_delivery_audit.exit').write_text(str(result.returncode))
if result.returncode==0:
 with (r/'gpu_delivery_plot.log').open('x') as f:
  result=subprocess.run(['timeout','300s','taskset','-c',str(idle),py,'-B',str(tools/'plot_comparison_v2.py'),'--curves',str(r/'delivery/curves.json'),'--out',str(r/'delivery/figures')],cwd=r/'workspace',env=env,stdout=f,stderr=subprocess.STDOUT)
 (r/'gpu_delivery_plot.exit').write_text(str(result.returncode))
files={}
for base in [r/'outputs',r/'outputs_r2',r/'delivery']:
 if base.exists():
  for p in base.rglob('*'):
   if p.is_file() and not p.is_symlink() and 'matplotlib_cache' not in p.parts:files[str(p.relative_to(r))]=hashlib.sha256(p.read_bytes()).hexdigest()
for p in r.iterdir():
 if p.is_file() and p.suffix in ['.json','.log','.exit'] and p.name!='gpu_output_manifest.json':files[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
with (r/'gpu_output_manifest.json').open('x') as f:json.dump(dict(files=files),f,indent=2)
(r/'gpu_delivery.done').write_text('done')
'''.replace('REMOTE',repr(r))
        with f.file(r+'/gpu_delivery_bootstrap.py','wx') as x:x.write(script)
    finally:f.close()
    command='PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 95 '+ssh.PYTHON+' -B '+shlex.quote(r+'/gpu_delivery_bootstrap.py')+' > '+shlex.quote(r+'/gpu_delivery_bootstrap.log')+' 2>&1'
    ssh.execute(c,'tmux new-session -d -s compare_gpu_v3_delivery '+shlex.quote(command))
    write(LOCAL/'gpu_delivery_start.json',dict(remote=r,command=command,source=manifest,maximum_wait_training_s=10800,maximum_audit_s=3600,formal_tests=False))
    print('Bounded GPU completion replay/figures pipeline started')

def status(c,r):
    code='''import pathlib,json
r=pathlib.Path(REMOTE);out=dict(done=(r/'gpu_delivery.done').exists(),training_done=(r/'r2_all.done').exists())
for name in ['gpu_delivery_audit.exit','gpu_delivery_plot.exit','gpu_delivery_bootstrap.log','gpu_delivery_audit.log']:
 p=r/name
 if p.exists():out[name]=p.read_text()[-1500:]
print(json.dumps(out))'''.replace('REMOTE',repr(r))
    return json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))

def pull(c,r):
    f=c.open_sftp();verified={}
    try:
        with f.file(r+'/gpu_output_manifest.json') as x:manifest=json.loads(x.read())
        write(LOCAL/'gpu_remote_output_manifest.json',manifest)
        for relative,digest in manifest['files'].items():
            rel=PurePosixPath(relative)
            if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe GPU delivery path')
            if rel.suffix=='.pt' and rel.name not in ['interrupt_step1.pt','epoch2.pt','epoch20.pt','epoch50.pt','recovery.pt','timeout.pt','degenerate.pt']:continue
            target=LOCAL/'remote'/relative;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise ValueError('Never overwrite existing GPU delivery: '+str(target))
            f.get(r+'/'+relative,str(target))
            if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:raise ValueError('GPU delivery SHA differs: '+relative)
            verified[relative]=digest
    finally:f.close()
    write(LOCAL/'gpu_verified_download_manifest.json',dict(files=verified,all_selected_sha_matched=True,other_checkpoints_retained_on_server=True))
    if int((LOCAL/'remote/gpu_delivery_audit.exit').read_text()) or int((LOCAL/'remote/gpu_delivery_plot.exit').read_text()):raise RuntimeError('GPU independent replay or plot failed; raw evidence retained')
    summary=json.loads((LOCAL/'remote/delivery/gpu_training_summary.json').read_text(encoding='utf-8'))
    for branch in summary['branches']:
        for key in ['evidence']:
            branch[key]=str(LOCAL/'remote'/branch[key][len(r)+1:])
        for cp in branch['checkpoints']:cp['path']=str(LOCAL/'remote'/cp['path'][len(r)+1:])
    summary['independent_replay_complete']=True
    write(LOCAL/'gpu_training_summary.json',summary)
    print(json.dumps(dict(downloads=len(verified),strict_routes_replayed=summary['strict_routes_replayed'])))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','pull','collect','repair-idle-wait']);a=p.parse_args()
    if a.action=='collect':write(LOCAL/'gpu_collector_started.json',dict(pid=__import__('os').getpid(),command=['python','-B',*__import__('sys').argv],bounded_wait_s=18000))
    until=time.monotonic()+18000
    while True:
        c,s=ssh.connect(ROOT/'.vscode/sftp.json');r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_gpu_v3_20261021/run01'
        try:
            if a.action=='start':start(c,r);return
            if a.action=='repair-idle-wait':
                code='''import pathlib,psutil,json,signal,hashlib
r=pathlib.Path(REMOTE);assert not (r/'delivery').exists(),'Cannot alter a started audit'
expected=['/home/hzeng/envs/MASKCO_env/bin/python','-B',str(r/'gpu_delivery_bootstrap.py')];found=[]
for p in psutil.process_iter(['pid','cmdline']):
 try:
  if p.info['cmdline']==expected:found.append(p)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert len(found)==1,'Expected only the owned waiting audit helper'
old=(r/'gpu_delivery_bootstrap.py').read_text();new=old.replace('for attempt in range(30):','while time.time()<until:');assert old!=new
with (r/'gpu_delivery_bootstrap_r2.py').open('x') as f:f.write(new)
with (r/'gpu_delivery_wait_revision.json').open('x') as f:json.dump(dict(old_pid=found[0].pid,reason='Wait for an idle owned CPU until the existing finite deadline, instead of giving up after 30 probes',
 old_source_sha256=hashlib.sha256(old.encode()).hexdigest(),new_source_sha256=hashlib.sha256(new.encode()).hexdigest(),GPU_training_stopped=False),f,indent=2)
found[0].send_signal(signal.SIGTERM)
print('Owned idle-wait helper revised before any audit; GPU workers unaffected')'''.replace('REMOTE',repr(r))
                print(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
                shell='PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 95 '+ssh.PYTHON+' -B '+shlex.quote(r+'/gpu_delivery_bootstrap_r2.py')+' > '+shlex.quote(r+'/gpu_delivery_bootstrap_r2.log')+' 2>&1'
                ssh.execute(c,'tmux new-session -d -s compare_gpu_v3_delivery_r2 '+shlex.quote(shell));return
            if a.action=='pull':pull(c,r);return
            report=status(c,r);print(json.dumps(report),flush=True)
            if a.action=='status':return
            if report['done']:pull(c,r);return
        finally:c.close()
        if time.monotonic()>=until:raise TimeoutError('Finite GPU delivery collector deadline expired')
        time.sleep(55)
if __name__=='__main__':main()
