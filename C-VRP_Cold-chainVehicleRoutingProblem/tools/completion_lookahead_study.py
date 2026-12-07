"""Independent bounded transport and frozen registration for completion lookahead."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import sys
import zipfile
import contextual_removal_transport as shared

ROOT=shared.ROOT;E=shared.E
LOCAL=E/'results/static_delivery/completion_lookahead_campaign_20261027'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt01'
PY=shared.PY
shared.LOCAL=LOCAL;shared.REMOTE=REMOTE;shared.transport.LOCAL=LOCAL
read=shared.read;save=shared.save

def prepare():
    LOCAL.mkdir(parents=True,exist_ok=False)
    start=dt.datetime.now(dt.timezone.utc)
    old=E/'results/static_delivery/contextual_removal_campaign_20261027'
    source=read(old/'execution.json')
    groups=read(old/'archive_groups.json');contexts=[]
    for case in ('r101','r201','rc101','rc201'):
        g=next(g for g in groups if g['case']==case)
        contexts.append(dict(case=case,group=g['id'],routes=g['routes'],removed=g['candidates'][0]['removed'],
            source_reference=g['source_reference']))
    spec=dict(campaign='completion_lookahead_20261027',authorization='AUTHORIZED_132_TRAIN_ONLY_ONCE',
        budget_start_utc='2026-10-27T02:47:00+00:00',deadline_utc='2026-10-27T10:47:00+00:00',
        implementation_deadline_utc='2026-10-27T04:47:00+00:00',checkpoint_reference=source['checkpoint_reference'],
        runtime=None,workspace=REMOTE+'/workspace',integration_contexts=contexts,
        limits=dict(end_to_end_s=28800,implementation_s=7200,GPU_allocated_s=14400,resource_wait_s=1800,
            integration_rebuilds=8,search_cells=132,cell_core_s=60,cell_outer_s=75,load_s=1800,post_s=3600,
            training=0,fits=0,new_labels=0,forwards=200000,cell_requests=8000000,core_strict=400000000,
            post_strict=4000000,independent=4000000,total_requests=408000000,memory_gib=4,output_gib=10),
        rules=dict(versions=['R1','R2'],development_search_seeds=[4300,4301,4302],final_seeds=[4400,4401,4402],
            development_arms=['B','Q','R','ALNS'],final_arms=['B','R','ALNS'],
            R1_step='minimum regret gap of first and second customers; exact tie earliest step',
            R2_step='minimum immediate gain gap of first and second distinct insertion options of selected customer; pending>=2; exact tie earliest',
            ordering='original priority,-customer_id; insertion -delta,rid,pos',
            selection='full U improvement>1e-7; exact budget/audit completion; tie priority base,customer,position',
            Q_streams=['search_seed+10000 customer','search_seed+20000 position'],
            removed='original default_rng(search_seed), uniform10, independent of branch RNG',
            select_version='four-case mean R-B; R2 only if larger by>1e-7; elseR1',
            final_gates=dict(mean_R_B_ge=25,positive_cases_ge=3,worst_case_ge=-25),
            continue_final='both full development matrices and audits/semantics pass, irrespective of sign'),
        baseline_budget=[16,5,4,4],validation_added=0,monitor='PAUSED')
    save(LOCAL/'execution_before_resources.json',spec)
    scope=read(old/'scope.json');scope['scope_id']='completion-lookahead-campaign-20261027';scope['operations']=['initialize','infer','warmup','search'];save(LOCAL/'scope.json',scope)
    save(LOCAL/'campaign_state.json',dict(status='IMPLEMENTING',start_utc=spec['budget_start_utc'],engineering_repairs_used=0,attempts=[],training=0,fits=0,new_labels=0,
        search_complete=0,base_budget=[16,5,4,4],monitor='PAUSED'))
    (LOCAL/'README.md').write_text('# 完成收益前瞻修复\n\n用户授权的R1→R2→唯一最终比较连续研发。训练、拟合及监督采集0；基础16/5/4/4及旧STOP保持。\n',encoding='utf-8')

def inventory():shared.inventory()

def package():
    inventory=read(LOCAL/'remote_inventory.json');plan=read(LOCAL/'execution_before_resources.json')
    cpu=min(inventory['allowed_cpus'],key=lambda i:(inventory['cpu_percent'][i],i))
    gpu=max([row.split(',') for row in inventory['gpus'].splitlines() if '5090' in row],key=lambda row:float(row[3]))
    plan['runtime']=dict(cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[1].strip(),threads=1,shared=True)
    sys.path.insert(0,str(E/'scripts/static_profit'));from completion_lookahead_worker import matrix
    plan['locked_matrices']=dict(R1=matrix('R1'),R2=matrix('R2'),final_R1=matrix('R1',True),final_R2=matrix('R2',True))
    save(LOCAL/'execution.json',plan)
    old=read(E/'results/static_delivery/contextual_removal_campaign_20261027/payload_manifest.json')
    names=[n for n in old if n.startswith('C-VRP_') or n.startswith('MASKCO_code/')]
    names=[n for n in names if not n.endswith('test_contextual_removal_campaign.py')]
    names+=['C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_repair.py',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_worker.py',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_completion_lookahead.py']
    manifest={}
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in sorted(set(names)):
            raw=(ROOT/n).read_bytes();manifest[n]=hashlib.sha256(raw).hexdigest();z.writestr(n,raw)
        for n in ('execution.json','scope.json'):
            raw=(LOCAL/n).read_bytes();manifest[n]=hashlib.sha256(raw).hexdigest();z.writestr(n,raw)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={plan["runtime"]["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt',
        f'timeout --kill-after=5s 28800s taskset -c {cpu} {PY} -B {REMOTE}/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_worker.py --plan {REMOTE}/workspace/execution.json --out {REMOTE}/outputs > {REMOTE}/run.log 2>&1',
        'rc=$?',f'echo "$rc" > {REMOTE}/run.exit',f'date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt','exit "$rc"','']
    (LOCAL/'job.sh').write_bytes('\n'.join(lines).encode())
    save(LOCAL/'locked_commands.json',dict(files=sorted(manifest),upload=['payload.zip','job.sh'],remote=REMOTE,
        start=f'tmux new-session -d -s completion_lookahead_20261027 "bash {REMOTE}/job.sh"',
        worker=REMOTE+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_worker.py'))
    print(json.dumps(dict(files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,runtime=plan['runtime'])))

def deploy():
    c=shared.connect();s=None
    try:
        s=shared.transport.open_sftp(c)
        from static_rrp_remote import parents
        try:s.stat(REMOTE)
        except FileNotFoundError:parents(s,REMOTE+'/workspace')
        else:raise FileExistsError(REMOTE)
        for n in ('payload.zip','job.sh'):s.put(str(LOCAL/n),REMOTE+'/'+n)
        with s.open(REMOTE+'/job.sh','rb') as f:raw=f.read()
        if raw!=(LOCAL/'job.sh').read_bytes() or b'\r' in raw or raw.startswith(b'\xef\xbb\xbf') or not raw.endswith(b'\n'):raise ValueError('job bytes/encoding')
        shared.transport.remote_exec(c,'bash -n '+shlex.quote(REMOTE+'/job.sh'))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        code="from pathlib import Path;import zipfile,json,hashlib,sys,os; r=Path("+repr(REMOTE)+");w=r/'workspace';zipfile.ZipFile(r/'payload.zip').extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items());sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'));import completion_lookahead_worker as worker;from project_paths import validate_layout;from experiment_scope import Scope;scope=Scope.from_dict(json.loads((w/'scope.json').read_text()));assert scope.allowed==frozenset((0,'train',c) for c in worker.CASES);import profit_core,profit_search,timed_search,profit_neural;sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'));import alns;from alns.accept import SimulatedAnnealing;from alns.select import RouletteWheel;plan=json.loads((w/'execution.json').read_text());assert plan['locked_matrices']['R1']==worker.matrix('R1') and plan['locked_matrices']['R2']==worker.matrix('R2');cp=Path(plan['checkpoint_reference']['remote_directory'])/'checkpoint.json';assert hashlib.sha256(cp.read_bytes()).hexdigest()==plan['checkpoint_reference']['metadata_sha256'];v=dict(status='PASS_REAL_PAYLOAD_PREFLIGHT',files=len(m),layout=validate_layout(),worker=worker.__file__,alns=alns.__file__,cpu_affinity=sorted(os.sched_getaffinity(0)),weights_read=0,forwards=0,instance_reads=0,route_evaluations=0,searches=0);(r/'preflight.json').write_text(json.dumps(v));print(json.dumps(v))"
        command=f'taskset -c {cpu} env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '+PY+' -B -c '+shlex.quote(code)
        value=shared.transport.remote_exec(c,command);save(LOCAL/'preflight.json',json.loads(value));print(value)
    finally:
        if s:s.close()
        c.close()

def start():
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('already attempted')
    if dt.datetime.now(dt.timezone.utc)>dt.datetime.fromisoformat(read(LOCAL/'execution.json')['implementation_deadline_utc']):raise TimeoutError('implementation2h cap')
    save(LOCAL/'start_attempt.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),retry=False));c=shared.connect()
    try:
        shared.transport.remote_exec(c,'tmux new-session -d -s completion_lookahead_20261027 '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session='completion_lookahead_20261027',started_once=True))
    finally:c.close()

def status():shared.status()
def pull():shared.pull()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('prepare','inventory','package','deploy','start','status','pull'));a=p.parse_args();globals()[a.command]()
