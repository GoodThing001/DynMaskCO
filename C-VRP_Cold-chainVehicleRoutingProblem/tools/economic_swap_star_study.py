"""Registration and existing transport bindings for the economic SWAP* study."""
import argparse
import contextlib
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import shlex
import sys
import zipfile
import completion_lookahead_amended_run as transport

ROOT=transport.study.ROOT;E=transport.study.E
PRIOR=E/'results/static_delivery/completion_lookahead_campaign_20261027/attempt03'
LOCAL=E/'results/static_delivery/economic_swap_star_campaign_20261027/attempt01'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_swap_star_campaign_20261027/attempt01'
SESSION='economic_swap_star_20261027_attempt01';PY=transport.PY
WORKER='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_swap_star_worker.py'
START='2026-10-27T10:20:09+00:00'
for module in (transport,transport.study,transport.study.shared):module.LOCAL=LOCAL;module.REMOTE=REMOTE
transport.SESSION=SESSION;transport.WORKER=WORKER;transport.study.shared.transport.LOCAL=LOCAL
read=transport.read;save=transport.save


def prepare():
    LOCAL.parent.mkdir(exist_ok=True);LOCAL.mkdir(exist_ok=False)
    start=dt.datetime.fromisoformat(START);prior=read(PRIOR/'execution.json')
    plan=dict(campaign='economic_swap_star_20261027',authorization='AUTHORIZED_180_TRAIN_ONLY_ONCE_NO_NUMERIC_RETRY',
        budget_start_utc=START,deadline_utc=(start+dt.timedelta(hours=8)).isoformat(),
        worker_deadline_utc=(start+dt.timedelta(hours=8,minutes=-10)).isoformat(),
        implementation_deadline_utc=(start+dt.timedelta(hours=2)).isoformat(),
        checkpoint_reference=prior['checkpoint_reference'],integration_contexts=prior['integration_contexts'],
        workspace=REMOTE+'/workspace',runtime=None,
        limits=dict(end_to_end_s=28800,implementation_s=7200,load_s=1800,resource_wait_s=1800,
            post_s=5400,GPU_allocated_s=18000,online_s=10800,search_cells=180,cell_core_s=60,cell_outer_s=75,
            integration_rebuilds=8,forwards=300000,core_strict=800000000,post_closing_strict=4000000,
            independent=4000000,total=808000000,cell_core_strict=30000000,memory_gib=4,output_gib=10),
        rules=dict(trigger_unaccepted_B=32,versions=dict(V1=8,V2=24),
            arms=['B','G','D','Q','ALNS'],development_seeds=[4700,4701,4702],final_seeds=[4800,4801,4802],
            selection='case mean of three repeats then equal four-case G-B; within1e-7 chooseV1',
            continue_final='both complete audited developments, irrespective of sign',
            support='different routes; u<v; necessary original-demand capacity only',
            reinsertion='all positions after removal, strict feasible maximum U, exact ties earliest position',
            queue='persist cursor while exact source tuple unchanged; no cycling; G uses first-trigger existing B heatmap',
            Q_seed_offset=10000,heatmap_forwards_per_B=1,main_gates=dict(mean_G_B=25,positive_cases=3,positive_EPS=1e-7,worst=-25),
            guidance_gates=dict(mean_G_D=5,mean_G_Q=5)),
        base_budget=[16,5,4,4],new_train_search_configurations=6,training=0,fits=0,new_labels=0,validation_added=0,monitor='PAUSED')
    save(LOCAL/'execution_before_resources.json',plan)
    save(LOCAL/'authorization.json',dict(status='AUTHORIZED_NEW_TRAIN_ONLY_CAMPAIGN',start_utc=START,
        authority='direct user attachment in current chat',prior_costs_not_refunded_or_reset=True,
        numerical_retries=0,extra_engineering_repairs=0,new_search_cells=180,
        source_request='request.txt',base_budget=[16,5,4,4],monitor='PAUSED',commit=False,push=False))
    request=Path('C:/Users/mmc/.codex/attachments/2743157a-f086-413c-9039-1de830d80710/已粘贴的文本.txt')
    (LOCAL/'request.txt').write_bytes(request.read_bytes())
    scope=read(PRIOR/'scope.json');scope['scope_id']='economic-swap-star-20261027';save(LOCAL/'scope.json',scope)
    configs=[dict(id=f'{arm}{k}',version=v,pair_limit=k,arm=arm,
        parent_method='MASKCO_STATIC_COLDCHAIN_FIXED_ADAPT_HANDOFF_V1',parent_checkpoint='f0_r0/seed2000/final1440',
        parent_search='uniform remove10/single heatmap/top8/exact regret2/singleton/no fallback',
        authorization='APPEND_TRAIN_ONLY_SEARCH_CONFIGURATION',training=0,validation=0)
        for v,k in (('V1',8),('V2',24)) for arm in ('G','D','Q')]
    save(LOCAL/'configuration_registry.json',dict(additional_authorized_search_configurations=configs,
        count=6,prior_budget=[16,5,4,4],prior_history_unchanged=True,new_neural_training=0,new_fits=0,new_labels=0,new_validation=0))
    save(LOCAL/'campaign_state.json',dict(status='IMPLEMENTING',start_utc=START,numeric_start_attempts=0,
        search_complete=0,numerical_retries=0,extra_engineering_repairs=0,monitor='PAUSED'))
    print(json.dumps(dict(status='REGISTERED',attempt=str(LOCAL),start=START,limits=plan['limits'])))


def inventory():transport.study.shared.inventory()


def package():
    plan=read(LOCAL/'execution_before_resources.json');resources=read(LOCAL/'remote_inventory.json')
    cpu=min(resources['allowed_cpus'],key=lambda i:(resources['cpu_percent'][i],i))
    gpu=max([r.split(',') for r in resources['gpus'].splitlines() if '5090' in r],key=lambda r:float(r[3]))
    plan['runtime']=dict(cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[1].strip(),threads=1,shared=True)
    sys.path.insert(0,str(E/'scripts/static_profit'));from economic_swap_star_worker import matrix
    plan['locked_matrices']=dict(V1=matrix('V1'),V2=matrix('V2'),final_V1=matrix('V1',True),final_V2=matrix('V2',True))
    plan['actual_target_cells']=180;save(LOCAL/'execution.json',plan)
    names=[n for n in read(PRIOR/'payload_manifest.json') if n.startswith(('C-VRP_','MASKCO_code/'))]
    names += [WORKER,'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_swap_star.py',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_economic_swap_star.py']
    manifest={}
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in sorted(set(names)):
            raw=(ROOT/name).read_bytes();manifest[name]=hashlib.sha256(raw).hexdigest();z.writestr(name,raw)
        for name in ('execution.json','scope.json'):
            raw=(LOCAL/name).read_bytes();manifest[name]=hashlib.sha256(raw).hexdigest();z.writestr(name,raw)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    job=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={plan["runtime"]["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=4s 28200s taskset -c {cpu} {PY} -B {REMOTE}/workspace/{WORKER} --plan {REMOTE}/workspace/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"','']
    (LOCAL/'job.sh').write_bytes('\n'.join(job).encode())
    save(LOCAL/'locked_commands.json',dict(worker=WORKER,session=SESSION,remote=REMOTE,runtime=plan['runtime'],actual_cells=180,
        alternative_final_matrices='only one60-cell final selected; alternatives are not additional slots'))
    print(json.dumps(dict(files=len(manifest),runtime=plan['runtime'],payload_bytes=(LOCAL/'payload.zip').stat().st_size)))


def deploy():
    transport.study.shared.deploy()
    c=transport.study.shared.connect()
    try:
        code="""from pathlib import Path
import sys,ast,json
w=Path(WORKSPACE);sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import economic_swap_star_worker as s
import completion_lookahead_accounting as a
p=json.loads((w/'execution.json').read_text())
assert s.SHARED_CLASSICAL is a.solve_classical and s.Quota.__mro__[1] is a.Quota
assert all(p['locked_matrices'][v]==s.matrix(v) for v in ('V1','V2'))
for n in ('economic_swap_star.py','economic_swap_star_worker.py'):
 raw=(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'/n).read_bytes();assert b'\\r' not in raw and raw.endswith(b'\\n') and not raw.startswith(b'\\xef\\xbb\\xbf');ast.parse(raw)
print(json.dumps(dict(status='PASS_ACTUAL_SWAP_ENTRY_BINDINGS',worker=s.__file__,scope_transport='inherited',real_instances=0,forwards=0,route_requests=0,searches=0)))
""".replace('WORKSPACE',repr(REMOTE+'/workspace'))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        value=transport.study.shared.transport.remote_exec(c,f'taskset -c {cpu} env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+PY+' -B -c '+shlex.quote(code))
        save(LOCAL/'actual_entry_binding.json',json.loads(value));print(value)
    finally:c.close()


def start():
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('single start already attempted')
    assert read(LOCAL/'tests.json')['status']=='PASS'
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    assert read(LOCAL/'actual_entry_binding.json')['status']=='PASS_ACTUAL_SWAP_ENTRY_BINDINGS'
    now=dt.datetime.now(dt.timezone.utc)
    if now>dt.datetime.fromisoformat(read(LOCAL/'execution.json')['implementation_deadline_utc']):raise TimeoutError('implementation2h limit')
    save(LOCAL/'start_attempt.json',dict(utc=now.isoformat(),once=True,numerical_retries=0,extra_repairs=0));c=transport.study.shared.connect()
    try:
        transport.study.shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(session=SESSION,remote=REMOTE,once=True))
    finally:c.close()


def status():
    with contextlib.redirect_stdout(io.StringIO()):transport.study.shared.status()
    raw=read(LOCAL/'last_status.json');last=raw['last'][-1] if raw['last'] else {};completion=raw['completion']
    value=dict(exit=raw['exit'],phase=last.get('phase'),id=last.get('id'),elapsed_s=last.get('elapsed_s'),
        valid=last.get('ledger',{}).get('search_units_complete'),started=last.get('ledger',{}).get('search_units_started'),
        completion_status=completion.get('status') if completion else None,
        decision=completion.get('decision') if completion else None,error=completion.get('error') if completion else None)
    with (LOCAL/'observations.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),**value))+'\n')
    print(json.dumps(value),flush=True);return value


transport.status=status
def wait():transport.wait()
def pull():transport.pull()


def session():
    c=transport.study.shared.connect()
    try:
        code="""from pathlib import Path
import json,subprocess
r=Path(REMOTE)
tmux=subprocess.run(['tmux','has-session','-t',SESSION],capture_output=True)
print(json.dumps(dict(tmux_present=tmux.returncode==0,session=SESSION,
    run_exit=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,
    finished_utc=(r/'finished_utc.txt').read_text().strip() if (r/'finished_utc.txt').exists() else None)))
""".replace('REMOTE',repr(REMOTE)).replace('SESSION',repr(SESSION))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        value=json.loads(transport.study.shared.transport.remote_exec(c,f'taskset -c {cpu} '+PY+' -B -c '+shlex.quote(code)))
        save(LOCAL/'final_session.json',value);print(json.dumps(value))
    finally:c.close()


def detail():
    c=transport.study.shared.connect()
    try:
        code="from pathlib import Path;import json;r=Path("+repr(REMOTE)+")/'outputs';print(json.dumps({p.parent.name:json.loads(p.read_text()) for p in r.glob('*/summary.json')}))"
        value=json.loads(transport.study.shared.execute(c,code));save(LOCAL/'stage_details.json',value)
        print(json.dumps({k:dict(means=v['means'],differences=v['differences'],audit=v['audit'],counts=v['counts'],phase_seconds=v['phase_seconds']) for k,v in value.items()}))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('prepare','inventory','package','deploy','start','status','wait','detail','pull','session'))
    globals()[p.parse_args().command]()
