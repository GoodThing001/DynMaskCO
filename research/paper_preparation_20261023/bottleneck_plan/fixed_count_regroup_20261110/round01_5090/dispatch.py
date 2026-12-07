"""Deploy once and recover the fixed fold0/train mechanism screen."""
import argparse
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
EXT = 'C-VRP_Cold-chainVehicleRoutingProblem'
FROZEN = PurePosixPath('/home/hzeng/project/MASKCO-Main/_ofs01r/w')
REMOTE = PurePosixPath('/home/hzeng/project/MASKCO-Main/_fcr01r')
PY = '/home/hzeng/envs/MASKCO_env/bin/python'
SESSION = 'maskco_fcr_round01_20261110'
DEPS = ('scripts/project_paths.py', 'scripts/static_profit/profit_core.py',
        'scripts/static_profit/experiment_scope.py', 'tools/preflight_publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
        'configs/static_delivery/publication_model_v1.json',
        'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_plan():
    import csv
    archived = ROOT / '_ofs01/recovered'
    frozen = archived / 'source' / EXT
    folds = read(frozen / DEPS[-1])['folds'][0]
    matrix = ROOT / EXT / 'results/static_delivery/order_flexible_split_20261108/attempt01/report/matrix_status_380.csv'
    with matrix.open(encoding='utf-8-sig', newline='') as stream:
        entries = [r for r in csv.DictReader(stream) if r['display_arm'] == 'C']
    source_pairs = {(r['case'], int(r['search_seed'])) for r in entries}
    if len(entries) != 76 or source_pairs != {(c, s) for c in folds['train'] for s in (8300, 8301)}:
        raise ValueError('unexpected train archive coverage')
    sources = []
    for r in entries:
        path = archived / 'outputs/cells' / r['id'] / 'terminal.json.gz'
        with gzip.open(path, 'rt', encoding='utf8') as stream:
            term = json.load(stream)
        endpoint = term['anytime']['60']
        inc, task = endpoint['incumbent'], term['task']
        if (r['status'] != 'COMPLETE' or endpoint['status'] != 'VALID' or not 0 <= inc['elapsed_s'] <= 60
                or task['case'] != r['case'] or task['fold'] != 0 or task['role'] != 'train'
                or term['removal_stream']['seed'] != int(r['search_seed'])
                or not inc['score']['independently_audited']
                or abs(inc['score']['net_benefit_U'] - float(r['U_60s'])) > 1e-7):
            raise ValueError(f"invalid archive endpoint {r['id']}")
        sources.append(dict(id=r['id'], case=r['case'], seed=int(r['search_seed']), geometry=r['geometry'],
                            routes=inc['routes'], score=inc['score'], task=task))
    scope = dict(schema='static-profit-scope-v1', status='ACTIVE_ACCESS_POLICY', scope_id=SESSION,
                 allowed=[dict(case=c, fold=0, role='train') for c in sorted(folds['train'])],
                 operations=['search'], artifacts=[])
    return dict(sources=sources, frozen_root=str(FROZEN), dependencies={f'{EXT}/{d}': sha(frozen / d) for d in DEPS},
                source_matrix=matrix.relative_to(ROOT).as_posix()), scope


def remote_python(tr, conn, code):
    return tr.remote_exec(conn, f'{PY} -B -X utf8 -c {shlex.quote(code)}')


def launch(tr):
    if (HERE / 'launch_intent.json').exists():
        raise RuntimeError('numerical launch already attempted')
    start = time.perf_counter()
    plan, scope = source_plan()
    resources = read(HERE / 'resources.json')
    cpu = resources['cpu']
    if not any('RTX 5090' in gpu for gpu in resources['gpus']):
        raise ValueError('5090 admission not confirmed')
    save(HERE / 'plan.json', plan)
    save(HERE / 'scope.json', scope)
    env = f'taskset -c {cpu} env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1'
    job = f'''#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt
timeout --kill-after=4s 300s {env} {PY} -B -X utf8 {REMOTE}/screen.py {REMOTE} {REMOTE}/outputs > {REMOTE}/run.log 2>&1
rc=$?
echo "$rc" > {REMOTE}/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt
exit "$rc"
'''
    job_path = HERE / 'job.sh'
    with job_path.open('xb') as stream:
        stream.write(job.encode('utf8'))
    files = {name: HERE / name for name in ('screen.py', 'plan.json', 'scope.json', 'job.sh')}
    files['fixed_count_regroup.py'] = ROOT / EXT / 'scripts/static_profit/fixed_count_regroup.py'
    expected = {name: sha(path) for name, path in files.items()}
    conn, _ = tr.connect(ROOT / '.vscode/sftp.json')
    try:
        remote_python(tr, conn, f'from pathlib import Path;p=Path({str(REMOTE)!r});p.mkdir();(p/"outputs").mkdir()')
        sftp = tr.open_sftp(conn)
        try:
            for name, source in files.items():
                tr.bounded(lambda: sftp.put(str(source), str(REMOTE / name)), 40, conn.close)
        finally:
            sftp.close()
        code = f'''from pathlib import Path
import hashlib,json,os,sys
r=Path({str(REMOTE)!r}); w=Path({str(FROZEN)!r})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {expected!r}.items())
p=json.loads((r/'plan.json').read_text())
assert all(sha(w/n)==h for n,h in p['dependencies'].items())
sys.path[:0]=[str(r),str(w/'{EXT}/scripts/static_profit')]
import screen, fixed_count_regroup, profit_core
from experiment_scope import Scope
s=Scope.from_dict(json.loads((r/'scope.json').read_text()))
assert len(s.allowed)==38 and s.operations==frozenset(('search',)) and not s.artifacts
assert os.sched_getaffinity(0)=={{{cpu}}}
print(json.dumps(dict(status='PASS',cpu={cpu},source_states=len(p['sources']),dependencies=len(p['dependencies']))))
'''
        qualification = json.loads(tr.remote_exec(conn, f'{env} {PY} -B -X utf8 -c {shlex.quote(code)}'))
        tr.remote_exec(conn, f'bash -n {REMOTE}/job.sh')
        save(HERE / 'qualification.json', qualification)
        save(HERE / 'launch_intent.json', dict(session=SESSION, remote=str(REMOTE), utc=utc(), inputs=expected,
                                               elapsed_before_launch_s=time.perf_counter() - start))
        tr.remote_exec(conn, f'tmux new-session -d -s {SESSION} {shlex.quote(f"bash {REMOTE}/job.sh")}')
        save(HERE / 'launched.json', dict(session=SESSION, utc=utc(), elapsed_s=time.perf_counter() - start))
        print(json.dumps(dict(status='LAUNCHED', session=SESSION, qualification=qualification)))
    finally:
        conn.close()


def observe(tr):
    intent = read(HERE / 'launch_intent.json')
    if (HERE / 'recovered').exists():
        raise RuntimeError('remote results already recovered')
    conn, _ = tr.connect(ROOT / '.vscode/sftp.json')
    try:
        code = f'''from pathlib import Path
import hashlib,json,subprocess
r=Path({str(REMOTE)!r}); p=r/'outputs/records.jsonl'; e=r/'run.exit'
state=dict(exit=int(e.read_text().strip()) if e.is_file() else None,
           tmux_alive=subprocess.run(['tmux','has-session','-t',{SESSION!r}],capture_output=True).returncode==0,
           records=len(p.read_text().splitlines()) if p.is_file() else 0)
if state['exit'] is not None:
 names=('run.exit','run.log','started_utc.txt','finished_utc.txt','outputs/records.jsonl','outputs/completion.json','outputs/failure.json')
 state['files']={{n:hashlib.sha256((r/n).read_bytes()).hexdigest() for n in names if (r/n).is_file()}}
 state['inputs_verified']=all(hashlib.sha256((r/n).read_bytes()).hexdigest()==h for n,h in {intent['inputs']!r}.items())
print(json.dumps(state))
'''
        state = json.loads(remote_python(tr, conn, code))
        print(json.dumps(state))
        if state['exit'] is None:
            return
        destination = HERE / 'recovered'
        destination.mkdir(exist_ok=False)
        sftp = tr.open_sftp(conn)
        try:
            for name, digest in state['files'].items():
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                tr.bounded(lambda: sftp.get(str(REMOTE / name), str(target)), 45, conn.close)
                if sha(target) != digest:
                    raise ValueError(f'recovered bytes differ for {name}')
        finally:
            sftp.close()
        save(destination / 'recovery.json', dict(**state, recovered_utc=utc(), download_verified=True))
    finally:
        conn.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('launch', 'observe'))
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / EXT / 'tools'))
    import action_calibration_t2_resume as transport

    transport.LOCAL = HERE
    {'launch': launch, 'observe': observe}[args.action](transport)
