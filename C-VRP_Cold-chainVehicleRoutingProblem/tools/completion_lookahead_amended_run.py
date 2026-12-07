"""Transport for the approved final accounting repair and 129-cell continuation."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import zipfile
import hashlib

import completion_lookahead_study as study

OLD=study.LOCAL
LOCAL=OLD/'attempt03'
REMOTE=study.REMOTE.rsplit('/',1)[0]+'/attempt03'
SESSION='completion_lookahead_20261027_attempt03'
study.LOCAL=LOCAL;study.REMOTE=REMOTE
study.shared.LOCAL=LOCAL;study.shared.REMOTE=REMOTE;study.shared.transport.LOCAL=LOCAL
read=study.read;save=study.save;PY=study.PY
WORKER='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_amended_worker.py'


def inventory():study.inventory()


def package():
    plan=read(LOCAL/'execution_before_resources.json')
    plan['locked_matrices']=read(OLD/'attempt02/execution.json')['locked_matrices']
    inventory=read(LOCAL/'remote_inventory.json')
    runtime=plan['runtime']
    if runtime['cpu'] not in inventory['allowed_cpus']:raise ValueError('original CPU unavailable')
    if runtime['gpu_uuid'] not in inventory['gpus']:raise ValueError('original GPU unavailable')
    save(LOCAL/'execution.json',plan)
    names=[n for n in read(OLD/'attempt02/payload_manifest.json') if n.startswith(('C-VRP_','MASKCO_code/'))]
    names += [WORKER,'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_accounting.py',
              'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_completion_lookahead_amendment.py']
    manifest={}
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in sorted(set(names)):
            raw=(study.ROOT/n).read_bytes();manifest[n]=hashlib.sha256(raw).hexdigest();z.writestr(n,raw)
        for n in ('execution.json','scope.json'):
            raw=(LOCAL/n).read_bytes();manifest[n]=hashlib.sha256(raw).hexdigest();z.writestr(n,raw)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    remaining=int((dt.datetime.fromisoformat(plan['deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    job=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=4s {remaining}s taskset -c {runtime["cpu"]} {PY} -B {REMOTE}/workspace/{WORKER} --plan {REMOTE}/workspace/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',
        f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"','']
    (LOCAL/'job.sh').write_bytes('\n'.join(job).encode())
    save(LOCAL/'locked_commands.json',dict(worker=WORKER,session=SESSION,remote=REMOTE,runtime=runtime,
        files=len(manifest),single_start=True,post_reserve_s=600))
    print(json.dumps(dict(files=len(manifest),runtime=runtime,bytes=(LOCAL/'payload.zip').stat().st_size)))


def deploy():study.deploy()


def regress():
    if (LOCAL/'regression_attempt.json').exists():raise RuntimeError('regression already attempted')
    save(LOCAL/'regression_attempt.json',dict(start_utc=dt.datetime.now(dt.timezone.utc).isoformat(),once=True))
    plan=read(LOCAL/'execution.json');c=study.shared.connect()
    try:
        code='''from pathlib import Path
import ast,json,os,subprocess,sys,time
r=Path(REMOTE);w=r/'workspace';scratch=r/'regression';scratch.mkdir()
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import completion_lookahead_amended_worker as worker
import completion_lookahead_accounting as accounting
assert worker.Quota is accounting.Quota and worker.instrument is accounting.instrument
assert worker.solve_classical is accounting.solve_classical
for name in (WORKER,'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_accounting.py','C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_completion_lookahead_amendment.py'):
 raw=(w/name).read_bytes();assert b'\\r' not in raw and not raw.startswith(b'\\xef\\xbb\\xbf') and raw.endswith(b'\\n');ast.parse(raw)
env=dict(os.environ,COMPLETION_AMENDMENT_TEST_SCRATCH=str(scratch),STATIC_PROFIT_SCOPE_FILE=str(w/'scope.json'))
start=time.perf_counter()
with (r/'regression.log').open('xb') as log:
 p=subprocess.run([sys.executable,'-B',str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_completion_lookahead_amendment.py')],env=env,stdout=log,stderr=subprocess.STDOUT,timeout=65)
value=dict(status='PASS' if p.returncode==0 else 'FAIL',exit=p.returncode,elapsed_s=time.perf_counter()-start,real_instances=0,real_searches=0,real_rebuilds=0)
(r/'regression.json').write_text(json.dumps(value));print(json.dumps(value))
'''.replace('REMOTE',repr(REMOTE)).replace('WORKER',repr(WORKER))
        cmd=f'taskset -c {plan["runtime"]["cpu"]} env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '+PY+' -B -c '+shlex.quote(code)
        value=json.loads(study.shared.transport.remote_exec(c,cmd));save(LOCAL/'regression.json',value)
        log=study.shared.execute(c,"from pathlib import Path;print((Path("+repr(REMOTE)+")/'regression.log').read_text())")
        (LOCAL/'regression.log').write_text(log,encoding='utf-8');print(json.dumps(value));print(log)
        if value['status']!='PASS':raise RuntimeError('final engineering regression failed; STOP')
    finally:c.close()


def start():
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    assert read(LOCAL/'regression.json')['status']=='PASS'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('single start already attempted')
    if dt.datetime.now(dt.timezone.utc)>dt.datetime.fromisoformat(read(LOCAL/'execution.json')['implementation_deadline_utc']):raise TimeoutError('cumulative implementation limit')
    save(LOCAL/'start_attempt.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),repair=2,once=True))
    c=study.shared.connect()
    try:
        study.shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,once=True))
    finally:c.close()


def status():
    c=study.shared.connect()
    try:
        code="""from pathlib import Path
import json
r=Path(REMOTE);p=r/'outputs/progress.jsonl'
events=[json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
last=events[-1] if events else {};done=[v for v in events if v['phase']=='cell_complete']
versions=[v for v in events if v['phase'] in ('version_complete','final_complete','selected_for_final')]
completion=json.loads((r/'outputs/completion.json').read_text()) if (r/'outputs/completion.json').exists() else None
v=dict(exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
phase=last.get('phase'),id=last.get('id'),elapsed_s=last.get('elapsed_s'),
valid=last.get('ledger',{}).get('search_units_complete'),new_starts=last.get('ledger',{}).get('new_search_starts'),
last_completed=done[-1]['id'] if done else None,
quota={k:done[-1]['quota'][k] for k in ('core_strict','post_closing_strict','independent','forward_attempts','total')} if done else None,
versions=[dict(phase=x['phase'],version=x.get('version'),selected=x.get('selected'),mean_R_B=x.get('report',{}).get('mean_R_B'),mean_R_ALNS=x.get('report',{}).get('mean_R_ALNS')) for x in versions],
completion_status=completion.get('status') if completion else None,
decision=completion.get('decision') if completion else None,error=completion.get('error') if completion else None)
print(json.dumps(v))
""".replace('REMOTE',repr(REMOTE))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        value=json.loads(study.shared.transport.remote_exec(c,f'taskset -c {cpu} '+PY+' -B -c '+shlex.quote(code)))
        save(LOCAL/'last_status.json',value)
        with (LOCAL/'observations.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),**value))+'\n')
        print(json.dumps(value),flush=True)
        return value
    finally:c.close()


def wait():
    import time
    while True:
        value=status()
        if value['exit'] is not None:return
        time.sleep(50)


def detail():
    c=study.shared.connect()
    try:
        code="""from pathlib import Path
import json,math
r=Path(REMOTE)/'outputs';v={}
for p in r.glob('*/summary.json'):
 s=json.loads(p.read_text());per=s['per_case'];arms=next(iter(per.values())).keys()
 metrics={a:{k:math.fsum(per[c][a][k] for c in per)/4 for k in per[next(iter(per))][a]} for a in arms}
 v[p.parent.name]=dict(mean_R_B=s['mean_R_B'],mean_R_ALNS=s['mean_R_ALNS'],mean_R_Q=s['mean_R_Q'],per_case_R_B=s['R_B'],
  cost_means=metrics,counts=s['counts'],phase_seconds=s['phase_seconds'],audit=s['audit'])
print(json.dumps(v))
""".replace('REMOTE',repr(REMOTE))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        value=json.loads(study.shared.transport.remote_exec(c,f'taskset -c {cpu} '+PY+' -B -c '+shlex.quote(code)))
        save(LOCAL/'stage_details.json',value);print(json.dumps(value))
    finally:c.close()
def pull():
    import time
    begin=time.perf_counter();started=dt.datetime.now(dt.timezone.utc).isoformat()
    c=study.shared.connect();s=None
    try:
        code="""from pathlib import Path
import json,hashlib,zipfile
r=Path(REMOTE);w=r/'workspace';src=json.loads((w/'payload_manifest.json').read_text())
changed=[n for n,h in src.items() if hashlib.sha256((w/n).read_bytes()).hexdigest()!=h]
(r/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if not changed else 'FAIL',files=len(src),changed=changed)))
files=[p for directory in ('outputs','regression') for p in (r/directory).rglob('*') if p.is_file()]
files += [r/n for n in ('run.log','run.exit','started_utc.txt','finished_utc.txt','preflight.json','postrun_identity.json','regression.json','regression.log','job.sh') if (r/n).is_file()]
m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(r/'output_manifest.json').write_text(json.dumps(m))
with zipfile.ZipFile(r/'delivery.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,p.relative_to(r).as_posix())
 z.write(r/'output_manifest.json','output_manifest.json')
print(json.dumps(dict(files=len(files),bytes=(r/'delivery.zip').stat().st_size)))
""".replace('REMOTE',repr(REMOTE))
        print(study.shared.execute(c,code));s=study.shared.transport.open_sftp(c)
        s.get(REMOTE+'/delivery.zip',str(LOCAL/'delivery.zip'))
        dest=LOCAL/'remote';dest.mkdir(exist_ok=False)
        zipfile.ZipFile(LOCAL/'delivery.zip').extractall(dest)
        manifest=read(dest/'output_manifest.json')
        bad=[n for n,h in manifest.items() if hashlib.sha256((dest/n).read_bytes()).hexdigest()!=h]
        save(LOCAL/'download_verification.json',dict(status='PASS' if not bad else 'FAIL',files=len(manifest),mismatch=bad))
        if bad:raise ValueError('download mismatch')
    finally:
        if s:s.close()
        c.close()
        save(LOCAL/'recovery_costs.json',dict(start_utc=started,finish_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            seconds=time.perf_counter()-begin,includes='archive, source/output identity, transfer, extraction and download verification'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('inventory','package','deploy','regress','start','status','wait','detail','pull'))
    globals()[p.parse_args().command]()
