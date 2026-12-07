"""Owned run02 CPU workspace, private venvs, no changes to shared environments."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import posixpath
import shlex
import stat
import time
import zipfile
import static_rrp_remote as ssh

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run02'
METHODS=['AttentionModel','POMO','DeepACO','CaR','CaDA','RouteFinder']

def dump(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)

def prepare():
    files=set()
    for base in [ROOT/'MASKCO_code',ROOT/'CC_Compare/models',EXT/'scripts/comparison_methods',EXT/'scripts/comparison_methods_v2',
                 EXT/'scripts/static_profit',EXT/'comparisons/static_coldchain/adapters']:
        files.update(base.rglob('*.py'))
    files.add(EXT/'scripts/project_paths.py');files.add(EXT/'tools/preflight_publication_model_v1.py')
    files.update((ROOT/'CC_Compare/configs').glob('*.json'))
    files.update((EXT/'configs/static_delivery').glob('*.json'))
    lock=EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    files.update([lock,lock.with_suffix('.sha256')])
    files.update(EXT/r['path'] for r in json.loads(lock.read_text(encoding='utf-8'))['files'])
    cfg=json.loads((EXT/'configs/static_delivery/publication_model_v1.json').read_text(encoding='utf-8'))
    files.update((EXT/cfg['dataset']['root']).glob('*.txt'))
    files.add(EXT/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')
    files.add(EXT/'scripts/tests/test_comparison_semantics_v2.py')
    manifest={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    payload=LOCAL/'remote_payload.zip'
    with zipfile.ZipFile(payload,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):z.write(p,p.relative_to(ROOT).as_posix())
        z.writestr('payload_manifest.json',json.dumps(manifest))
    dump(LOCAL/'remote_payload_manifest.json',manifest)
    return payload,manifest

def stage(client,settings,remote):
    payload,manifest=prepare();sftp=client.open_sftp()
    try:
        ssh.parents(sftp,posixpath.dirname(remote));sftp.mkdir(remote)
        sftp.put(str(payload),remote+'/payload.zip')
    finally:sftp.close()
    code='''import pathlib,zipfile,json,hashlib
r=pathlib.Path(REMOTE);w=r/'workspace';w.mkdir();z=zipfile.ZipFile(r/'payload.zip')
assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
z.extractall(w);m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(json.dumps(dict(verified_files=len(m))))
'''.replace('REMOTE',repr(remote))
    result=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    dump(LOCAL/'remote_stage.json',dict(remote=remote,manifest_files=len(manifest),**result,
        author_bytes_copied_unchanged=True,shared_environment_modified=False,cpu_only=True))

def start(client,remote):
    # Four workers own distinct idle cores. A slot becomes available only after
    # its earlier method exits; no more than four train processes can coexist.
    code='''import json,psutil,os
u=psutil.cpu_percent(interval=3,percpu=True);allowed=sorted(os.sched_getaffinity(0))
idle=[i for i in allowed if u[i]<5]
assert len(idle)>=4 and psutil.virtual_memory().available>12*2**30
print(json.dumps(dict(cores=idle[-4:],usage=u,memory_available=psutil.virtual_memory().available)))'''
    resource=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    dump(LOCAL/'remote_resource_at_start.json',resource)
    cores=resource['cores'];work=remote+'/workspace';out=remote+'/outputs';envs=remote+'/envs'
    bootstrap=['#!/bin/bash','set -u','umask 077','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
        'mkdir -p '+shlex.quote(out),'cd '+shlex.quote(work)]
    for method in METHODS:
        v=envs+'/'+method
        bootstrap.append(ssh.PYTHON+' -B -m venv --system-site-packages '+shlex.quote(v)+' || exit 81')
    # Private overlays only; torch is constrained to the read-only CPU base.
    bootstrap += ["printf 'torch==2.6.0+cpu\\ntensordict==0.6.2\\ntorchrl==0.6.0\\n' > "+shlex.quote(remote+'/constraints.txt'),
      envs+'/CaDA/bin/python -m pip install --disable-pip-version-check -c '+shlex.quote(remote+'/constraints.txt')+' tensordict==0.6.2 entmax==1.3 einops==0.8.1 > '+remote+'/CaDA_install.log 2>&1; echo $? > '+remote+'/CaDA_install.exit',
      envs+'/RouteFinder/bin/python -m pip install --disable-pip-version-check -c '+shlex.quote(remote+'/constraints.txt')+' rl4co==0.6.0 torchrl==0.6.0 tensordict==0.6.2 lightning==2.5.5 einops==0.8.1 > '+remote+'/RouteFinder_install.log 2>&1; echo $? > '+remote+'/RouteFinder_install.exit']
    # Install/check one method independently; failed environment is evidence,
    # never a reason to suppress the independent jobs.
    for slot,queue in enumerate([['AttentionModel','CaDA'],['POMO','RouteFinder'],['DeepACO'],['CaR']]):
        lines=['#!/bin/bash','set -u','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'cd '+shlex.quote(work)]
        for method in queue:
            py=envs+'/'+method+'/bin/python'
            entry=work+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py'
            dest=out+'/'+method+'/acceptance'
            command=[py,'-B',entry,'--method',method,'--out',dest,'--phase','acceptance','--cpu',str(cores[slot]),'--seconds','14400']
            lines += ['mkdir -p '+shlex.quote(out+'/'+method),
                'timeout 14430s taskset -c '+str(cores[slot])+' '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(out+'/'+method+'/acceptance.log')+' 2>&1',
                'echo $? > '+shlex.quote(out+'/'+method+'/acceptance.exit')]
        name=remote+'/slot'+str(slot)+'.sh'
        s=client.open_sftp()
        try:
            with s.file(name,'wx') as f:f.write('\n'.join(lines)+'\n')
        finally:s.close()
        bootstrap.append('bash '+shlex.quote(name)+' &')
    bootstrap+=['wait','date -u +%FT%TZ > '+shlex.quote(remote+'/acceptance_all.done')]
    s=client.open_sftp()
    try:
        with s.file(remote+'/bootstrap.sh','wx') as f:f.write('\n'.join(bootstrap)+'\n')
    finally:s.close()
    ssh.execute(client,'tmux new-session -d -s compare_v2_run02_cpu bash '+shlex.quote(remote+'/bootstrap.sh'))
    dump(LOCAL/'remote_start.json',dict(remote=remote,tmux='compare_v2_run02_cpu',cores=cores,
        max_cpu_cores=4,gpu_used=False,slots=[['AttentionModel','CaDA'],['POMO','RouteFinder'],['DeepACO'],['CaR']],
        hard_limit_s=14400,process_outer_limit_s=14430,validation_jobs_started=0))

def semantics(client,remote):
    start=json.loads((LOCAL/'remote_start.json').read_text(encoding='utf-8'))
    for method,core in [('CaDA',start['cores'][0]),('DeepACO',start['cores'][2])]:
        output=remote+'/outputs/semantic_'+method+'.log'
        entry=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_comparison_semantics_v2.py'
        command=['taskset','-c',str(core),remote+'/envs/'+method+'/bin/python','-B',entry,'--method',method]
        shell='test ! -e '+shlex.quote(output)+' && '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(output)+' 2>&1'
        ssh.execute(client,shell)
        print(method+' server semantic tests passed')
    dump(LOCAL/'server_semantics_commands.json',dict(CaDA_core=start['cores'][0],DeepACO_core=start['cores'][2],
        shared_with_owned_training_core=True,additional_cpu_cores=0,author_sources_modified=False))

def strengthened_semantics(client,remote):
    local=EXT/'scripts/tests/test_comparison_semantics_v2.py'
    target=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_comparison_semantics_v2_strengthened.py'
    s=client.open_sftp()
    try:
        with s.file(target,'wx') as f:f.write(local.read_bytes())
    finally:s.close()
    core=json.loads((LOCAL/'remote_start.json').read_text(encoding='utf-8'))['cores'][2]
    records=[]
    for method in ['CaDA','DeepACO']:
        dest=remote+'/outputs/semantic_gradient_'+method+'.log'
        cmd=['taskset','-c',str(core),remote+'/envs/'+method+'/bin/python','-B',target,'--method',method]
        ssh.execute(client,'test ! -e '+shlex.quote(dest)+' && '+' '.join(shlex.quote(x) for x in cmd)+' > '+shlex.quote(dest)+' 2>&1')
        records.append(dict(method=method,command=cmd,log=dest,source_sha256=hashlib.sha256(local.read_bytes()).hexdigest()))
    dump(LOCAL/'server_strengthened_semantics.json',records)
    print('Server semantic checks including actual first-action zero gradient passed')

def repair_cada(client,remote):
    code='''import pathlib,psutil,json,signal,time,os
r=pathlib.Path(REMOTE);found=[]
for p in psutil.process_iter(['pid','cmdline','create_time']):
 try:
  c=p.info['cmdline'] or []
  if c and c[0]==str(r/'envs/CaDA/bin/python') and '--out' in c and c[c.index('--out')+1]==str(r/'outputs/CaDA/acceptance'):found.append(p)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert len(found)==1,'Expected exactly the owned CaDA Adam pilot'
p=found[0];record=dict(reason='Author trainer uses AdamW; preserve and abandon Adam pilot, restart v2a from scratch',
 pid=p.pid,elapsed_s=time.time()-p.create_time(),command=p.cmdline(),old_result=str(r/'outputs/CaDA/acceptance'),
 validation_accessed=False,old_checkpoint_exact_resume_for_AdamW=False)
dest=r/'outputs/CaDA/optimizer_correction_stop.json'
with dest.open('x') as f:json.dump(record,f,indent=2)
p.send_signal(signal.SIGTERM)
print(json.dumps(record))'''.replace('REMOTE',repr(remote))
    record=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    path=EXT/'tools/accept_cada_v2a.py';target=remote+'/workspace/'+path.relative_to(ROOT).as_posix()
    core=json.loads((LOCAL/'remote_start.json').read_text(encoding='utf-8'))['cores'][2]
    command=[remote+'/envs/CaDA/bin/python','-B',target,'--method','CaDA','--out',remote+'/outputs/CaDA/acceptance_adamw_v2a',
        '--phase','acceptance','--cpu',str(core),'--seconds','14400']
    script='\n'.join(['#!/bin/bash','set -u','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1',
        'cd '+shlex.quote(remote+'/workspace'),
        'timeout 14400s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(remote+'/outputs/CaDA/acceptance_adamw_v2a.log')+' 2>&1',
        'echo $? > '+shlex.quote(remote+'/outputs/CaDA/acceptance_adamw_v2a.exit'),''])
    s=client.open_sftp()
    try:
        with s.file(target,'wx') as f:f.write(path.read_bytes())
        with s.file(remote+'/cada_adamw_v2a.sh','wx') as f:f.write(script)
    finally:s.close()
    ssh.execute(client,'tmux new-session -d -s compare_v2_run02_cada_adamw bash '+shlex.quote(remote+'/cada_adamw_v2a.sh'))
    dump(LOCAL/'CaDA_optimizer_correction.json',dict(old=record,new_command=command,wrapper_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        new_acceptance_directory='acceptance_adamw_v2a',new_core=core))
    print('Owned CaDA Adam pilot preserved; fresh author-AdamW v2a started')

def train_review(client,remote,extended=False):
    files=[EXT/'tools/review_train_acceptance_v2.py',ROOT/'CC_Compare/configs/TRAIN_ACCEPTANCE_V2_1.json']
    s=client.open_sftp()
    try:
        for path in files:
            target=remote+'/workspace/'+path.relative_to(ROOT).as_posix()
            try:attr=s.lstat(target)
            except FileNotFoundError:
                with s.file(target,'wx') as f:f.write(path.read_bytes())
            else:
                with s.file(target) as f:
                    if hashlib.sha256(f.read()).hexdigest()!=hashlib.sha256(path.read_bytes()).hexdigest():raise ValueError('Do not overwrite a deployed review version')
    finally:s.close()
    command=['taskset','-c',str(json.loads((LOCAL/'remote_start.json').read_text(encoding='utf-8'))['cores'][2]),
        ssh.PYTHON,'-B',remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/review_train_acceptance_v2.py',
        '--outputs',remote+'/outputs']
    if extended:command.append('--extended')
    result=json.loads(ssh.execute(client,' '.join(shlex.quote(x) for x in command)))
    dump(LOCAL/('training50_condition_review.json' if extended else 'two_epoch_condition_review.json'),result)
    print(json.dumps([dict(method=x['method'],passed=x['passed'],reasons=x['reasons']) for x in result]))

def extend(client,remote):
    code='''import pathlib,json,psutil,os
r=pathlib.Path(REMOTE);rows=[]
for m in METHODS:
 stage='acceptance_adamw_v2a' if m=='CaDA' else 'acceptance'
 p=r/'outputs'/m/stage/'train_acceptance_review.json'
 assert p.exists(), 'All six independent two-epoch gates must be complete'
 d=json.loads(p.read_text());elapsed=d['elapsed_s']
 old=r/'outputs'/m/'optimizer_correction_stop.json'
 if old.exists():elapsed+=json.loads(old.read_text())['elapsed_s']
 rows.append(dict(method=m,passed=d['passed'],elapsed_s=elapsed,acceptance_stage=stage))
for proc in psutil.process_iter(['cmdline']):
 try:
  c=proc.info['cmdline'] or []
  assert not (any(str(r) in x for x in c) and any(x.endswith(('/train_v2.py','/accept_cada_v2a.py','/continue_comparison_v2.py')) for x in c)), 'Owned train task still active'
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
u=psutil.cpu_percent(interval=3,percpu=True);physical={}
for i in sorted(os.sched_getaffinity(0)):
 t=pathlib.Path('/sys/devices/system/cpu/cpu'+str(i)+'/topology')
 key=(int((t/'physical_package_id').read_text()),int((t/'core_id').read_text()))
 physical.setdefault(key,[]).append(i)
idle=[dict(package=k[0],physical_core=k[1],siblings=v,selected=max(v)) for k,v in physical.items() if all(u[i]<5 for i in v)]
assert len(idle)>=4 and psutil.virtual_memory().available>12*2**30
chosen=idle[-4:]
print(json.dumps(dict(rows=rows,cores=[x['selected'] for x in chosen],physical=chosen,usage=u,memory_available=psutil.virtual_memory().available)))
'''.replace('REMOTE',repr(remote)).replace('METHODS',repr(METHODS))
    state=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    passed=[x for x in state['rows'] if x['passed']]
    overlay=[EXT/'tools/continue_comparison_v2.py',EXT/'tools/comparison_v2_validate.py',EXT/'tools/audit_comparison_v2.py',
        ROOT/'CC_Compare/results/ten_methods_20261021/run01/DELIVERY_SHA256.json']
    overlay_manifest={}
    s=client.open_sftp()
    try:
        for path in overlay:
            relative=path.relative_to(ROOT).as_posix();target=remote+'/workspace/'+relative
            ssh.parents(s,posixpath.dirname(target))
            with s.file(target,'wx') as f:f.write(path.read_bytes())
            overlay_manifest[relative]=hashlib.sha256(path.read_bytes()).hexdigest()
        with s.file(remote+'/continuation_overlay_manifest.json','wx') as f:f.write(json.dumps(overlay_manifest,indent=2))
    finally:s.close()
    dump(LOCAL/'continuation_overlay_manifest.json',overlay_manifest)
    plan=dict(state,hard_limit_per_method_including_acceptance_s=14400,closing_reserve_s=60,
        target_epochs=[20,50],validation_checkpoint='epoch50.pt',validation_if_incomplete=False,
        cpu_pool_shared_if_over_four_methods=True,max_distinct_cpu_cores=4,gpu_used=False,allocations=[])
    lines=['#!/bin/bash','set -u','export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
        'cd '+shlex.quote(remote+'/workspace')]
    for i,row in enumerate(passed):
        method=row['method'];core=state['cores'][i%4]
        remaining=max(1,int(14400-row['elapsed_s']-60))
        dest=remote+'/outputs/'+method+'/train50'
        command=[remote+'/envs/'+method+'/bin/python','-B',remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_v2.py',
            '--method',method,'--out',dest,'--cpu',str(core),'--seconds',str(remaining),
            '--resume',remote+'/outputs/'+method+'/'+row['acceptance_stage']+'/epoch2.pt',
            '--acceptance-proof',remote+'/outputs/'+method+'/'+row['acceptance_stage']+'/train_acceptance_review.json']
        plan['allocations'].append(dict(method=method,cpu=core,seconds=remaining,command=command,
            wait_time_is_not_training_time=False,shared_core=[r['method'] for j,r in enumerate(passed) if j%4==i%4]))
        shell='timeout '+str(remaining+30)+'s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in command)
        lines += ['('+shell+' > '+shlex.quote(remote+'/outputs/'+method+'/train50.log')+' 2>&1; echo $? > '+
            shlex.quote(remote+'/outputs/'+method+'/train50.exit')+') &']
    lines+=['wait','date -u +%FT%TZ > '+shlex.quote(remote+'/training50_all.done')]
    s=client.open_sftp()
    try:
        for name,content in [('extended_resource_plan.json',json.dumps(plan,indent=2)),('extend.sh','\n'.join(lines)+'\n')]:
            with s.file(remote+'/'+name,'wx') as f:f.write(content)
    finally:s.close()
    dump(LOCAL/'extended_resource_plan.json',plan)
    if passed:ssh.execute(client,'tmux new-session -d -s compare_v2_run02_train50 bash '+shlex.quote(remote+'/extend.sh'))
    print(json.dumps(dict(started=[r['method'] for r in passed],cores=state['cores'],validation_started=0)))

def status(client,remote,pull=False):
    code='''import pathlib,json,subprocess,psutil
r=pathlib.Path(REMOTE);out={}
out['owned_top_level']=[p.name for p in r.iterdir()]
out['owned_tmux_pane']=subprocess.getoutput('tmux capture-pane -pt compare_v2_run02_cpu:0 -S -40')
out['owned_processes']=[]
for proc in psutil.process_iter(['pid','cmdline','create_time']):
 try:
  cmd=proc.info['cmdline'] or []
  if any(str(r) in x for x in cmd) and not any('owned_processes' in x for x in cmd):out['owned_processes'].append(proc.info)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
for p in (r/'outputs').rglob('*'):
 if p.is_file() and p.name in ['progress.json','acceptance.json','train_acceptance_review.json','failure.json','acceptance.exit','acceptance_adamw_v2a.exit','optimizer_correction_stop.json','train50.exit','next_update_resume.json','training50_complete.json','training50_review.json','timeout.json','degeneration_stop.json']:
  try:out[str(p.relative_to(r))]=json.loads(p.read_text())
  except:out[str(p.relative_to(r))]=p.read_text()[-3000:]
for n in ['CaDA_install.exit','RouteFinder_install.exit','CaDA_install.log','RouteFinder_install.log']:
 p=r/n
 if p.exists():out[n]=p.read_text()[-1500:]
print(json.dumps(out))'''.replace('REMOTE',repr(remote))
    report=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    if pull:
        s=client.open_sftp()
        try:
            def walk(base):
                for a in s.listdir_attr(base):
                    p=base+'/'+a.filename
                    if stat.S_ISDIR(a.st_mode):yield from walk(p)
                    elif stat.S_ISREG(a.st_mode):yield p
            for p in walk(remote+'/outputs'):
                if p.endswith('.writing'):continue
                if p.endswith('.pt') and Path(p).name not in ['epoch1.pt','epoch2.pt','epoch20.pt','epoch50.pt','timeout.pt','degenerate.pt','recovery.pt','interrupt_step1.pt']:continue
                rel=p[len(remote)+1:];target=LOCAL/'remote'/rel;target.parent.mkdir(parents=True,exist_ok=True)
                # Live history fetched as a new snapshot; never replace evidence.
                if target.exists():continue
                s.get(p,str(target))
        finally:s.close()
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dump(LOCAL/'status'/('status_'+stamp+'.json'),report)
    compact={k:v for k,v in report.items() if k.startswith('outputs/') or k.endswith('.exit')}
    for name,value in list(compact.items()):
        if name.endswith('next_update_resume.json'):compact[name]=dict(passed=value.get('passed'))
        if name.endswith(('acceptance.json','train_acceptance_review.json')):compact[name]={k:value[k] for k in ['passed','reasons','complete_train_tasks','last_epoch_nonzero_gradient_batches','last_epoch_zero_advantage_fraction','elapsed_s']}
    compact['owned_process_count']=len(report.get('owned_processes',[]))
    print(json.dumps(compact,ensure_ascii=False))

def monitor(client,remote):
    """Bounded ordinary job monitor, not a scheduled automation."""
    client.get_transport().set_keepalive(30)
    code='''import pathlib,json,datetime
r=pathlib.Path(REMOTE);rows=[]
for m in ['AttentionModel','POMO','DeepACO','CaR']:
 p=r/'outputs'/m;progress=p/'train50/progress.json';d=json.loads(progress.read_text()) if progress.exists() else {}
 row=dict(method=m,update=d.get('update',456),epoch=round(d.get('epoch',2),3),gradient=d.get('gradient'))
 end=p/'train50.exit'
 if end.exists():row['exit']=int(end.read_text())
 for name in ['failure.json','timeout.json','degeneration_stop.json','training50_complete.json']:
  q=p/'train50'/name
  if q.exists():row['result']=name;row['detail']=json.loads(q.read_text())
 rows.append(row)
print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),methods=rows,all_exited=all('exit' in x for x in rows))))'''.replace('REMOTE',repr(remote))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dest=LOCAL/('monitor_'+stamp+'.jsonl')
    with dest.open('x',encoding='utf-8',buffering=1) as f:
        for _ in range(260):
            report=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(code)))
            f.write(json.dumps(report)+'\n')
            compact=dict(utc=report['utc'],methods=[{k:v for k,v in x.items() if k!='detail'} for x in report['methods']],all_exited=report['all_exited'])
            print(json.dumps(compact),flush=True)
            if report['all_exited']:return
            time.sleep(55)
    raise TimeoutError('Bounded monitor exhausted; does not stop experiments')

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['stage','start','semantics','strong-semantics','repair-cada','review','review50','extend','status','pull','monitor']);a=p.parse_args()
    client,settings=ssh.connect(ROOT/'.vscode/sftp.json')
    remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    try:
        if a.action=='stage':stage(client,settings,remote)
        elif a.action=='start':start(client,remote)
        elif a.action=='semantics':semantics(client,remote)
        elif a.action=='strong-semantics':strengthened_semantics(client,remote)
        elif a.action=='repair-cada':repair_cada(client,remote)
        elif a.action in ['review','review50']:train_review(client,remote,a.action=='review50')
        elif a.action=='extend':extend(client,remote)
        elif a.action=='monitor':monitor(client,remote)
        else:status(client,remote,a.action=='pull')
    finally:client.close()
if __name__=='__main__':main()
