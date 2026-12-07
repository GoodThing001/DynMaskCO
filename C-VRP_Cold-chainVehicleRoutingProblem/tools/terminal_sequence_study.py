"""Registration and inherited transport for the terminal sequence policy study."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import zipfile
import economic_swap_star_study as previous

ROOT=previous.ROOT;E=previous.E;PRIOR=previous.LOCAL;OLD_REMOTE=previous.REMOTE
LOCAL=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt01'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt01'
SESSION='terminal_sequence_policy_20261028_attempt01';WORKER='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_worker.py'
START='2026-10-28T03:33:02+00:00';PY=previous.PY;transport=previous.transport;read=previous.read;save=previous.save
for module in (previous,transport,transport.study,transport.study.shared):module.LOCAL=LOCAL;module.REMOTE=REMOTE
previous.SESSION=SESSION;transport.SESSION=SESSION;transport.study.shared.transport.LOCAL=LOCAL


def prepare():
    import numpy as np
    LOCAL.parent.mkdir(exist_ok=True);LOCAL.mkdir(exist_ok=False)
    old=read(PRIOR/'execution.json');start=dt.datetime.fromisoformat(START)
    source_manifest=read(PRIOR/'remote/output_manifest.json');sources={};source_files=[];environments=[];draw_states={};counts={}
    for case_index,case in enumerate(('r101','r201','rc101','rc201')):
        unique=[];seen=set()
        for seed in (4700,4701,4702):
            name=f'V1_dev_{case}_{seed}_B';key='outputs/V1_development/cells/'+name+'.json';path=PRIOR/'remote'/key
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=source_manifest[key]:raise ValueError('source identity differs')
            record=json.loads(raw)
            assert record['arm']=='B' and record['case']==case and record['seed']==seed and not record['failure'] and record['selected_incumbent_in_budget']
            assert record['task']['fold']==0 and record['task']['role']=='train' and record['timing']['budget_s']==60
            source_files.append(dict(id=name,remote_path=OLD_REMOTE+'/'+key,sha256=source_manifest[key]))
            for t in (1,10,30,60):
                eligible=[r for r in record['history'] if r['elapsed_s']<=t and r['score']['independently_audited']]
                if not eligible:raise ValueError('audited source missing before cutoff')
                row=eligible[-1];routes=tuple(tuple(r) for r in row['routes'])
                if routes in seen:continue
                seen.add(routes);sid=f'{case}_{seed}_{t}';unique.append(sid)
                sources[sid]=dict(case=case,seed=seed,cutoff_s=t,elapsed_s=row['elapsed_s'],routes=routes,
                    score=row['score'],task=record['task'],source_record=name)
        if not unique:raise ValueError('empty source pool')
        counts[case]=len(unique);rng=np.random.default_rng(9300+case_index);used=set();redraws=0
        for k in range(256):
            sid=unique[k%len(unique)]
            while True:
                removed=tuple(int(i) for i in rng.choice(np.arange(1,101),10,replace=False));pair=(sid,tuple(sorted(removed)))
                if pair not in used:used.add(pair);break
                redraws+=1
            environments.append(dict(id=len(environments),case=case,local_index=k,source_id=sid,removed=removed))
        draw_states[case]=dict(seed=9300+case_index,state=rng.bit_generator.state,duplicate_redraws=redraws)
    save(LOCAL/'sources.json',sources);save(LOCAL/'environment_plan.json',environments);save(LOCAL/'mask_rng_states.json',draw_states)
    scope=read(PRIOR/'scope.json');scope['scope_id']='terminal-sequence-policy-20261028'
    scope['operations']=['initialize','infer','warmup','search','train'];save(LOCAL/'scope.json',scope)
    plan=dict(campaign='terminal_sequence_policy_20261028',authorization='AUTHORIZED_FOUR_RUNS_CONTINUOUS_ONCE',
        budget_start_utc=START,deadline_utc=(start+dt.timedelta(hours=12)).isoformat(),
        worker_deadline_utc=(start+dt.timedelta(hours=12,minutes=-10)).isoformat(),
        implementation_deadline_utc=(start+dt.timedelta(hours=3)).isoformat(),workspace=REMOTE+'/workspace',
        checkpoint_reference=old['checkpoint_reference'],frozen_digest=read(PRIOR.parent/'attempt03/remote/outputs/completion.json')['frozen_digest_before'],
        integration_contexts=old['integration_contexts'],source_files=source_files,source_counts=counts,
        limits=dict(prep_strict=200000000,core_strict=600000000,post_closing_strict=8000000,independent=8000000,
            total=816000000,cell_core_strict=30000000,rebuild_strict=50000,forwards=450000,
            training_runs=4,parameter_updates=4096,training_sequences=32768,training_actions=327680,
            offline_rebuilds=33800,environment_baselines=1024,integration_rebuilds=8,online_cells=144,
            end_to_end_s=43200,implementation_s=10800,load_s=1800,wait_s=1800,environment_s=3600,training_s=10800,
            online_s=8640,post_s=5400,GPU_s=28800,RSS_gib=4,output_gib=10),
        architecture=dict(features=24,hidden=32,hidden_activation='tanh',residual='8*tanh',baseline_bias=4,dtype='float64'),
        training=dict(heads=['F9100','F9101','S9100','S9101'],initialization='same-seed F/S; Xavier hidden, zero output',
            updates_per_head=1024,development_step=512,unique_endpoint=1024,batch=8,per_case=2,
            environment_rng_offset=10000,action_rng_offset=30000,advantage='(complete audited U-U_B)/100',
            S='swap own on-policy advantages within each same-case pair',optimizer=dict(lr=.001,betas=[.9,.999],epsilon=1e-8,gradient_clip=1)),
        gates=dict(mean_F_B=25,positive_cases=3,worst=-25,both_F_means_positive=True,mean_F_S=5),
        base_budget=[16,5,4,4],additional_small_policy_training_runs=4,additional_validation=0,monitor='PAUSED')
    save(LOCAL/'execution_before_resources.json',plan)
    save(LOCAL/'authorization.json',dict(authority='direct user instruction in current chat',start_utc=START,
        study='terminal net-benefit state-conditioned sequential repair',additional_small_policy_runs=4,
        terminal_reward_sequences=32768,environment_baselines=1024,base_budget=[16,5,4,4],
        old_STOP_unchanged=True,numerical_retries=0,post_start_engineering_repairs=0,monitor='PAUSED',commit=False,push=False))
    save(LOCAL/'campaign_state.json',dict(status='IMPLEMENTING',start_utc=START,numerical_starts=0,
        training_runs=0,trained_updates=0,searches=0,monitor='PAUSED'))
    notes=ROOT/'research/paper_preparation_20261023/bottleneck_plan/terminal_sequence_policy_campaign_20261028/授权执行登记_20261028.md'
    notes.write_text('# 终端净效益序列修复执行登记\n\n用户于2026-10-28在当前聊天明确授权独立train-only连续专项。UTC03:33:02开始12小时总保护；4个新小策略训练运行、4096次更新、32768条终端回报策略序列、1024个基线环境、最多8条接入重建及144项60秒搜索，分别登记，不退款或重置旧账。512为中间点，1024为唯一终点，F9100预指定交接单头。\n\n原DRAFT方案和历史结果保持。训练回报记录不是零新增标签，重复环境不是新独立样本。原骨干、业务协议及旧STOP保持；正式测试、outer-test、CPU资格、108项比较关闭，监控PAUSED，无提交推送。任一启动后失败或触限即NOT_COMPLETE、停止后续启动，零重试、零预授工程修复。\n\n已核对NLNS正式全文§3.2：按动态不完整状态选择动作，以整段修复终端成本训练策略；§4以学习修复与手工修复作对照。这里只采用训练机制，未采用其critic、距离目标、批并行或SA。来源：https://ecai2020.eu/papers/786_paper.pdf 。本专项的24维特征、MLP与终端U回报按当前合同固定。\n',encoding='utf-8')
    print(json.dumps(dict(status='REGISTERED',source_counts=counts,environments=len(environments),start=START)))


def regress_local():
    import os
    existing=list((LOCAL/'regression').glob('r*')) if (LOCAL/'regression').exists() else []
    target=LOCAL/'regression'/f'r{len(existing)+1:02d}';target.mkdir(parents=True)
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',TERMINAL_SEQUENCE_TEST_OUT=str(target))
    env.pop('STATIC_PROFIT_SCOPE_FILE',None)
    test=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_terminal_sequence_policy.py'
    code='import psutil,runpy,sys; p=psutil.Process(); p.cpu_affinity([min(p.cpu_affinity())]);sys.argv=['+repr(str(test))+'];runpy.run_path('+repr(str(test))+',run_name="__main__")'
    started=dt.datetime.now(dt.timezone.utc)
    result=subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True)
    (target/'test.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    value=dict(status='PASS' if result.returncode==0 else 'FAIL',exit=result.returncode,run=str(target),
        started_utc=started.isoformat(),finished_utc=dt.datetime.now(dt.timezone.utc).isoformat(),real_instances=0,real_backbone_forwards=0,real_searches=0)
    save(LOCAL/'tests.json',value);print(result.stdout+result.stderr);print(json.dumps(value))
    if result.returncode:raise RuntimeError('affected data-free tests failed')


def inventory():transport.study.shared.inventory()


def package():
    plan=read(LOCAL/'execution_before_resources.json');resource=read(LOCAL/'remote_inventory.json')
    cpu=min(resource['allowed_cpus'],key=lambda i:(resource['cpu_percent'][i],i))
    gpu=max([r.split(',') for r in resource['gpus'].splitlines() if '5090' in r],key=lambda r:float(r[3]))
    plan['runtime']=dict(cpu=cpu,gpu_index=int(gpu[0]),gpu_uuid=gpu[1].strip(),threads=1,shared=True)
    sys.path.insert(0,str(E/'scripts/static_profit'));from terminal_sequence_worker import matrix
    plan['locked_matrices']=dict(development512=matrix(512),final1024=matrix(1024));save(LOCAL/'execution.json',plan)
    manifest={}
    additions=[WORKER,'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_policy.py',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_accounting.py',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_terminal_sequence_policy.py']
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z,zipfile.ZipFile(PRIOR/'payload.zip') as old:
        for name,value in read(PRIOR/'payload_manifest.json').items():
            if not name.startswith(('C-VRP_','MASKCO_code/')):continue
            raw=old.read(name);assert hashlib.sha256(raw).hexdigest()==value;z.writestr(name,raw);manifest[name]=value
        for name in additions:
            raw=(ROOT/name).read_bytes();z.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
        for name in ('execution.json','scope.json','sources.json','environment_plan.json'):
            raw=(LOCAL/name).read_bytes();z.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
        z.writestr('payload_manifest.json',json.dumps(manifest))
    save(LOCAL/'payload_manifest.json',manifest)
    job=(PRIOR/'job.sh').read_text().replace(OLD_REMOTE,REMOTE).replace('economic_swap_star_worker.py','terminal_sequence_worker.py')
    remaining=int((dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds())
    job=job.replace('28200s',str(remaining)+'s').replace('taskset -c 0 ',f'taskset -c {cpu} ')
    job=job.replace('CUDA_VISIBLE_DEVICES=1 ',f'CUDA_VISIBLE_DEVICES={plan["runtime"]["gpu_index"]} ')
    (LOCAL/'job.sh').write_bytes(job.encode());print(json.dumps(dict(files=len(manifest),runtime=plan['runtime'])))


def deploy():
    transport.study.shared.deploy();c=transport.study.shared.connect()
    try:
        code="""from pathlib import Path
import sys,ast,json
w=Path(WORKSPACE);sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import terminal_sequence_worker as worker
p=json.loads((w/'execution.json').read_text())
assert p['locked_matrices']['development512']==worker.matrix(512) and p['locked_matrices']['final1024']==worker.matrix(1024)
assert worker.Quota({}).limits['prep_strict']==200000000
for name in ('terminal_sequence_worker.py','terminal_sequence_policy.py','terminal_sequence_accounting.py'):
 raw=(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'/name).read_bytes()
 assert b'\\r' not in raw and raw.endswith(b'\\n');ast.parse(raw)
print(json.dumps(dict(status='PASS_ACTUAL_TERMINAL_ENTRY',real_instances=0,forwards=0,route_evaluations=0,searches=0)))
""".replace('WORKSPACE',repr(REMOTE+'/workspace'))
        cpu=read(LOCAL/'execution.json')['runtime']['cpu']
        value=json.loads(transport.study.shared.transport.remote_exec(c,f'taskset -c {cpu} env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '+PY+' -B -c '+shlex.quote(code)))
        save(LOCAL/'actual_entry_binding.json',value);print(json.dumps(value))
    finally:c.close()


def start():
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('single numerical start already attempted')
    assert read(LOCAL/'tests.json')['status']=='PASS' and read(LOCAL/'actual_entry_binding.json')['status']=='PASS_ACTUAL_TERMINAL_ENTRY'
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    now=dt.datetime.now(dt.timezone.utc)
    if now>=dt.datetime.fromisoformat(read(LOCAL/'execution.json')['implementation_deadline_utc']):raise TimeoutError('implementation 3h')
    save(LOCAL/'start_attempt.json',dict(utc=now.isoformat(),once=True,numerical_retries=0,post_start_repairs=0))
    c=transport.study.shared.connect()
    try:transport.study.shared.transport.remote_exec(c,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+REMOTE+'/job.sh'))
    finally:c.close()
    save(LOCAL/'started.json',dict(session=SESSION,remote=REMOTE,once=True))


def status():return previous.status()
def wait():transport.status=status;transport.wait()
def pull():transport.pull()
def session():previous.session()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('prepare','regress_local','inventory','package','deploy','start','status','wait','pull','session'))
    globals()[p.parse_args().command]()
