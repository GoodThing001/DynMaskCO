"""Submit this case once, observe the same job, and recover its final originals."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import shlex
import socket
import subprocess
import sys
import tarfile
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as tr
tr.LOCAL = HERE
PYTHON = '/home/hzeng/envs/MASKCO_env/bin/python'
REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main/_xtwm01r')
SESSION = 'maskco_xtwm01r'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def event(kind, **values):
    with (HERE / 'execution_events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(event=kind, utc=dt.datetime.now(dt.timezone.utc).isoformat(), **values))+'\n')


def remaining():
    activity = read(HERE / 'activity_start.json')
    return 25200 - activity['historical_debit_s'] - activity['preclock_upper_bound_s'] - (time.perf_counter()-activity['started_monotonic_s'])


def execute(conn, code, *, environment='', deadline=None):
    seconds = min(150, remaining(), (deadline-time.perf_counter()) if deadline else 150)
    if seconds <= 0:
        raise TimeoutError('local stage/global deadline exhausted')
    return tr.bounded(lambda: tr.remote_exec(conn, environment + PYTHON + ' -B -X utf8 -c '+shlex.quote(code)), seconds, conn.close)


def select_server(deadline):
    conn = None
    try:
        conn, _ = tr.connect(ROOT / '.vscode/sftp.json')
        state = json.loads(execute(conn, "import json,os,shutil,subprocess;from pathlib import Path;print(json.dumps(dict(gpu=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free','--format=csv,noheader,nounits'],text=True,timeout=10).splitlines(),cpu=sorted(os.sched_getaffinity(0)),free=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free)))", deadline=deadline))
        eligible = [row for row in state['gpu'] if 'RTX 5090' in row and int(row.split(',')[-1].strip()) >= 5120]
        eligible.sort(key=lambda row: (int(row.split(',')[0]) != 1, int(row.split(',')[0])))
        if eligible and 0 in state['cpu'] and state['free'] >= 4*2**30:
            state.update(selected='5090', gpu_index=int(eligible[0].split(',')[0]), cpu_index=0)
            save(HERE / 'server_selection.json', state)
            conn.get_transport().set_keepalive(30)
            return conn, state
        event('5090_unavailable_before_numerical_start', state=state)
    except (OSError, socket.timeout, tr.paramiko.SSHException) as exc:
        event('5090_selection_unavailable', error_type=type(exc).__name__)
    if conn is not None:
        conn.close()
    # The authorized secondary host is Windows. Check its existing environment;
    # never install a backend or silently switch the frozen neural arm to CPU.
    other, _ = tr.connect(ROOT / '.vscode/sftp.3080.json')
    try:
        command = "powershell.exe -NoProfile -NonInteractive -Command \"& 'D:/anaconda/envs/cc_compare/python.exe' -B -X utf8 -c 'import os,json;print(json.dumps(dict(os=os.name)))'\""
        result = tr.bounded(lambda: tr.remote_exec(other, command), min(90, deadline-time.perf_counter()), other.close)
        state = dict(selected='3080', runtime_probe=result.strip())
        save(HERE / 'server_selection.json', state)
        raise RuntimeError('3080 requires the already installed Linux signal/CUDA-JAX execution environment; Windows runtime is not admitted for this locked worker')
    finally:
        other.close()


def launch(conn, selected, deadline):
    if (HERE / 'launch_intent.json').exists():
        raise RuntimeError('this case already attempted numerical launch')
    plan = read(HERE / 'plan.json')
    plan['runtime'].update(cpu=selected['cpu_index'], gpu=selected['gpu_index'])
    if plan != read(HERE / 'plan.json'):
        save(HERE / 'plan_pre_resource_selection.json', read(HERE / 'plan.json'))
        (HERE / 'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    seconds = min(18860, math.floor(remaining()-1800-180))
    if seconds < 18860:
        raise TimeoutError('fixed worker and recovery reserve cannot fit')
    env = (f"taskset -c {selected['cpu_index']} env CUDA_VISIBLE_DEVICES={selected['gpu_index']} "
           'JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 '
           'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 ')
    job = f'''#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt
timeout --kill-after=5s {seconds}s {env}{PYTHON} -B -X utf8 {REMOTE}/screen.py {REMOTE} {REMOTE}/outputs > {REMOTE}/run.log 2>&1 &
owned=$!
echo "$owned" > {REMOTE}/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt
echo "$rc" > {REMOTE}/run.exit
exit "$rc"
'''
    (HERE / 'job.sh').write_bytes(job.encode('utf-8'))
    names = ['screen.py','pilot_worker.py','native_screen.py','native_tail.py','xtw_adapter.py',
             'regroup.cpp','tail_kernel.py','kernel.py','round02_kernel.py','fixed_count_regroup.py',
             'checkpoint_catalog.json','plan.json','scope.json',
             'protocol_lock.json','PROTOCOL.md','job.sh','source_selection.json'] + [e['file'] for e in plan['derived_instances'].values()] + ['originals/'+e['source_name']+'.vrp' for e in plan['derived_instances'].values()]
    inputs = {name:sha(HERE/name) for name in names}
    execute(conn, f"from pathlib import Path;r=Path({str(REMOTE)!r});r.mkdir();(r/'outputs').mkdir();(r/'originals').mkdir()", deadline=deadline)
    sftp = tr.open_sftp(conn)
    try:
        for name in names:
            tr.bounded(lambda n=name:sftp.put(str(HERE/n),str(REMOTE/n)), min(45,deadline-time.perf_counter()),conn.close)
    finally:
        sftp.close()
    qualification = f'''import json,hashlib,sys,os,subprocess
from pathlib import Path
r=Path({str(REMOTE)!r});p=json.loads((r/'plan.json').read_text());w=Path(p['frozen_root'])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {inputs!r}.items())
assert all(sha(w/n)==h for n,h in p['dependencies'].items())
sys.path[:0]=[str(r),str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
import screen
screen.configure_runtime(p)
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)
screen.qualify(r,p)
print(json.dumps(dict(status='PASS',runtime=p['runtime'],source_identity='PASS',external_scope='validation only')))
'''
    result = json.loads(execute(conn, qualification, environment=env, deadline=deadline))
    tr.bounded(lambda:tr.remote_exec(conn,f'bash -n {REMOTE}/job.sh'),min(30,deadline-time.perf_counter()),conn.close)
    save(HERE / 'qualification.json', result)
    if remaining() < 18860+1800 or time.perf_counter() >= deadline:
        raise TimeoutError('remaining budget cannot cover one worker and recovery')
    save(HERE / 'launch_intent.json',dict(remote=str(REMOTE),session=SESSION,inputs=inputs,
         utc=dt.datetime.now(dt.timezone.utc).isoformat(),wall_cap_s=seconds,server=selected['selected']))
    tr.bounded(lambda:tr.remote_exec(conn,f'tmux new-session -d -s {SESSION} {shlex.quote("bash "+str(REMOTE/"job.sh"))}'),30,conn.close)
    save(HERE / 'launched.json',dict(status='LAUNCHED',utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    event('single_numerical_worker_launched')


def observe(conn):
    program = f'''import json,subprocess
from pathlib import Path
r=Path({str(REMOTE)!r});e=r/'run.exit';p=r/'outputs/progress.json'
v=json.loads(p.read_text()) if p.is_file() else {{}}
print(json.dumps(dict(exit=int(e.read_text()) if e.is_file() else None,tmux_alive=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,phase=v.get('phase'),current=v.get('current'),ledger=v.get('ledger'),elapsed_s=v.get('elapsed_s'))))
'''
    return json.loads(execute(conn, program))


def enter_recovery():
    path=HERE/'recovery_stage_start.json'
    if not path.exists():save(path,dict(started_monotonic_s=time.perf_counter(),utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    return read(path)['started_monotonic_s']+1800


def recover(conn, state):
    began = time.perf_counter()
    deadline = min(enter_recovery(), began + remaining())
    if state['exit'] is None or state['tmux_alive']:
        raise RuntimeError('owned worker exit not yet confirmed')
    intent = read(HERE / 'launch_intent.json')
    program = f'''from pathlib import Path
import hashlib,json,tarfile
r=Path({str(REMOTE)!r})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert (r/'run.exit').is_file()
names={list(intent['inputs'])!r}+['run.exit','run.log','started_utc.txt','finished_utc.txt','owned_timeout.pid']
files=[r/n for n in names if (r/n).is_file()]+sorted(p for p in (r/'outputs').rglob('*') if p.is_file())
manifest={{p.relative_to(r).as_posix():sha(p) for p in files}}
assert all(sha(r/n)==h for n,h in {intent['inputs']!r}.items())
with (r/'archive_manifest.json').open('x') as f:json.dump(manifest,f)
with tarfile.open(r/'originals.tar.gz','x:gz') as archive:
 for p in files+[r/'archive_manifest.json']:archive.add(p,arcname=p.relative_to(r).as_posix(),recursive=False)
print(json.dumps(dict(archive_sha256=sha(r/'originals.tar.gz'),members=len(files)+1,worker_exit=int((r/'run.exit').read_text()))))
'''
    packed = json.loads(execute(conn, program, deadline=deadline))
    sftp = tr.open_sftp(conn)
    try:
        tr.bounded(lambda:sftp.get(str(REMOTE/'originals.tar.gz'),str(HERE/'originals.tar.gz')),min(600,deadline-time.perf_counter()),conn.close)
    finally:
        sftp.close()
    if sha(HERE/'originals.tar.gz') != packed['archive_sha256']:
        raise ValueError('download differs from owned archive')
    destination = HERE/'recovered';destination.mkdir(exist_ok=False)
    with tarfile.open(HERE/'originals.tar.gz','r:gz') as archive:
        archive.extractall(destination,filter='data')
    manifest = read(destination/'archive_manifest.json')
    if any(sha(destination/name)!=expected for name,expected in manifest.items()):
        raise ValueError('archive member differs from final original')
    save(HERE/'RECOVERY.json',dict(status='PASS',**packed,verified_members=len(manifest),
         elapsed_s=time.perf_counter()-began,worker_exited=True,originals_unchanged=True,
         utc=dt.datetime.now(dt.timezone.utc).isoformat()))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('run','observe'));args=parser.parse_args()
    conn=None;stage='selection';first_error=None
    try:
        if args.action=='run':
            if (HERE/'execution_started.json').exists():raise RuntimeError('single execution already consumed')
            save(HERE/'execution_started.json',dict(authorization='AUTHORIZED_TAIL_LABELLED_XTW_MULTIGEOMETRY_ONCE',utc=dt.datetime.now(dt.timezone.utc).isoformat()))
            activity=read(HERE/'activity_start.json')
            if time.perf_counter()-activity['started_monotonic_s']+activity['preclock_upper_bound_s']>activity['preparation_cap_s']:
                raise TimeoutError('remaining engineering preparation protection')
            qualification_deadline=time.perf_counter()+min(600,remaining()-18860-1800)
            conn,selected=select_server(qualification_deadline)
            stage='qualification';launch(conn,selected,qualification_deadline)
        else:
            if not (HERE/'launch_intent.json').exists():raise RuntimeError('no existing owned job')
            conn,_=tr.connect(ROOT/'.vscode/sftp.json')
        stage='worker'
        previous=None
        while True:
            state=observe(conn)
            marker=(state['phase'],(state['ledger'] or {}).get('complete'))
            if marker!=previous or state['exit'] is not None:
                print(json.dumps(state),flush=True);event('observed_existing_job',state=state);previous=marker
            if state['exit'] is not None and not state['tmux_alive']:break
            if remaining()<1800:raise TimeoutError('global recovery reserve reached')
            time.sleep(30)
        stage='recovery';recover(conn,state)
        stage='report'
        subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'report.py')],check=True,timeout=max(1,min(300,remaining(),enter_recovery()-time.perf_counter())))
        return 0 if state['exit']==0 else 1
    except BaseException:
        first_error=traceback.format_exc()
        save(HERE/'dispatch_failure.json',dict(status='NOT_COMPLETE',stage=stage,error=first_error,remaining_s=remaining()))
        # Stop only this batch's durable timeout supervisor, then recover once.
        if conn is not None and (HERE/'launch_intent.json').exists() and not (HERE/'RECOVERY.json').exists():
            try:
                state=observe(conn)
                if state['exit'] is None:
                    execute(conn,f"import os,signal;from pathlib import Path;r=Path({str(REMOTE)!r});p=int((r/'owned_timeout.pid').read_text());cmd=Path('/proc')/str(p)/'cmdline';assert str(r).encode() in cmd.read_bytes();os.kill(p,signal.SIGTERM)")
                    for _ in range(6):
                        time.sleep(1);state=observe(conn)
                        if state['exit'] is not None and not state['tmux_alive']:break
                recover(conn,state)
            except BaseException:
                save(HERE/'recovery_failure.json',dict(error=traceback.format_exc(),original_failure=first_error))
        if (HERE/'RECOVERY.json').exists() and not (HERE/'summary.json').exists():
            subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'report.py')],timeout=max(1,min(300,remaining(),enter_recovery()-time.perf_counter())))
        return 1
    finally:
        if conn is not None:conn.close()
        if not (HERE/'activity_close.json').exists():
            activity=read(HERE/'activity_start.json')
            elapsed=time.perf_counter()-activity['started_monotonic_s']
            save(HERE/'activity_close.json',dict(status='NOT_COMPLETE',phase=stage,
                 first_failure=first_error,metered_activity_s=elapsed,
                 preclock_actual_s='UNKNOWN',preclock_upper_bound_s=activity['preclock_upper_bound_s'],
                 cumulative_debit_s=elapsed+activity['preclock_upper_bound_s'],
                 total_guard_s=25200,remaining_s=remaining(),closed_utc=dt.datetime.now(dt.timezone.utc).isoformat()))


if __name__=='__main__':
    raise SystemExit(main())
