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
LOCAL=PRIOR.parent/'attempt02';REMOTE=OLD_REMOTE.rsplit('/',1)[0]+'/attempt02'
SESSION='economic_swap_star_20261028_attempt02';PY=previous.PY
WORKER='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_swap_star_resume.py'
START='2026-10-28T01:26:39+00:00'
read=previous.read;save=previous.save;transport=previous.transport
for module in (previous,transport,transport.study,transport.study.shared):module.LOCAL=LOCAL;module.REMOTE=REMOTE
previous.SESSION=SESSION;transport.SESSION=SESSION;transport.study.shared.transport.LOCAL=LOCAL


def prepare():
    import csv
    LOCAL.mkdir(exist_ok=False)
    old=read(PRIOR/'execution.json');historic=read(PRIOR/'delivery_accounting.json')
    start=dt.datetime.fromisoformat(START)
    plan=dict(old,authorization='AUTHORIZED_FIVE_FINAL_SLOTS_ONCE_20261028',budget_start_utc=START,
        deadline_utc=(start+dt.timedelta(hours=1)).isoformat(),worker_deadline_utc=(start+dt.timedelta(minutes=50)).isoformat(),
        workspace=REMOTE+'/workspace',prior_attempt='attempt01',historical_e2e_s=12166.240791,
        historical_GPU_s=10652.226930,historical_phase_costs=historic,
        remaining_time=dict(implementation_s=7200-historic['implementation_integration_upper_s'],
            load_s=1800-14.005241462029517,wait_s=1800-.09916784917004406,
            post_s=5400-historic['post_recovery_report_upper_s'],GPU_s=18000-10652.226930),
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
    save(LOCAL/'authorization.json',dict(authority='direct user message 2026-10-28 in current chat',
        start_utc=START,approved_retry='V1_final_rc201_4802_G',ordered_arms=['G','D','Q','ALNS','B'],
        new_starts_max=5,cumulative_starts_max=181,forwards_cumulative=320000,historical_forwards=300000,
        historical_request_pools=historic['request_pools'],history_unchanged=True,
        additional_retries=0,engineering_repairs=0,monitor='PAUSED',commit=False,push=False))
    save(LOCAL/'campaign_state.json',dict(status='PREPARING_RESUME',start_utc=START,old_attempt='NOT_COMPLETE',
        inherited_valid=175,selected='V1',pair_limit=8,new_starts=0,monitor='PAUSED'))
    note=ROOT/'research/paper_preparation_20261023/bottleneck_plan/economic_swap_star_campaign_20261027/限定续接执行登记_20261028.md'
    note.write_text('# 经济SWAP*限定续接\n\n用户于2026-10-28在当前聊天明确批准attempt02。仅补原最终rc201/4802的G、D、Q、ALNS、B五项，G为一次明确重试，均从原初始化开始60秒。继承175个有效单元、原V1/K8锁定及两版开发审计；旧attempt01仍为NOT_COMPLETE。\n\n累计前向320000、其余池800000000/4000000/4000000/808000000不变；历史消耗全部扣除，逻辑G历史1111837次不退回。新增搜索最多5次、累计181次；续接端到端60分钟，历史12166.240791秒计入原8小时，原阶段及GPU累计保护保持。再次失败立即停止，无再次重试或工程修复。\n\n恢复接口及原件见独立输出attempt02。训练、拟合、新监督、validation、真实B重建及旧测试重跑均为0；正式测试、outer-test、CPU资格、108项关闭，监控PAUSED，无提交推送。\n',encoding='utf-8')
    print(json.dumps(dict(status='REGISTERED',inherited=175,start=START)))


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
    job=(PRIOR/'job.sh').read_text().replace(OLD_REMOTE,REMOTE).replace('economic_swap_star_worker.py','economic_swap_star_resume.py')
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
    assert read(LOCAL/'resume_regression.json')['status']=='PASS_RESUME_INTERFACE'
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
