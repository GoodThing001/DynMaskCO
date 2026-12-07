"""Deliver the stopped five-slot continuation without changing its raw records."""
import csv
import datetime as dt
import json
from pathlib import Path
import shutil
from completion_lookahead_report import write_csv

ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/economic_swap_star_campaign_20261027/attempt02'
OLD=OUT.parent/'attempt01'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def main():
    raw=OUT/'remote/outputs';plan=read(OUT/'execution.json');completion=read(raw/'completion.json')
    prior=read(OLD/'summary.json');history=read(OUT/'historical_quota.json');q=completion['quota'];ledger=completion['ledger']
    assert completion['status']=='NOT_COMPLETE' and completion['phase']=='load_and_JIT'
    assert ledger['new_starts']==0 and ledger['new_complete']==0
    assert ledger['search_units_started']==176 and ledger['search_units_complete']==175
    download=read(OUT/'download_verification.json');identity=read(OUT/'remote/postrun_identity.json');session=read(OUT/'final_session.json')
    assert download['status']==identity['status']=='PASS' and not session['tmux_present'] and session['run_exit']=='1'
    keys=('core_strict','post_closing_strict','independent','total','forward_attempts')
    delta={k:q[k]-history[k] for k in keys}
    assert all(v==0 for v in delta.values())
    assert q['first_failure']==history['first_failure']=='300k MASKCO forward cap'
    assert q['logical_cells']==history['logical_cells'] and q['merged_children']==history['merged_children']
    manifests=read(OLD/'payload_manifest.json'),read(OUT/'payload_manifest.json')
    names=[n for n in manifests[0] if n.startswith(('C-VRP_','MASKCO_code/'))]
    assert all(manifests[0][n]==manifests[1][n] for n in names)
    rows=list(csv.DictReader((OLD/'matrix_status_180.csv').open(encoding='utf-8-sig')))
    index=read(OUT/'inherited_index.json');by_id={r['id']:r for r in index}
    assert len(rows)==180 and len(by_id)==175
    for row in rows:
        valid=row['status']=='VALID_60S_ONLINE_AUDIT'
        row.update(success_origin_attempt='attempt01' if valid else None,
            continuation_status='INHERITED_VALID' if valid else 'NOT_STARTED',
            continuation_search_launched=False,origin_cpu=0 if valid else None,origin_GPU=1 if valid else None,
            origin_record=str(OLD/'remote'/by_id[row['id']]['local_source']) if valid else None)
    write_csv(OUT/'matrix_status_180.csv',rows)
    for name in ('all_units.csv','paired_results.csv','per_case.csv','anytime_1_10_60.csv',
                 'arm_means.csv','action_time_summary.csv','counter_summary.csv','all_started_costs.csv','failed_units.csv'):
        shutil.copyfile(OLD/name,OUT/('inherited_'+name))
    matrix=dict(V1_development=dict(valid=60,expected=60),V2_development=dict(valid=60,expected=60),
        V1_final=dict(valid=55,expected=60,historical_failed=1,not_started=4,new_search_starts=0))
    missing=[r for r in rows if r['status']!='VALID_60S_ONLINE_AUDIT']
    save(OUT/'missing_matrix.json',dict(target=180,valid=175,missing=missing))
    now=dt.datetime.now(dt.timezone.utc);start=dt.datetime.fromisoformat(plan['budget_start_utc'])
    elapsed=(now-start).total_seconds();cumulative=12166.240791+elapsed
    old_delivery=prior['delivery'];post_upper=old_delivery['post_recovery_report_upper_s']+elapsed
    implementation_upper=old_delivery['implementation_integration_upper_s']+elapsed
    started=dt.datetime.fromisoformat((OUT/'remote/started_utc.txt').read_text().strip().replace('Z','+00:00'))
    ended=dt.datetime.fromisoformat((OUT/'remote/finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    GPU_new_upper=(ended-started).total_seconds()+2
    GPU_cumulative_upper=10652.226930+GPU_new_upper
    load_new_upper=ledger['worker_wall_seconds']
    caps=[json.loads(x) for x in (raw/'capacity.jsonl').read_text().splitlines()]
    new_rss=max(r['rss_bytes'] for r in caps)/2**20
    new_output=sum(p.stat().st_size for p in raw.rglob('*') if p.is_file())
    pause=(start-dt.datetime.fromisoformat(old_delivery['delivered_utc'])).total_seconds()
    checks=dict(continuation_60m=elapsed<=3600,cumulative_8h=cumulative<=28800,
        implementation_cumulative_upper_2h=implementation_upper<=7200,
        load_cumulative_upper_30m=14.005241462029517+load_new_upper<=1800,
        wait_cumulative_30m=.09916784917004406+ledger['resource_wait_seconds']<=1800,
        post_cumulative_upper_90m=post_upper<=5400,GPU_cumulative_upper_5h=GPU_cumulative_upper<=18000,
        core_800m=q['core_strict']<=800000000,closing_4m=q['post_closing_strict']<=4000000,
        independent_4m=q['independent']<=4000000,total_808m=q['total']<=808000000,forward_320k=q['forward_attempts']<=320000,
        launch_181=ledger['search_units_started']<=181,only_0_of_5_started=ledger['new_starts']==0,
        historical_G_cell_retained=q['logical_cells']['V1_final_rc201_4802_G']==1111837,
        sampled_RSS_4GiB=max(prior['resources']['sampled_tree_peak_RSS_MiB'],new_rss)<=4096,
        output_cumulative_10GiB=prior['resources']['output_bytes']+new_output<=10*2**30,
        raw_download=download['status']=='PASS',source_identity=identity['status']=='PASS',
        numerical_source_bindings=len(names)==101,history_unchanged=True,owned_session_ended=not session['tmux_present'])
    assert all(checks.values()),checks
    costs=dict(historical={k:history[k] for k in keys},continuation_delta=delta,cumulative={k:q[k] for k in keys},
        historical_first_failure=history['first_failure'],current_engineering_failure=completion['error'],
        current_quota_active_first_failure=q['active_attempt_first_failure'],
        current_quota_active_first_failure_note='null is not a success marker; the Provider stage rejection is recorded in completion.error and failure.log',
        historical_G_core=1111837,G_remaining_core=28888163,remaining=dict(core_strict=414381195,
            post_closing_strict=3888196,independent=3511601,total=421780992,forward_attempts=20000))
    time_costs=dict(continuation_e2e_s=elapsed,cumulative_active_e2e_s=cumulative,
        human_pause_between_delivery_and_resume_s=pause,pause_not_active_job_time=True,
        worker_wall_s=ledger['worker_wall_seconds'],load_new_measured_s=None,load_new_upper_s=load_new_upper,
        raw_load_seconds_placeholder=ledger['load_seconds'],resource_wait_new_s=ledger['resource_wait_seconds'],
        GPU_new_recorded_s=ledger['GPU_allocated_seconds'],GPU_new_upper_s=GPU_new_upper,
        GPU_cumulative_upper_s=GPU_cumulative_upper,implementation_cumulative_upper_s=implementation_upper,
        post_cumulative_upper_s=post_upper,
        phase_upper_basis='all continuation end-to-end time conservatively charged as an upper bound to implementation and post/report separately; overlapping bounds are not added to end-to-end')
    summary=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE_ENGINEERING_FAILURE',selected='V1',pair_limit=8,
        coverage=matrix,error=completion['error'],phase=completion['phase'],costs=costs,time_costs=time_costs,
        inherited_development={k:prior['panels'][k] for k in ('V1_development','V2_development')},
        final_means=None,final_audit='NOT_RUN',numerical_retries=0,new_search_starts=0,search_starts_cumulative=176,
        attempt_process_starts=1,source_identity=identity,download=download,inherited_source_files=len(names),
        resources=dict(new_sampled_peak_RSS_MiB=new_rss,new_output_bytes=new_output,prior_runtime=plan['prior_runtime'],runtime=plan['runtime']),
        raw_completion='remote/outputs/completion.json',raw_failure='remote/outputs/failure.log',
        accounting_checks=checks,base_budget=[16,5,4,4],monitor='PAUSED',formal=False,commit=False,push=False)
    save(OUT/'summary.json',summary)
    save(OUT/'delivery_accounting.json',dict(status='PASS_STOPPED_DELIVERY_ACCOUNTING',research_status='NOT_COMPLETE',
        delivered_utc=now.isoformat(),checks=checks,costs=costs,time_costs=time_costs,session=session))
    save(OUT/'campaign_state.json',dict(status='NOT_COMPLETE',decision='NOT_COMPLETE_ENGINEERING_FAILURE',
        failure_stage='load_and_JIT',error=completion['error'],inherited_valid=175,final_valid=55,selected='V1',pair_limit=8,
        new_search_starts=0,new_complete=0,cumulative_search_starts=176,additional_retries=0,
        post_failure_engineering_repairs=0,reported_once=True,delivery_ready=True,monitor='PAUSED'))
    lines=['# 经济SWAP*限定续接attempt02','',
        '**NOT_COMPLETE：恢复入口在加载/JIT预热阶段发生工程失败，退出1。五项搜索均未启动。**','',
        '## 矩阵与锁定','',
        '|阶段|继承成功|本次完成|目标|','|---|---:|---:|---:|',
        '|V1开发|60|0|60|','|V2开发|60|0|60|','|锁定V1最终|55|0|60|','|合计|175|0|180|','',
        'V1开发G−B为+7.137340U，V2为+5.598439U；沿原锁定记录保持V1、K=8，没有重新选版。开发审计分别为1311状态/51434路线和1361状态/53398路线，最大差2.91e-11；本次直接继承。','',
        '最终55项保留原在线与收尾审计身份。缺少rc201/4802的G、D、Q、ALNS、B五项，最终整版独立后处理未运行。最终G−B、G−D、G−Q、G−ALNS四实例等权均值及业务/热图门槛均缺失，不以部分结果判定。逐实例和逐种子的已有业务结果、费用分解及1/10/60秒端点保存在inherited_per_case.csv、inherited_paired_results.csv和inherited_anytime_1_10_60.csv；rc201第三种子仍为空。','',
        '## 本次工程失败','',
        '`economic_swap_star_resume.py`在构造预热调用时，累计Quota仍处于setup阶段，未进入core。原Provider在执行输入构造及前向之前调用require_core，拒绝该调用，错误为`RuntimeError: no core work in closing/post`。新增数据无关恢复检查通过，但未覆盖运行入口的预热阶段状态。','',
        '按照本次再次失败即停止的边界，未修改失败后的恢复实现，未再次启动。新attempt没有搜索history、候选或incumbent，因为错误发生在首个搜索前；原失败G的37.234秒/47状态原件仍留在attempt01，不转成有效成绩。本次失败原件见remote/outputs/failure.log、completion.json和remote/run.log。','',
        '原quota.first_failure继续为`300k MASKCO forward cap`；本次Provider阶段错误由completion.error与failure.log记录。quota.active_attempt_first_failure为空不是成功标记，其原因是该错误由原阶段接口抛出，未经过quota.reject。原件未回填或改写。','',
        '## 新旧成本与累计保护','',
        '|项目|累计上限|原批实耗|本次新增|累计实耗|剩余|','|---|---:|---:|---:|---:|---:|',
        '|核心严格|800000000|385618805|0|385618805|414381195|',
        '|收尾/后处理严格|4000000|111804|0|111804|3888196|',
        '|独立复算|4000000|488399|0|488399|3511601|',
        '|全流程|808000000|386219008|0|386219008|421780992|',
        '|MASKCO前向|320000|300000|0|300000|20000|','',
        '核心、收尾、独立与前向累计快照均与原账完全一致；逻辑槽位账及已合并子进程集合也未变化。本次无ALNS子进程启动或合并。原失败G的1111837次在线核心请求保持，其逻辑槽位剩余28888163次。累计搜索启动仍为176次、成功175次；本次作业进程启动1次，搜索启动0次。剩余调用额度不构成新的续接授权。','',
        '## 时间与资源','',
        f'续接开工：北京时间2026-10-28 09:26:39。截至本次交付登记端到端{elapsed:.3f}秒；加原12166.240791秒，累计活动端到端{cumulative:.3f}秒。两次交付/开工之间的人工审批暂停为{pause:.3f}秒，单列且不计作业活动时间。实施、传输、检查、加载、回收和报告均包含在本次端到端内。','',
        f'失败工作器墙钟{ledger["worker_wall_seconds"]:.6f}秒，资源等待{ledger["resource_wait_seconds"]:.6f}秒。原load_seconds=0是失败前未结算的占位值，不作为零加载成本：本次加载独立实测缺失，保守计入工作器总墙钟上界{load_new_upper:.6f}秒。GPU驻留已记录{ledger["GPU_allocated_seconds"]:.6f}秒，并用包含启动/退出时间戳舍入的{GPU_new_upper:.3f}秒上界扣账；累计GPU上界{GPU_cumulative_upper:.6f}秒。','',
        f'原阶段账不清零。把本次全部端到端分别保守计入实施及收尾/报告的上界后，实施累计上界{implementation_upper:.3f}秒、收尾/回收/报告累计上界{post_upper:.3f}秒；这些是重叠保护上界，不是阶段实测值，不相加为端到端。','',
        f'原175个有效槽位保持attempt01/CPU0/GPU1身份；本次恢复进程使用CPU{plan["runtime"]["cpu"]}/共享5090 GPU{plan["runtime"]["gpu_index"]}，线程1。新采样自有树RSS峰值{new_rss:.3f}MiB，新增原始输出{new_output}字节。没有把两个attempt包装成一次连续运行。','',
        '## 原件与入口','',
        f'{download["files"]}件输出下载SHA通过，{identity["files"]}件载荷首尾身份一致，{len(names)}件继承源码绑定保持。恢复入口为scripts/static_profit/economic_swap_star_resume.py；真实启动命令为job.sh，载荷为payload.zip，完整锁定引用为locked_selection.json及execution.json，原成功单元身份见inherited_index.json，180槽位见matrix_status_180.csv。','',
        '此次只执行新增恢复接口的无真实数据检查，未重跑旧12项测试或8次真实B接入。SWAP*数值模块、原B、ALNS、评价器和接受规则保持原载荷字节。实际失败入口也保持原字节封存。','',
        '## 冻结边界','',
        'attempt01保持NOT_COMPLETE，所有失败及消耗原件保留。本次也为NOT_COMPLETE，不判定方法正负效果，不形成新开发候选。METHOD_FINAL、12份1440步终点、基础16/5/4/4、旧STOP和冻结对比方法保持；正式测试、outer-test、CPU资格及108项统一比较关闭，监控PAUSED，无提交推送。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (OUT/'README.md').write_text('# 经济SWAP*限定续接\n\n**NOT_COMPLETE / 加载预热阶段工程失败**。继承175项，本次搜索启动0，最终仍55/60。未修复或重启。\n\n[报告](RESULTS.md) · [180槽位](matrix_status_180.csv) · [成本](delivery_accounting.json) · [汇总](summary.json)\n',encoding='utf-8')
    state_file=E/'项目当前状态.md';old=state_file.read_text(encoding='utf-8')
    state_file.write_text('> **经济SWAP*限定续接attempt02：NOT_COMPLETE。** 2026-10-28批准仅补最终5项及累计前向320000；恢复接口在加载/JIT预热阶段未进入core，被原Provider阶段约束拒绝，主退出1。已按边界停止，未修复、未重启；本次搜索启动0、前向及请求新增0。原175成功单元继承，V1/K8保持，最终仍55/60；累计启动176次，原G失败成本1111837次保留，最终效果不作判定。19件输出、107载荷及101继承源码绑定通过，会话已结束。原attempt01仍NOT_COMPLETE；METHOD_FINAL、12终点、16/5/4/4和旧STOP保持，正式测试关闭、监控PAUSED，无提交推送。[完整报告](results/static_delivery/economic_swap_star_campaign_20261027/attempt02/RESULTS.md)。\n\n'+old,encoding='utf-8')
    print(json.dumps(dict(status='NOT_COMPLETE',error=completion['error'],new_search_starts=0,valid=175,target=180,
        continuation_e2e_s=elapsed,cumulative_e2e_s=cumulative,cost_delta=delta,checks=checks),ensure_ascii=False))


if __name__=='__main__':main()
