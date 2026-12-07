"""Explicitly authorized continuous transport, execution and evidence delivery."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
import zipfile
from feasible_archive_io import read, write, binding


def stages(*actions):
    for action in actions:
        action()


def collector(plan):
    """Same explicit binding is used by deployment, worker and recovery."""
    paths = binding(plan)
    return '''from pathlib import Path
import json,hashlib,zipfile
def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as stream:
  for b in iter(lambda:stream.read(1048576),b''):h.update(b)
 return h.hexdigest()
p=json.loads(%r)
w=Path(p['workspace']);o=Path(p['outputs']);r=Path(p['root']);d=Path(p['recovery'])
d.mkdir(parents=True,exist_ok=False)
m=json.loads(Path(p['manifest']).read_text())
identity={n:digest(w/n)==h for n,h in m.items()}
if not all(identity.values()):raise ValueError('payload source identity changed')
if 4*sum(f.stat().st_size for f in o.rglob('*') if f.is_file())+8*sum((w/n).stat().st_size for n in m)>10*2**30:raise RuntimeError('10GiB evidence-copy reserve')
files={}
with zipfile.ZipFile(d/'evidence.zip','x',zipfile.ZIP_DEFLATED) as z:
 for f in o.rglob('*'):
  if f.is_file():
   n='outputs/'+f.relative_to(o).as_posix();z.write(f,n);files[n]=digest(f)
 for n in m:
  b=(w/n).read_bytes();name='source/'+n;z.writestr(name,b);files[name]=hashlib.sha256(b).hexdigest()
 for f in r.iterdir():
  if f.is_file() and f.name not in ('payload.zip',):
   b=f.read_bytes();n='root/'+f.name;z.writestr(n,b);files[n]=hashlib.sha256(b).hexdigest()
 (d/'output_manifest.json').write_text(json.dumps(files))
 z.writestr('output_manifest.json',json.dumps(files))
(d/'postrun_identity.json').write_text(json.dumps(dict(status='PASS',files=identity)))
print(json.dumps(dict(status='PASS',archive_sha256=digest(d/'evidence.zip'),files=len(files))))
''' % json.dumps(paths)


def job(plan, python):
    p = binding(plan); runtime = plan['runtime']; q = shlex.quote
    command = [python, '-B', p['workspace'] + '/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/feasible_archive_worker.py',
        '--plan', p['workspace'] + '/execution.json', '--out', p['outputs']]
    remaining = int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    if remaining <= 0:
        raise TimeoutError('worker protection exhausted before launch')
    return '\n'.join(['#!/bin/bash', 'set -u', 'ulimit -c 0', 'unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        'date -u +%Y-%m-%dT%H:%M:%SZ > ' + q(p['root'] + '/started_utc.txt'),
        f'timeout --kill-after=3s {remaining}s taskset -c {runtime["cpu"]} ' + ' '.join(map(q, command)) + ' > ' + q(p['root'] + '/run.log') + ' 2>&1',
        'rc=$?', 'echo "$rc" > ' + q(p['root'] + '/run.exit'),
        'date -u +%Y-%m-%dT%H:%M:%SZ > ' + q(p['root'] + '/finished_utc.txt'), 'exit "$rc"', ''])


def execute(prepared, project, attempt, short, authorized):
    if authorized != 'AUTHORIZED_FEASIBLE_ARCHIVE_ONCE':
        raise ValueError('new explicit package execution authorization required')
    prepared, project, attempt, short = map(lambda p: Path(p).resolve(), (prepared, project, attempt, short))
    plan = read(prepared / 'execution_DRAFT.json')
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ[key]='1'
    import psutil
    local_process=psutil.Process();local_process.cpu_affinity([local_process.cpu_affinity()[0]])
    prep = read(prepared / 'preparation_accounting.json')['implementation_wall_s']
    if prep >= plan['time_limits']['implementation_s']:
        raise TimeoutError('preparation already exhausted implementation allocation')
    if short.exists() or attempt.exists():
        raise FileExistsError('new attempt and short workspace required; recovery needs separate authorization')
    attempt.mkdir(parents=True); short.mkdir()
    active = dt.datetime.now(dt.timezone.utc); deadline = active + dt.timedelta(seconds=14400-prep)
    plan.update(authorization=authorized, active_start_utc=active.isoformat(), delivery_deadline_utc=deadline.isoformat(),
        worker_deadline_utc=(deadline-dt.timedelta(seconds=1500)).isoformat())
    def time_guard():
        if dt.datetime.now(dt.timezone.utc) >= deadline:
            raise TimeoutError('cumulative end-to-end protection')
    e = project / 'C-VRP_Cold-chainVehicleRoutingProblem'
    sys.path.insert(0, str(e / 'tools'))
    import contextual_removal_transport as shared
    shared.LOCAL=attempt; shared.transport.LOCAL=attempt
    c = None; s = None; numerical_finished = False; post_started = None
    try:
        c = shared.connect(); s = shared.transport.open_sftp(c)
        # Exactly one resource inventory/admission; no polling for a better device.
        start = time.monotonic()
        code = "import os;os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});import psutil,subprocess,json,shutil; a=sorted(os.sched_getaffinity(0)); print(json.dumps(dict(cpus=a,ram=psutil.virtual_memory().available/2**30,disk=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,memory.free','--format=csv,noheader,nounits'],text=True))))"
        inventory = json.loads(shared.execute(c, code)); write(attempt/'admission.json', inventory, new=True)
        gpu = next((r.split(',') for r in inventory['gpus'].splitlines() if '5090' in r and float(r.split(',')[3]) >= 5120), None)
        if not gpu or inventory['ram'] < 4 or inventory['disk'] < 10 or time.monotonic()-start > 600:
            raise RuntimeError('single resource admission failed')
        plan['runtime'] = dict(cpu=inventory['cpus'][0], gpu_index=int(gpu[0]), gpu_uuid=gpu[1].strip(), threads=1, shared=True)
        plan['workspace'] = binding(plan)['workspace']
        write(attempt/'execution.json', plan, new=True)
        paths = binding(plan); scope = read(prepared/'scope_DRAFT.json'); scope['status']='ACTIVE_ACCESS_POLICY'
        write(attempt/'scope.json', scope, new=True)
        seed = project / plan['dependency_payload']; manifest = {}
        with zipfile.ZipFile(seed) as original, zipfile.ZipFile(attempt/'payload.zip','x',zipfile.ZIP_DEFLATED) as package:
            for name in original.namelist():
                if name.startswith(('C-VRP_Cold-chainVehicleRoutingProblem/', 'MASKCO_code/')) and not name.endswith('/'): 
                    raw=original.read(name); package.writestr(name,raw); manifest[name]=hashlib.sha256(raw).hexdigest()
            for file in (prepared/'src').glob('*.py'):
                name='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+file.name
                if name in manifest:raise ValueError('duplicate payload member')
                raw=file.read_bytes(); package.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
            name='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_accounting.py'
            if name not in manifest:
                raw=(prepared/'dependencies/terminal_sequence_accounting.py').read_bytes();package.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
            for name in ('execution.json','scope.json'):
                raw=(attempt/name).read_bytes();package.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
            package.writestr('payload_manifest.json',json.dumps(manifest))
        write(attempt/'payload_manifest.json',manifest,new=True)
        (attempt/'job.sh').write_bytes(job(plan,shared.PY).encode())
        from static_rrp_remote import parents
        try:s.stat(paths['root'])
        except FileNotFoundError:parents(s,paths['workspace'])
        else:raise FileExistsError(paths['root'])
        for name in ('payload.zip','job.sh'):s.put(str(attempt/name),paths['root']+'/'+name)
        if s.open(paths['root']+'/job.sh','rb').read() != (attempt/'job.sh').read_bytes():raise ValueError('job readback mismatch')
        shared.transport.remote_exec(c,'bash -n '+shlex.quote(paths['root']+'/job.sh'))
        preflight = "from pathlib import Path;import zipfile,json,hashlib,sys,signal;w=Path(%r);zipfile.ZipFile(%r).extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==v for n,v in m.items());sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts'));sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'));import feasible_archive_worker as f,profit_core,profit_search,timed_search,profit_neural;from experiment_scope import Scope;from project_paths import validate_layout;validate_layout();p=json.loads((w/'execution.json').read_text());assert f.check_config(p)=='PASS_FEASIBLE_ARCHIVE_CONFIG';assert Scope.from_dict(json.loads((w/'scope.json').read_text())).allowed==frozenset((0,'train',x) for x in f.CASES);assert signal.SIGUSR1 and signal.SIGALRM and signal.setitimer;assert not Path(p['paths']['outputs']).exists();assert hashlib.sha256((Path(p['checkpoint_reference']['remote_directory'])/'checkpoint.json').read_bytes()).hexdigest()==p['checkpoint_reference']['metadata_sha256'];print('PASS_FEASIBLE_ARCHIVE_ENTRY')" % (paths['workspace'],paths['root']+'/payload.zip')
        env='env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= '
        response=shared.transport.remote_exec(c,f'taskset -c {plan["runtime"]["cpu"]} '+env+shared.PY+' -B -c '+shlex.quote(preflight))
        if response.strip()!='PASS_FEASIBLE_ARCHIVE_ENTRY':raise ValueError('actual preflight entry failed')
        if prep+(dt.datetime.now(dt.timezone.utc)-active).total_seconds()>plan['time_limits']['implementation_s']:raise TimeoutError('implementation allocation')
        time_guard();write(attempt/'launch_once.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
        shared.transport.remote_exec(c,'tmux new-session -d -s feasible_archive_20261030 '+shlex.quote('bash '+paths['root']+'/job.sh'))
        # Foreground completion waiting; creates no automation and never sends a signal.
        while True:
            time_guard()
            try:
                with s.open(paths['root']+'/run.exit') as stream:exit_code=int(stream.read())
                break
            except FileNotFoundError:time.sleep(30)
        numerical_finished=True;post_started=time.monotonic()
        write(attempt/'recovery_once.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
        transfer = {}
        def collect():
            command=f'taskset -c {plan["runtime"]["cpu"]} '+shared.PY+' -B -c '+shlex.quote(collector(plan))
            transfer['collection'] = json.loads(shared.transport.remote_exec(c,command))
        def download():
            for name in ('evidence.zip','postrun_identity.json'):
                s.get(paths['recovery']+'/'+name,str(attempt/name))
        def verify():
            if hashlib.sha256((attempt/'evidence.zip').read_bytes()).hexdigest()!=transfer['collection']['archive_sha256']:
                raise ValueError('archive download mismatch')
            with zipfile.ZipFile(attempt/'evidence.zip') as z:z.extractall(short)
            output_manifest=read(short/'output_manifest.json')
            if not all(hashlib.sha256((short/n).read_bytes()).hexdigest()==h for n,h in output_manifest.items()):raise ValueError('downloaded file identity mismatch')
            write(attempt/'download_verification.json',dict(status='PASS',files=len(output_manifest)),new=True)
        def deliver():
            time_guard()
            from feasible_archive_report import report
            transfer['report']=report(short/'outputs',attempt/'report',identities_passed=True,within_budget=exit_code==0,
                budget_check=lambda:time.monotonic()-post_started<=1500 and dt.datetime.now(dt.timezone.utc)<deadline,plan=plan)
        stages(collect,download,verify,deliver)
        result=transfer['report']
        write(attempt/'delivery_accounting.json',dict(status=result['status'],preparation_s=prep,
            execution_wall_s=(dt.datetime.now(dt.timezone.utc)-active).total_seconds(),delivery_s=time.monotonic()-post_started,
            numerical_exit=exit_code,numerical_finished=numerical_finished),new=True)
        if time.monotonic()-post_started>1500:raise TimeoutError('delivery allocation exhausted')
        time_guard();return result
    except BaseException as exc:
        write(attempt/'delivery_failure.json',dict(status='NOT_COMPLETE',error=type(exc).__name__+': '+str(exc),
            numerical_finished=numerical_finished,preparation_s=prep,elapsed_s=(dt.datetime.now(dt.timezone.utc)-active).total_seconds()),new=True)
        raise
    finally:
        if s:s.close()
        if c:c.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--prepared',required=True);p.add_argument('--project',required=True)
    p.add_argument('--attempt',required=True);p.add_argument('--short',required=True);p.add_argument('--authorized',required=True)
    a=p.parse_args();result=execute(a.prepared,a.project,a.attempt,a.short,a.authorized)
    print(result['status']+' '+result['decision'])
    if result['status']!='COMPLETE':raise SystemExit(1)


if __name__=='__main__':main()
