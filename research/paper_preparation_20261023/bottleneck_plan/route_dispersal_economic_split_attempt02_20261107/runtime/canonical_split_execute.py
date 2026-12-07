"""Local packaging and a separately authorized one-shot execution chain."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
import traceback
import zipfile
from canonical_split_runtime import read,write
from canonical_split_plan import TOKEN,validate,activate,build
from canonical_split_report import report,exit_code

SERVER_PY='/home/hzeng/envs/MASKCO_env/bin/python'

def stages(*actions):
    result=None
    for action in actions:result=action()
    return result

def package_payload(plan,scope,project,runtime,destination):
    project,runtime,destination=map(Path,(project,runtime,destination));manifest={}
    with zipfile.ZipFile(project/plan['dependency_payload']) as original,zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as package:
        def add(name,raw):
            if name in manifest:
                if package.read(name)!=raw:raise ValueError('different bytes for duplicate member '+name)
                return
            package.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
        for name in original.namelist():
            if name.startswith(('C-VRP_Cold-chainVehicleRoutingProblem/','MASKCO_code/')) and not name.endswith('/'):add(name,original.read(name))
        for file in sorted(runtime.glob('*.py')):
            if file.name.startswith('test_'):continue
            add('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+file.name,file.read_bytes())
        inherited=plan['history']
        for file in sorted(Path(inherited['source_C_directory']).iterdir()):
            if file.is_file():add('inherited/attempt01/C/'+file.name,file.read_bytes())
        for name,key in (('failed_M_receipt.json','source_failed_M_receipt'),
                         ('load_receipt.json','source_load_receipt'),
                         ('stage_a_summary.json','source_stage_a_summary')):
            add('inherited/attempt01/'+name,Path(inherited[key]).read_bytes())
        for name in plan['source_instances']:add(name,(project/name).read_bytes())
        add('execution.json',json.dumps(plan,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8'))
        add('scope.json',json.dumps(scope,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8'))
        package.writestr('payload_manifest.json',json.dumps(manifest))
    return manifest

def make_job(plan,python=SERVER_PY,*,template=False):
    p=plan['paths'];q=shlex.quote
    if not template:validate(plan,authorized=True)
    runtime=plan['runtime'] if not template else dict(cpu='${CES_CPU}',gpu_index='${CES_GPU}')
    remaining=(int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())-3) if not template else '${CES_WORKER_REMAINING_MINUS3}'
    if not template and remaining<=0:raise TimeoutError('worker deadline exhausted')
    command=[python,'-B',plan['worker_entry'],'--plan',p['workspace']+'/execution.json','--out',p['outputs']]
    lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        'export STATIC_PROFIT_SCOPE_FILE='+q(p['workspace']+'/scope.json'),
        'date -u +%Y-%m-%dT%H:%M:%SZ > '+q(p['root']+'/started_utc.txt'),
        f'timeout --signal=TERM --kill-after=3s {remaining}s taskset -c {runtime["cpu"]} '+' '.join(map(q,command))+' > '+q(p['root']+'/run.log')+' 2>&1',
        'rc=$?','echo "$rc" > '+q(p['root']+'/run.exit'),
        'date -u +%Y-%m-%dT%H:%M:%SZ > '+q(p['root']+'/finished_utc.txt'),'exit "$rc"','']
    if template:lines[2:2]=['# Disabled template: resource values and deadlines require future authorization.',
        'if [ "${CES_AUTHORIZATION:-NOT_AUTHORIZED}" != "'+TOKEN+'" ]; then exit 2; fi']
    return '\n'.join(lines)

def collector(plan):
    return '''from pathlib import Path
import json,hashlib,zipfile
p=json.loads(%r)
def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as stream:
  for block in iter(lambda:stream.read(1048576),b''):h.update(block)
 return h.hexdigest()
w=Path(p['workspace']);o=Path(p['outputs']);root=Path(p['root']);d=Path(p['recovery'])
mp=Path(p['manifest']);m=json.loads(mp.read_text()) if mp.exists() else None
identity={n:(digest(w/n)==expected if (w/n).is_file() else None) for n,expected in m.items()} if m is not None else None
identity_pass=m is not None and all(v is True for v in identity.values())
d.mkdir(parents=True,exist_ok=False);files={};archive=d/'evidence.zip'
with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
 groups=[('outputs',o,[f.relative_to(o).as_posix() for f in o.rglob('*') if f.is_file()] if o.exists() else []),('source',w,[n for n in m if (w/n).is_file()] if m is not None else [])]
 for prefix,base,names in groups:
  for n in names:
   f=base/n;name=prefix+'/'+n;z.write(f,name);files[name]=digest(f)
   if archive.stat().st_size>1024*2**20:raise RuntimeError('1GiB recovery temporary protection')
 for f in root.iterdir():
  if f.is_file() and f.name!='payload.zip':
   name='root/'+f.name;z.write(f,name);files[name]=digest(f)
 z.writestr('output_manifest.json',json.dumps(files))
 if archive.stat().st_size>1024*2**20 or sum(f.stat().st_size for f in root.rglob('*') if f.is_file())>10*2**30:raise RuntimeError('recovery output protection')
(d/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if identity_pass else 'UNKNOWN_OR_MISMATCH',files=identity,outputs_present=o.exists())))
print(json.dumps(dict(identity_passed=identity_pass,archive_sha256=digest(archive),files=len(files),outputs_present=o.exists())))
'''%json.dumps(plan['paths'])

def prepare(project,preflight,prepared,runtime):
    prepared=Path(prepared);plan,scope=build(project,preflight,prepared)
    manifest=package_payload(plan,scope,project,runtime,prepared/'payload_DISABLED.zip')
    write(prepared/'payload_manifest_DISABLED.json',manifest,new=True)
    (prepared/'job_DISABLED.sh').write_bytes(make_job(plan,template=True).encode('utf-8'))
    return plan

def shared_transport(project,attempt):
    sys.path.insert(0,str(Path(project)/'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
    import contextual_removal_transport as shared
    shared.LOCAL=attempt;shared.transport.LOCAL=attempt
    return shared

def admission(shared,connection):
    code="import os;a=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{a[0]});import psutil,subprocess,json,shutil;print(json.dumps(dict(cpus=a,cpu_percent=psutil.cpu_percent(interval=1,percpu=True),ram_gib=psutil.virtual_memory().available/2**30,disk_gib=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,memory.free','--format=csv,noheader,nounits'],text=True))))"
    inventory=json.loads(shared.execute(connection,code))
    candidates=[line.split(',') for line in inventory['gpus'].splitlines() if '5090' in line and float(line.split(',')[3])>=5120]
    if not candidates or inventory['ram_gib']<4 or inventory['disk_gib']<10:raise RuntimeError('unique resource admission failed')
    g=max(candidates,key=lambda x:float(x[3]));cpu=min(inventory['cpus'],key=lambda x:(inventory['cpu_percent'][x],x))
    return inventory,dict(cpu=cpu,gpu_index=int(g[0]),gpu_uuid=g[1].strip(),threads=1,shared=True)

def preflight_command(plan,python=SERVER_PY):
    p=plan['paths'];q=shlex.quote
    code='''from pathlib import Path
import zipfile,json,hashlib,sys,signal
w=Path(%r)
with zipfile.ZipFile(%r) as z:z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
scripts=w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts'
sys.path.insert(0,str(scripts));sys.path.insert(0,str(scripts/'static_profit'))
import project_paths
project_paths.validate_layout()
import canonical_split_entry,canonical_split_runtime,canonical_split_bindings,dispersal_core,swap_split_core,profit_core,profit_search,timed_search,profit_neural,psutil
assert Path(canonical_split_entry.__file__)==scripts/'static_profit/canonical_split_entry.py'
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
import alns
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel
assert str(alns.__file__).startswith(str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
assert signal.SIGALRM and signal.SIGUSR1 and signal.setitimer
sys.argv=[str(canonical_split_entry.__file__),'--plan',str(w/'execution.json'),'--out',%r,'--check-only']
canonical_split_entry.main()
'''%(p['workspace'],p['root']+'/payload.zip',p['outputs'])
    return f'taskset -c {plan["runtime"]["cpu"]} env -u STATIC_PROFIT_SCOPE_FILE OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= '+q(python)+' -B -c '+q(code)

def finish_delivery(plan,attempt,shared,connection,sftp,numerical_exit):
    start=time.monotonic();p=plan['paths'];recovered=Path(p['local_recovered']);collected={};result={}
    write(attempt/'recovery_once.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
    def guard():
        if time.monotonic()-start>3600 or dt.datetime.now(dt.timezone.utc)>=dt.datetime.fromisoformat(plan['delivery_deadline_utc']):raise TimeoutError('shared audit/recovery/report delivery protection')
    def collect():
        guard();collected.update(json.loads(shared.transport.remote_exec(connection,f'taskset -c {plan["runtime"]["cpu"]} '+SERVER_PY+' -B -c '+shlex.quote(collector(plan)))))
    def download():
        guard()
        for name in ('evidence.zip','postrun_identity.json'):sftp.get(p['recovery']+'/'+name,str(attempt/name))
    def verify():
        guard()
        if hashlib.sha256((attempt/'evidence.zip').read_bytes()).hexdigest()!=collected['archive_sha256']:raise ValueError('download archive identity')
        if recovered.exists():raise FileExistsError('existing recovered ownership must be preserved')
        with zipfile.ZipFile(attempt/'evidence.zip') as z:z.extractall(recovered)
        m=read(recovered/'output_manifest.json')
        if not all(hashlib.sha256((recovered/n).read_bytes()).hexdigest()==h for n,h in m.items()):raise ValueError('download file identity')
        write(attempt/'download_verification.json',dict(status='PASS',files=len(m),source_identity_passed=collected['identity_passed']),new=True)
    def deliver():
        guard();result.update(report(plan,recovered,attempt/'report',identity_passed=collected['identity_passed'],numerical_exit=numerical_exit))
        worker=(result['completion'] or result['failure'] or {}).get('ledger')
        post=worker['post_seconds']+time.monotonic()-start if worker is not None else None
        if post is not None and post>5400:raise TimeoutError('audit/recovery/report pool protection')
        guard();active_elapsed=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(plan['active_start_utc'])).total_seconds()
        write(attempt/'delivery_accounting.json',dict(status=result['status'],decision=result['decision'],numerical_exit=numerical_exit,
            post_total_s=post,local_delivery_s=time.monotonic()-start,preparation_actual_s=plan['preparation_actual_s'],
            stage_a_elapsed_s=read(attempt/'stage_a_summary.json')['elapsed_s'],
            stage_a_usage=plan['stage_a_usage'],
            new_activity_elapsed_s=active_elapsed,historical_activity_s=plan['history']['active_s'],
            active_elapsed_s=plan['history']['active_s']+active_elapsed,
            global_limit_s=36000,remaining_s=36000-plan['history']['active_s']-active_elapsed),new=True)
        return exit_code(numerical_exit,result)
    return stages(collect,download,verify,deliver)

def observe(plan,attempt,shared,connection,sftp):
    p=plan['paths'];last=None
    while True:
        if dt.datetime.now(dt.timezone.utc)>=dt.datetime.fromisoformat(plan['delivery_deadline_utc']):raise TimeoutError('total active deadline')
        try:
            with sftp.open(p['root']+'/run.exit') as f:code=int(f.read())
        except FileNotFoundError:pass
        else:return finish_delivery(plan,attempt,shared,connection,sftp,code)
        try:
            with sftp.open(p['outputs']+'/campaign_state.json') as f:state=json.loads(f.read())
            marker=(state['stage'],state['ledger']['complete_cells'])
            if marker!=last:print(json.dumps(dict(stage=marker[0],complete=marker[1])),flush=True);last=marker
        except FileNotFoundError:pass
        remaining=(dt.datetime.fromisoformat(plan['delivery_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
        if remaining<=0:raise TimeoutError('total active deadline')
        time.sleep(min(30,remaining))

def recover_failure(plan,attempt,shared,connection,sftp,launched):
    if plan is None or (attempt/'recovery_once.json').exists():return None
    p=plan['paths']
    if connection is None or not connection.get_transport().is_active():
        connection=shared.connect();sftp=shared.transport.open_sftp(connection)
    if launched:
        def exited():
            try:
                with sftp.open(p['root']+'/run.exit') as stream:return int(stream.read())
            except FileNotFoundError:return None
        code=exited()
        if code is None:
            shared.transport.remote_exec(connection,'tmux send-keys -t '+shlex.quote(plan['session'])+' C-c')
            until=time.monotonic()+min(60,max(0,(dt.datetime.fromisoformat(plan['delivery_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()))
            while time.monotonic()<until and code is None:
                time.sleep(2);code=exited()
        if code is None:raise RuntimeError('owned worker exit unconfirmed; recovery packaging prohibited')
        return finish_delivery(plan,attempt,shared,connection,sftp,code)
    try:sftp.stat(p['root'])
    except FileNotFoundError:return None
    return finish_delivery(plan,attempt,shared,connection,sftp,1)

def execute(prepared,authorization):
    if authorization!=TOKEN:raise ValueError('future explicit activation authorization required')
    prepared=Path(prepared);draft=read(prepared/'plan_DISABLED.json');validate(draft)
    approval=read(prepared/'authorization_once.json')
    if approval.get('authorization')!=TOKEN or approval.get('status')!='AUTHORIZED':
        raise ValueError('this batch authorization record differs')
    accounting=read(prepared/'preparation_accounting.json')
    if accounting['status']!='LOCAL_ACCEPTANCE':raise ValueError('local acceptance incomplete')
    stage_a=read(draft['history']['source_stage_a_summary'])
    if stage_a['decision']!='PROCEED_STAGE_B':raise ValueError('stage A gate did not pass')
    start=dt.datetime.fromisoformat(accounting['started_utc'])
    preparation_actual_s=time.perf_counter()-accounting['started_tick']/accounting['frequency_hz']
    if preparation_actual_s>1800:raise TimeoutError('1800 attempt02 preparation protection')
    if (start+dt.timedelta(seconds=36000-draft['history']['active_s'])-dt.datetime.now(dt.timezone.utc)).total_seconds()<303*60+5400+1800:
        raise TimeoutError('fixed matrix, loading and mandatory closure cannot fit')
    attempt=Path(draft['paths']['local_attempt'])
    if attempt.exists():raise FileExistsError('new numerical attempt must not overwrite or restart')
    attempt.mkdir(parents=True);connection=None;sftp=None;plan=None;launched=False;shared=None
    try:
        admission_start=dt.datetime.now(dt.timezone.utc)
        write(attempt/'activity_start.json',dict(started_utc=start.isoformat(),started_tick=accounting['started_tick'],
            preparation_actual_s=preparation_actual_s,historical_active_s=draft['history']['active_s'],global_limit_s=36000),new=True)
        write(attempt/'stage_a_summary.json',stage_a,new=True)
        shared=shared_transport(draft['project'],attempt)
        connection=shared.connect();sftp=shared.transport.open_sftp(connection)
        inventory,runtime=admission(shared,connection);write(attempt/'admission.json',inventory,new=True)
        plan,scope=activate(draft,read(prepared/'scope_DISABLED.json'),authorization=authorization,runtime=runtime,
            preparation_actual_s=preparation_actual_s,start=start)
        write(attempt/'execution.json',plan,new=True);write(attempt/'scope.json',scope,new=True)
        manifest=package_payload(plan,scope,draft['project'],prepared/'runtime',attempt/'payload.zip')
        write(attempt/'payload_manifest.json',manifest,new=True)
        (attempt/'job.sh').write_bytes(make_job(plan).encode('utf-8'));p=plan['paths']
        from static_rrp_remote import parents
        try:sftp.stat(p['root'])
        except FileNotFoundError:parents(sftp,p['workspace'])
        else:raise FileExistsError(p['root'])
        for name in ('payload.zip','job.sh'):sftp.put(str(attempt/name),p['root']+'/'+name)
        if sftp.open(p['root']+'/job.sh','rb').read()!=(attempt/'job.sh').read_bytes():raise ValueError('job readback')
        shared.transport.remote_exec(connection,'bash -n '+shlex.quote(p['root']+'/job.sh'))
        checked=shared.transport.remote_exec(connection,preflight_command(plan))
        (attempt/'preflight.log').write_text(checked,encoding='utf-8')
        if checked.strip()!='PASS_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_ENTRY':raise ValueError('actual remote entry preflight failed')
        if (dt.datetime.now(dt.timezone.utc)-admission_start).total_seconds()>1800:raise TimeoutError('transport/admission protection')
        if (dt.datetime.now(dt.timezone.utc)-start).total_seconds()>1800:raise TimeoutError('attempt02 preparation and access protection')
        if (dt.datetime.fromisoformat(plan['delivery_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()<303*60+5400+1800:
            raise TimeoutError('fixed matrix, loading and mandatory closure cannot fit before launch')
        write(attempt/'launch_once.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
        shared.transport.remote_exec(connection,'tmux new-session -d -s '+shlex.quote(plan['session'])+' '+shlex.quote('bash '+p['root']+'/job.sh'));launched=True
        return observe(plan,attempt,shared,connection,sftp)
    except BaseException:
        original_error=traceback.format_exc()
        write(attempt/'delivery_failure.json',dict(status='NOT_COMPLETE',raw_error=original_error,numerical_launched=launched,
            worker_stop_signal_sent=False,worker_restart_attempted=False,original_deadline_unchanged=True),new=True)
        try:
            if shared is not None:
                recover_failure(plan,attempt,shared,connection,sftp,launched)
        except BaseException:
            write(attempt/'recovery_failure.json',dict(status='NOT_COMPLETE',raw_error=traceback.format_exc()),new=True)
        return 1
    finally:
        if sftp:sftp.close()
        if connection:connection.close()

def observe_existing(attempt):
    attempt=Path(attempt);plan=read(attempt/'execution.json')
    try:validate(plan,authorized=True)
    except TimeoutError:
        if dt.datetime.now(dt.timezone.utc)>=dt.datetime.fromisoformat(plan['delivery_deadline_utc']):raise
    if attempt.resolve()!=Path(plan['paths']['local_attempt']).resolve():raise ValueError('existing attempt ownership differs')
    connection=None;sftp=None
    try:
        shared=shared_transport(plan['project'],attempt);connection=shared.connect();sftp=shared.transport.open_sftp(connection)
        return observe(plan,attempt,shared,connection,sftp)
    except BaseException:
        from canonical_split_runtime import append
        append(attempt/'observer_events.jsonl',dict(status='OBSERVATION_NOT_COMPLETE',raw_error=traceback.format_exc(),
            utc=dt.datetime.now(dt.timezone.utc).isoformat(),stop_signal_sent=False,numerical_restart=False))
        return 1
    finally:
        if sftp:sftp.close()
        if connection:connection.close()

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--project',required=True);a.add_argument('--preflight',required=True);a.add_argument('--prepared',required=True);a.add_argument('--runtime',required=True)
    a=sub.add_parser('run');a.add_argument('--prepared',required=True);a.add_argument('--authorized',required=True)
    a=sub.add_parser('observe-existing');a.add_argument('--attempt',required=True)
    a=sub.add_parser('report');a.add_argument('--plan',required=True);a.add_argument('--recovered',required=True);a.add_argument('--out',required=True);a.add_argument('--numerical-exit',required=True,type=int);a.add_argument('--verification',required=True)
    a=p.parse_args()
    if a.command=='prepare':prepare(a.project,a.preflight,a.prepared,a.runtime);print('PREPARED_DISABLED_PAYLOAD');return 0
    if a.command=='report':
        plan=read(a.plan);verification=read(a.verification)
        result=report(plan,a.recovered,a.out,identity_passed=verification.get('status')=='PASS' and verification.get('source_identity_passed') is True,numerical_exit=a.numerical_exit)
        print(json.dumps(dict(status=result['status'],decision=result['decision'])));return exit_code(a.numerical_exit,result)
    if a.command=='observe-existing':return observe_existing(a.attempt)
    return execute(a.prepared,a.authorized)

if __name__=='__main__':raise SystemExit(main())
