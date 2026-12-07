"""Fresh owned stage3 workspace and dynamically chosen idle physical CPU cores."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import stat
import zipfile
import static_rrp_remote as ssh

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run04_cpu_resume'
METHODS=['AttentionModel','POMO','DeepACO','CaR']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)

RESOURCE_CODE='''import os,pathlib,psutil,json,subprocess,shutil,time
samples=[psutil.cpu_percent(interval=1,percpu=True) for _ in range(3)]
u=[max(s[i] for s in samples) for i in range(len(samples[0]))]
groups={};blocked=set();resident=[]
for p in psutil.process_iter(['pid','name']):
 try:
  if not p.exe():continue  # Per-CPU kernel workers do not reserve user compute cores.
  af=p.cpu_affinity()
  if len(af)<=4:
   blocked.update(af);resident.append(dict(pid=p.pid,name=p.info['name'],affinity=af))
 except (psutil.AccessDenied,psutil.NoSuchProcess):pass
for i in sorted(os.sched_getaffinity(0)):
 t=pathlib.Path('/sys/devices/system/cpu/cpu'+str(i)+'/topology')
 groups.setdefault(((t/'physical_package_id').read_text().strip(),(t/'core_id').read_text().strip()),[]).append(i)
idle=[max(x) for x in groups.values() if all(u[i]<5 and i not in blocked for i in x)]
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,memory.used,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True).stdout
print(json.dumps(dict(utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),physical_cores=len(groups),logical_cores=len(u),idle_candidates=idle,selected_cores=idle[-4:],usage=u,narrow_affinity_processes=resident,memory_available=psutil.virtual_memory().available,disk_free=shutil.disk_usage('/home/hzeng').free,gpu=gpu)))'''

def remote(settings):return settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume'
def old(settings):return settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
def prepare():
    LOCAL.mkdir(parents=True,exist_ok=False)
    decision=json.loads((LOCAL.parent/'review02/next_stage_decision.json').read_text(encoding='utf-8'))
    plan=dict(schema='comparison-stage3-cpu-resume-v1',utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),cpu_resume=decision['cpu_resume'],new_limit_s=28800,includes=['restore proof','training','fixed train panels'],target_cursor=11400,epoch_tasks=228,maximum_physical_cpu_cores=4,diagnosis_limit_per_method_s=3600,repair_acceptance_limit_per_method_s=3600,GPU_extension=False,formal_test_enabled=False,validation_rule='only qualified CPU epoch50; current active atomic ledger reservation before validation',numerical_source_payload_sha256=sha(LOCAL.parent/'run02/remote_payload.zip'),controller_sha256=sha(EXT/'tools/continue_comparison_stage3.py'),scope_sha256=sha(EXT/'scripts/static_profit/experiment_scope.py'),degeneration_gate=dict(window=228,zero_advantage_fraction_above=.90,positive_gradient_batches_below=12),AM_identity='same-policy greedy NOT author frozen rollout',CaR_identity='native rm_n_insert; second-action stopped; custom128 full-profit teacher retained')
    write(LOCAL/'stage3_plan.json',plan)
    for name in ['continue_comparison_stage3.py','comparison_stage3_scope.py','comparison_stage3_remote.py']:
        (LOCAL/name).write_bytes((EXT/'tools'/name).read_bytes())
    write(LOCAL/'history_preservation.json',dict(parent_run02_manifest_sha256=sha(LOCAL.parent/'run02/verified_download_manifest.json'),parent_gpu_manifest_sha256=sha(LOCAL.parent/'run03_gpu_parallel/gpu_verified_download_manifest.json'),review_sha256=sha(LOCAL.parent/'review02/delivery_review.json')))

def stage(c,s):
    r=remote(s);f=c.open_sftp()
    try:
        ssh.parents(f,str(Path(r).parent).replace('\\','/'));f.mkdir(r)
        f.put(str(LOCAL.parent/'run02/remote_payload.zip'),r+'/payload.zip')
        # Recover actual historical strengthened-test bytes, never reconstruct.
        source=old(s)+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_comparison_semantics_v2_strengthened.py'
        try:
            with f.file(source,'rb') as x:data=x.read()
            digest=hashlib.sha256(data).hexdigest()
            if digest!='fd64b22b1871f185a97d4fe17ff1dbcd40379963b4dbdc36063b6183899e6fb9':raise ValueError('Historical semantic source SHA mismatch')
            target=LOCAL/'historical_source/test_comparison_semantics_v2_strengthened.py';target.parent.mkdir();target.write_bytes(data)
            write(LOCAL/'historical_source/recovery.json',dict(status='RECOVERED_ACTUAL_SERVER_BYTES',sha256=digest,source=source))
        except FileNotFoundError:write(LOCAL/'historical_source/recovery.json',dict(status='HISTORICAL_SOURCE_MISSING',expected_sha256='fd64b22b1871f185a97d4fe17ff1dbcd40379963b4dbdc36063b6183899e6fb9'))
    finally:f.close()
    code='''import pathlib,zipfile,json,hashlib,stat,shutil
r=pathlib.Path(REMOTE);w=r/'workspace';w.mkdir();z=zipfile.ZipFile(r/'payload.zip');m=json.loads(z.read('payload_manifest.json'))
assert len(z.namelist())==len(set(z.namelist()))
for item in z.infolist():
 n=item.filename;p=pathlib.PurePosixPath(n)
 assert not p.is_absolute() and '..' not in p.parts and '\\\\' not in n and ':' not in n
 assert not stat.S_ISLNK(item.external_attr>>16) and (w.joinpath(*p.parts).resolve()).is_relative_to(w.resolve())
z.extractall(w)
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
lock=json.loads((w/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json').read_text())
for row in lock['files']:
 p=w/'C-VRP_Cold-chainVehicleRoutingProblem'/row['path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
for n in m:
 if (w/n).is_file():(w/n).chmod(0o444)
(w/'C-VRP_Cold-chainVehicleRoutingProblem/tools').mkdir(exist_ok=True)
print(json.dumps(dict(payload_files=len(m),scientific_frozen_files=len(lock['files']),original_bytes_read_only=True)))'''.replace('REMOTE',repr(r))
    result=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    f=c.open_sftp();additions={}
    try:
        files={'continue_comparison_stage3.py':EXT/'tools/continue_comparison_stage3.py','comparison_stage3_scope.py':EXT/'tools/comparison_stage3_scope.py','current_experiment_scope.py':EXT/'scripts/static_profit/experiment_scope.py','review_train_acceptance_stage3.py':EXT/'tools/review_train_acceptance_v2.py','detect_resources.py':Path('C:/Users/mmc/.agents/skills/get-available-resources/scripts/detect_resources.py')}
        for name,path in files.items():
            with f.file(r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'+name,'wx') as x:x.write(path.read_bytes())
            additions[name]=sha(path)
        for path,target in [(LOCAL/'stage3_plan.json',r+'/stage3_plan.json'),(ROOT/'CC_Compare/configs/TRAIN_ACCEPTANCE_V2_1.json',r+'/workspace/CC_Compare/configs/TRAIN_ACCEPTANCE_V2_1.json')]:
            try:
                with f.file(target,'rb') as x:existing=x.read()
                if existing!=path.read_bytes():raise ValueError('Original config differs; never overlay: '+target)
            except FileNotFoundError:
                with f.file(target,'wx') as x:x.write(path.read_bytes())
    finally:f.close()
    write(LOCAL/'stage.json',dict(remote=r,**result,additional_tools_sha256=additions,original_environment=old(s)+'/envs',payload_sha256=sha(LOCAL.parent/'run02/remote_payload.zip')))
    print(json.dumps(result))

def resources(c,s):
    report=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(RESOURCE_CODE)))
    tag=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')
    write(LOCAL/('resources_'+tag+'.json'),report)
    print(json.dumps({k:v for k,v in report.items() if k not in ['usage','narrow_affinity_processes']}))
    return report

def start(c,s):
    r=remote(s);o=old(s);res=resources(c,s);cores=res['selected_cores']
    if len(cores)!=4 or res['memory_available']<12*2**30:raise RuntimeError('Insufficient idle resources; no job started')
    write(LOCAL/'launch_resource.json',res)
    # Skill detector is supplementary; selected cores account for sibling and resident jobs.
    detector=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/detect_resources.py'
    ssh.execute(c,ssh.PYTHON+' -B '+shlex.quote(detector)+' --output '+shlex.quote(r+'/detected_resources.json')+' > '+shlex.quote(r+'/detected_resources.log'))
    commands=[];lines=['#!/bin/bash','set -u','umask 077','export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1','mkdir -p '+shlex.quote(r+'/outputs'),'cd '+shlex.quote(r+'/workspace')]
    f=c.open_sftp()
    try:
        for method,core in zip(METHODS,cores):
            dest=r+'/outputs/'+method;py=o+'/envs/'+method+'/bin/python';cp=o+'/outputs/'+method+'/train50/gpu_pilot_budget_checkpoint.pt'
            cmd=[py,'-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_stage3.py','--method',method,'--resume',cp,'--out',dest,'--cpu',str(core),'--acceptance-proof',o+'/outputs/'+method+'/acceptance/train_acceptance_review.json','--plan',r+'/stage3_plan.json']
            commands.append(dict(method=method,cpu=core,command=cmd,outer_limit_s=28800,signal_at_s=28740,safety_stop_before_s=28710))
            shell='timeout --signal=INT --kill-after=60s 28740s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in cmd)+' > '+shlex.quote(dest+'.log')+' 2>&1; echo $? > '+shlex.quote(dest+'.exit')
            lines.append('( '+shell+' ) &')
        lines+=['wait','date -u +%FT%TZ > '+shlex.quote(r+'/all.done'),'']
        with f.file(r+'/bootstrap.sh','wx') as x:x.write('\n'.join(lines))
    finally:f.close()
    write(LOCAL/'launch_plan.json',dict(remote=r,tmux='compare_stage3_run04_cpu_resume',commands=commands,source_controller_sha256=sha(EXT/'tools/continue_comparison_stage3.py'),plan_sha256=sha(LOCAL/'stage3_plan.json'),formal_test_enabled=False))
    ssh.execute(c,'tmux new-session -d -s compare_stage3_run04_cpu_resume bash '+shlex.quote(r+'/bootstrap.sh'))
    print(json.dumps(dict(started=METHODS,cores=cores,tmux='compare_stage3_run04_cpu_resume',new_max_seconds=28800,formal_test_enabled=False)))

def status(c,s):
    code='''import pathlib,json
r=pathlib.Path(REMOTE);rows=[]
for m in METHODS:
 p=r/'outputs'/m;row=dict(method=m)
 for name in ['parent_loaded.json','next_update_resume.json','progress.json','training50_complete.json','training50_review.json','timeout.json','failure.json','resource_accounting.json']:
  q=p/name
  if q.exists():
   d=json.loads(q.read_text());row[name]={k:v for k,v in d.items() if k not in ['freeze_after','records','condition_wise','traceback','source','dependencies']}
 q=r/'outputs'/(m+'.exit')
 if q.exists():row['exit']=q.read_text()
 q=r/'outputs'/(m+'.log')
 if q.exists():row['log_tail']=q.read_text()[-900:]
 rows.append(row)
print(json.dumps(dict(done=(r/'all.done').exists(),methods=rows)))'''.replace('REMOTE',repr(remote(s))).replace('METHODS',repr(METHODS))
    report=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)));print(json.dumps(report))
    write(LOCAL/('status_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'.json'),report)

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','stage','resources','start','status']);a=p.parse_args()
    if a.action=='prepare':prepare();print('Fresh stage3 plan prepared');return
    c,s=ssh.connect(ROOT/'.vscode/sftp.json')
    try:{'stage':stage,'resources':resources,'start':start,'status':status}[a.action](c,s)
    finally:c.close()
if __name__=='__main__':main()
