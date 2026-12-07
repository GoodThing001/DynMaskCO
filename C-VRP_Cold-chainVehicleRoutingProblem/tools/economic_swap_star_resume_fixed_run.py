"""Register and transport the authorized five-slot SWAP* continuation."""
import argparse
import datetime as dt
import hashlib
import json
import shlex
import sys
import zipfile
import economic_swap_star_study as previous

ROOT=previous.ROOT;E=previous.E;PRIOR=previous.LOCAL;OLD_REMOTE=previous.REMOTE
LOCAL=PRIOR.parent/'attempt03';REMOTE=OLD_REMOTE.rsplit('/',1)[0]+'/attempt03'
SESSION='economic_swap_star_20261028_attempt03';PY=previous.PY
WORKER='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_swap_star_resume_fixed.py'
START='2026-10-28T01:51:37+00:00'
read=previous.read;save=previous.save;transport=previous.transport
for module in (previous,transport,transport.study,transport.study.shared):module.LOCAL=LOCAL;module.REMOTE=REMOTE
previous.SESSION=SESSION;transport.SESSION=SESSION;transport.study.shared.transport.LOCAL=LOCAL


def prepare():
    import csv
    LOCAL.mkdir(exist_ok=False)
    old=read(PRIOR/'execution.json');historic=read(PRIOR/'delivery_accounting.json')
    second=read(PRIOR.parent/'attempt02/delivery_accounting.json');spent=second['time_costs']
    start=dt.datetime.fromisoformat(START);remaining=3600-spent['continuation_e2e_s']
    plan=dict(old,authorization='AUTHORIZED_WARMUP_PHASE_FIX_AND_FIVE_SLOTS_20261028',budget_start_utc=START,
        deadline_utc=(start+dt.timedelta(seconds=remaining)).isoformat(),
        worker_deadline_utc=(start+dt.timedelta(seconds=remaining-600)).isoformat(),
        workspace=REMOTE+'/workspace',prior_attempts=['attempt01','attempt02'],
        historical_e2e_s=spent['cumulative_active_e2e_s'],historical_GPU_s=spent['GPU_cumulative_upper_s'],
        historical_phase_costs=historic,historical_attempt02=second,continuation_remaining_s=remaining,
        remaining_time=dict(implementation_s=7200-spent['implementation_cumulative_upper_s'],
            load_s=1800-14.005241462029517-spent['load_new_upper_s'],
            wait_s=1800-.09916784917004406-spent['resource_wait_new_s'],
            post_s=5400-spent['post_cumulative_upper_s'],GPU_s=18000-spent['GPU_cumulative_upper_s']),
        new_search_limit=5,cumulative_search_limit=181,prior_runtime=old['runtime'])
    plan['limits']=dict(old['limits'],forwards=320000,search_cells=181)
    save(LOCAL/'execution_before_resources.json',plan)
    save(LOCAL/'historical_quota.json',historic['request_pools'])
    save(LOCAL/'locked_selection.json',read(PRIOR/'remote/outputs/locked_selection.json'))
    save(LOCAL/'scope.json',read(PRIOR/'scope.json'))
    manifest=read(PRIOR/'remote/output_manifest.json');index=[]
    for row in csv.DictReader((PRIOR/'matrix_status_180.csv').open(encoding='utf-8-sig')):
        if row['status']!='VALID_60S_ONLINE_AUDIT':continue
        key='outputs/'+row['panel']+'/cells/'+row['id']+'.json'
        index.append(dict(id=row['id'],panel=row['panel'],attempt='attempt01',hardware=old['runtime'],
            remote_path=OLD_REMOTE+'/'+key,local_source=key,sha256=manifest[key]))
    assert len(index)==175
    save(LOCAL/'inherited_index.json',index)
    save(LOCAL/'authorization.json',dict(authority='direct user approval of one warmup phase fix in current chat',
        start_utc=START,approved_retry='V1_final_rc201_4802_G',ordered_arms=['G','D','Q','ALNS','B'],
        new_starts_max=5,cumulative_starts_max=181,forwards_cumulative=320000,historical_forwards=300000,
        historical_request_pools=historic['request_pools'],historical_attempt02=second,history_unchanged=True,
        approved_engineering_fix='warmup core phase transition and actual-path data-free regression',
        additional_retries=0,post_failure_repairs=0,monitor='PAUSED',commit=False,push=False))
    save(LOCAL/'campaign_state.json',dict(status='PREPARING_POINT_FIX',start_utc=START,old_attempts='NOT_COMPLETE',
        inherited_valid=175,selected='V1',pair_limit=8,new_starts=0,monitor='PAUSED'))
    note=ROOT/'research/paper_preparation_20261023/bottleneck_plan/economic_swap_star_campaign_20261027/预热定点修复执行登记_20261028.md'
    note.write_text('# 经济SWAP*预热状态定点修复及限定续接\n\n用户在当前聊天明确批准一次预热阶段切换修复与实际路径无数据回归，通过后attempt03只补G、D、Q、ALNS、B五项。原175成功、V1/K8、数值模块、检查点及全部历史成本继承，attempt01/02及失败原件保持。累计前向320000、搜索启动181次和其他额度不变，再次失败即停止。\n\n本次开始UTC 2026-10-28 01:51:37。上次续接656.715811秒从原60分钟扣除，本次剩余2943.284189秒；原批12166.240791秒与attempt02一起计入8小时总包。GPU、实施、加载、等待和收尾阶段按attempt02交付的实测或保守上界扣除，不清零。正式测试、统一比较、监控与提交推送边界保持。\n',encoding='utf-8')
    print(json.dumps(dict(status='REGISTERED',inherited=175,start=START,remaining_s=remaining)))


def inventory():transport.study.shared.inventory()


def package():
    plan=read(LOCAL/'execution_before_resources.json');resources=read(LOCAL/'remote_inventory.json')
    cpu=min(resources['allowed_cpus'],key=lambda i:(resources['cpu_percent'][i],i))
    gpu=max([r.split(',') for r in resources['gpus'].splitlines() if '5090' in r],key=lambda r:float(r[3]))
    plan['runtime']=dict(cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[1].strip(),threads=1,shared=True)
    save(LOCAL/'execution.json',plan);manifest={}
    prior_manifest=read(PRIOR/'payload_manifest.json')
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z,zipfile.ZipFile(PRIOR/'payload.zip') as old:
        for name in prior_manifest:
            if not name.startswith(('C-VRP_','MASKCO_code/')):continue
            raw=old.read(name);assert hashlib.sha256(raw).hexdigest()==prior_manifest[name]
            z.writestr(name,raw);manifest[name]=prior_manifest[name]
        raw=(ROOT/WORKER).read_bytes();z.writestr(WORKER,raw);manifest[WORKER]=hashlib.sha256(raw).hexdigest()
        for name in ('execution.json','scope.json','historical_quota.json','inherited_index.json','locked_selection.json'):
            raw=(LOCAL/name).read_bytes();z.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    remaining=int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    job=(PRIOR/'job.sh').read_text().replace(OLD_REMOTE,REMOTE).replace('economic_swap_star_worker.py','economic_swap_star_resume_fixed.py')
    job=job.replace('28200s',str(remaining)+'s').replace('taskset -c 0 ',f'taskset -c {cpu} ')
    job=job.replace('CUDA_VISIBLE_DEVICES=1 ',f'CUDA_VISIBLE_DEVICES={plan["runtime"]["gpu_index"]} ')
    (LOCAL/'job.sh').write_bytes(job.encode())
    print(json.dumps(dict(files=len(manifest),bytes=(LOCAL/'payload.zip').stat().st_size,runtime=plan['runtime'])))


def deploy():transport.study.shared.deploy()


def regress():
    c=transport.study.shared.connect()
    try:
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        command=f'taskset -c {cpu} env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+PY+' -B '+REMOTE+'/workspace/'+WORKER+' --plan '+REMOTE+'/workspace/execution.json --out '+REMOTE+'/regression --regress'
        result=transport.study.shared.transport.remote_exec(c,command)
        code='from pathlib import Path;print((Path('+repr(REMOTE)+")/'regression/regression.json').read_text())"
        value=json.loads(transport.study.shared.execute(c,code));save(LOCAL/'resume_regression.json',value);print(json.dumps(value))
    finally:c.close()


def start():
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('single continuation start already attempted')
    assert read(LOCAL/'resume_regression.json')['status']=='PASS_ACTUAL_WARMUP_PATH'
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    now=dt.datetime.now(dt.timezone.utc)
    if now>=dt.datetime.fromisoformat(read(LOCAL/'execution.json')['worker_deadline_utc']):raise TimeoutError('continuation deadline')
    save(LOCAL/'start_attempt.json',dict(utc=now.isoformat(),once=True,authorized_failed_slot_retry=1,additional_retries=0))
    c=transport.study.shared.connect()
    try:transport.study.shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
    finally:c.close()
    save(LOCAL/'started.json',dict(session=SESSION,remote=REMOTE,once=True))


def status():return previous.status()
def wait():transport.status=status;transport.wait()
def pull():transport.pull()
def session():previous.session()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('prepare','inventory','package','deploy','regress','start','status','wait','pull','session'))
    globals()[p.parse_args().command]()
