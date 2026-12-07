"""A single supervised 5090 job and read-only recovery for a research round."""
from pathlib import Path, PurePosixPath
import datetime as dt
import hashlib
import json
import shlex
import sys
import time

HOME = Path(__file__).resolve().parent
ROOT = next(p for p in HOME.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
EXT = 'C-VRP_Cold-chainVehicleRoutingProblem'
PY = '/home/hzeng/envs/MASKCO_env/bin/python'


def connect(local):
    sys.path.insert(0, str(ROOT / EXT / 'tools'))
    import action_calibration_t2_resume as tr

    tr.LOCAL = local
    client, _ = tr.connect(ROOT / '.vscode/sftp.json')
    return tr, client


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    with path.open('x', encoding='utf8') as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def execute(tr, conn, program, prefix=''):
    return tr.remote_exec(conn, f'{prefix}{PY} -B -X utf8 -c {shlex.quote(program)}')


def submit(local, name, plan, scope, files, *, seconds, cpu=0, gpu=None, prepare=''):
    """Upload named inputs, check imports and identities, then start one owned tmux."""
    started = time.perf_counter()
    if (local / 'launch_intent.json').exists():
        raise ValueError('round has already attempted numerical launch')
    remote = PurePosixPath('/home/hzeng/project/MASKCO-Main') / name
    session = 'maskco_' + name.strip('_')
    environment = ('env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu' if gpu is None else
                   f'env CUDA_VISIBLE_DEVICES={gpu} JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125')
    environment = (f'taskset -c {cpu} {environment} OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 '
                   'MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 ')
    save(local / 'plan.json', plan)
    save(local / 'scope.json', scope)
    job = f'''#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {remote}/started_utc.txt
timeout --kill-after=5s {seconds}s {environment}{PY} -B -X utf8 {remote}/screen.py {remote} {remote}/outputs > {remote}/run.log 2>&1
rc=$?
echo "$rc" > {remote}/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > {remote}/finished_utc.txt
exit "$rc"
'''
    with (local / 'job.sh').open('xb') as stream:
        stream.write(job.encode('utf8'))
    files = {**files, **{n: local / n for n in ('plan.json', 'scope.json', 'job.sh')}}
    expected = {n: digest(p) for n, p in files.items()}
    tr, conn = connect(local)
    try:
        execute(tr, conn, f'from pathlib import Path;r=Path({str(remote)!r});r.mkdir();(r/"outputs").mkdir()')
        sftp = tr.open_sftp(conn)
        try:
            for n, file in files.items():
                tr.bounded(lambda: sftp.put(str(file), str(remote / n)), 45, conn.close)
        finally:
            sftp.close()
        code = f'''import json,hashlib,sys,os
from pathlib import Path
r=Path({str(remote)!r}); p=json.loads((r/'plan.json').read_text()); w=Path(p['frozen_root'])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {expected!r}.items())
assert all(sha(w/n)==h for n,h in p['dependencies'].items())
sys.path[:0]=[str(r),str(w/'{EXT}/scripts/static_profit')]
import screen,profit_core
from experiment_scope import Scope
s=Scope.from_dict(json.loads((r/'scope.json').read_text()))
assert s.allowed and all(role=='train' for _,role,_ in s.allowed)
assert os.sched_getaffinity(0)=={{{cpu}}}
{prepare}
print(json.dumps(dict(status='PASS',cpu={cpu},gpu={gpu!r},allowed=len(s.allowed))))
'''
        preflight = json.loads(execute(tr, conn, code, environment))
        tr.remote_exec(conn, f'bash -n {remote}/job.sh')
        save(local / 'qualification.json', preflight)
        save(local / 'launch_intent.json', dict(remote=str(remote), session=session, inputs=expected, utc=utc(),
                                                wall_cap_s=seconds, intake_s=time.perf_counter() - started))
        tr.remote_exec(conn, f'tmux new-session -d -s {session} {shlex.quote(f"bash {remote}/job.sh")}')
        save(local / 'launched.json', dict(session=session, utc=utc(), elapsed_s=time.perf_counter() - started))
        print(json.dumps(dict(status='LAUNCHED', session=session, qualification=preflight)))
    finally:
        conn.close()


def observe(local):
    plan = read(local / 'launch_intent.json')
    remote = PurePosixPath(plan['remote'])
    if (local / 'recovered').exists():
        raise RuntimeError('this round already has a local recovery directory')
    tr, conn = connect(local)
    try:
        code = f'''from pathlib import Path
import hashlib,json,subprocess
r=Path({str(remote)!r}); e=r/'run.exit'; f=r/'outputs/records.jsonl'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=dict(exit=int(e.read_text().strip()) if e.is_file() else None,
       tmux_alive=subprocess.run(['tmux','has-session','-t',{plan['session']!r}],capture_output=True).returncode==0,
       records=len(f.read_text().splitlines()) if f.is_file() else 0)
if s['exit'] is not None:
 files=[r/n for n in ('run.exit','run.log','started_utc.txt','finished_utc.txt') if (r/n).is_file()]
 files+=sorted(x for x in (r/'outputs').rglob('*') if x.is_file())
 s['files']={{p.relative_to(r).as_posix():sha(p) for p in files}}
 s['inputs_verified']=all(sha(r/n)==h for n,h in {plan['inputs']!r}.items())
print(json.dumps(s))
'''
        state = json.loads(execute(tr, conn, code))
        print(json.dumps({k: v for k, v in state.items() if k != 'files'}))
        if state['exit'] is None:
            return
        destination = local / 'recovered'
        destination.mkdir(exist_ok=False)
        sftp = tr.open_sftp(conn)
        try:
            for name, expected in state['files'].items():
                path = destination / name
                path.parent.mkdir(parents=True, exist_ok=True)
                tr.bounded(lambda: sftp.get(str(remote / name), str(path)), 60, conn.close)
                if digest(path) != expected:
                    raise ValueError(f'archive output differs for {name}')
        finally:
            sftp.close()
        save(destination / 'recovery.json', dict(**state, recovered_utc=utc(), download_verified=True))
    finally:
        conn.close()
