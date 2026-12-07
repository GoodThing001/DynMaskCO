"""Deliver the stopped terminal-sequence campaign and its saved cost evidence."""
import datetime as dt
import json
from pathlib import Path
from completion_lookahead_report import write_csv

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt01';RAW=OUT/'remote/outputs'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))


def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def main():
    plan=read(OUT/'execution.json');completion=read(RAW/'completion.json');q=completion['quota'];ledger=completion['ledger']
    identity=read(OUT/'remote/postrun_identity.json');download=read(OUT/'download_verification.json');session=read(OUT/'final_session.json')
    proof=read(RAW/'integration_equivalence.json');recovery=read(OUT/'recovery_costs.json')
    assert completion['status']=='NOT_COMPLETE' and completion['phase']=='load_and_integration'
    assert identity['status']==download['status']=='PASS' and not session['tmux_present'] and session['run_exit']=='1'
    assert ledger['training_runs_started']==ledger['parameter_updates_complete']==ledger['search_units_started']==0
    assert q['total']==q['prep_strict']+q['core_strict']+q['post_closing_strict']+q['independent']
    assert q['prep_strict']==q['operations']['cache_hit']+q['operations']['cache_miss']
    prior=E/'results/static_delivery/economic_swap_star_campaign_20261027/attempt01'
    old_manifest=read(prior/'payload_manifest.json');new_manifest=read(OUT/'payload_manifest.json')
    frozen=[name for name in old_manifest if name.startswith(('C-VRP_','MASKCO_code/'))]
    assert all(old_manifest[name]==new_manifest[name] for name in frozen)
    matrix=[]
    for stage,cells in plan['locked_matrices'].items():
        for cell in cells:matrix.append(dict(panel=stage,**cell,status='NOT_STARTED',net_benefit_U=None,
            quality_loss_value_U=None,distance_km=None,refrigeration_cost_U=None,used_vehicles=None))
    assert len(matrix)==144
    training=[dict(head=name,condition=name[0],training_seed=int(name[1:]),status='NOT_STARTED',
        planned_updates=1024,completed_updates=0,planned_policy_sequences=8192,audited_policy_sequences=0,
        checkpoint512=None,checkpoint1024=None,loss=None,gradient=None)
        for name in plan['training']['heads']]
    write_csv(OUT/'matrix_status_144.csv',matrix);write_csv(OUT/'training_status_4.csv',training)
    sources=read(OUT/'sources.json');write_csv(OUT/'source_provenance_44.csv',[
        dict(id=sid,case=row['case'],seed=row['seed'],cutoff_s=row['cutoff_s'],audited_at_s=row['elapsed_s'],
            source_record=row['source_record'],role=row['task']['role'],fold=row['task']['fold']) for sid,row in sources.items()])
    now=dt.datetime.now(dt.timezone.utc);start=dt.datetime.fromisoformat(plan['budget_start_utc']);elapsed=(now-start).total_seconds()
    launch=dt.datetime.fromisoformat(read(OUT/'start_attempt.json')['utc'])
    implementation_upper=(launch-start).total_seconds()+ledger['load_seconds']
    began=dt.datetime.fromisoformat((OUT/'remote/started_utc.txt').read_text().strip().replace('Z','+00:00'))
    ended=dt.datetime.fromisoformat((OUT/'remote/finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    gpu_upper=(ended-began).total_seconds()+2
    caps=[json.loads(x) for x in (RAW/'capacity.jsonl').read_text().splitlines()]
    admission=[json.loads(x) for x in (RAW/'admission.jsonl').read_text().splitlines()]
    resources=dict(runtime=plan['runtime'],sampled_tree_peak_RSS_MiB=max(r['rss_bytes'] for r in caps)/2**20,
        output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()),startup_free_GPU_MiB=admission[-1]['gpu_free_mib'])
    pools={key:q[key] for key in ('prep_strict','core_strict','post_closing_strict','independent','total','forward_attempts')}
    remaining={key:plan['limits'][key]-q[key] for key in pools if key!='forward_attempts'}
    remaining['forward_attempts']=450000-q['forward_attempts']
    checks=dict(end_to_end_12h=elapsed<=43200,implementation_integration_3h=implementation_upper<=10800,
        load_30m=ledger['load_seconds']<=1800,wait_30m=ledger['resource_wait_seconds']<=1800,
        post_recovery_report_conservative_upper_90m=elapsed<=5400,GPU_upper_8h=gpu_upper<=28800,
        offline_rebuilds_33800=ledger['offline_rebuilds_started']<=33800,
        per_rebuild_50000=q['max_rebuild_strict']<=50000,training_runs_4=ledger['training_runs_started']<=4,
        updates_4096=ledger['parameter_update_attempts']<=4096,training_actions_327680=ledger['training_policy_calls']<=327680,
        backbone_forwards_450000=q['forward_attempts']<=450000,online_starts_144=ledger['search_units_started']<=144,
        startup_GPU_5120MiB=resources['startup_free_GPU_MiB']>=5120,sampled_RSS_4GiB=resources['sampled_tree_peak_RSS_MiB']<=4096,
        output_10GiB=resources['output_bytes']<=10*2**30,source_identity=True,raw_download=True,owned_session_ended=True)
    checks.update({key:q[key]<=plan['limits'][key] for key in remaining if key!='forward_attempts'})
    assert all(checks.values()),checks
    summary=dict(status='NOT_COMPLETE',decision='NO_METHOD_EFFECT_DECISION',phase=completion['phase'],error=completion['error'],
        expected_comparison_cells=144,complete_comparison_cells=0,training_status=training,
        environment_plan_count=1024,environments_completed=ledger['environments_complete'],source_counts=plan['source_counts'],
        terminal_reward_records_planned=32768,terminal_reward_records_audited=ledger['training_sequences_audited'],
        integration_rebuilds_spent=ledger['offline_rebuilds_started'],integration_context_proofs_saved=len(proof['contexts']),
        integration_admission='NOT_COMPLETE',ledger=ledger,request_pools=pools,remaining=remaining,raw_quota=q,
        aggregate_accounting='PASS_SAVED_COUNTER_ARITHMETIC',per_rebuild_receipts_complete=False,
        per_rebuild_evidence_gap='Only the first context costs/equivalence proof were saved; later aggregate consumption remains in completion.json. Do not reconstruct missing per-rebuild receipts.',
        final_metrics=None,development_metrics=None,checkpoint512=None,checkpoint1024=None,
        elapsed_through_delivery_s=elapsed,implementation_integration_upper_s=implementation_upper,
        post_recovery_report_conservative_upper_s=elapsed,post_upper_basis='entire campaign active time as a conservative overlapping upper bound; not a measured phase total',
        GPU_recorded_s=ledger['GPU_allocated_seconds'],GPU_upper_s=gpu_upper,recovery=recovery,
        resources=resources,checks=checks,download=download,source_identity=identity,inherited_source_files=len(frozen),
        numeric_start_attempts=1,numerical_retries=0,post_start_engineering_repairs=0,
        base_budget=[16,5,4,4],additional_small_policy_runs_authorized=4,additional_small_policy_runs_started=0,
        historical_costs='PRESERVED_NO_REFUND_NO_RESET',monitor='PAUSED',formal=False,commit=False,push=False)
    save(OUT/'summary.json',summary)
    save(OUT/'delivery_accounting.json',dict(status='PASS_SAVED_AGGREGATE_ACCOUNTING',research_status='NOT_COMPLETE',
        delivered_utc=now.isoformat(),aggregate_pools=pools,remaining=remaining,ledger=ledger,
        per_rebuild_receipts_complete=False,checks=checks,end_to_end_s=elapsed,implementation_integration_upper_s=implementation_upper,
        post_recovery_report_upper_s=elapsed,GPU_recorded_s=ledger['GPU_allocated_seconds'],GPU_upper_s=gpu_upper,
        session=session,raw_first_failure=q['first_failure'],engineering_failure=completion['error']))
    save(OUT/'campaign_state.json',dict(status='NOT_COMPLETE',phase=completion['phase'],error=completion['error'],
        numeric_starts=1,numerical_retries=0,post_start_engineering_repairs=0,source_plans=1024,environment_baselines_complete=0,
        training_runs_started=0,parameter_updates=0,search_starts=0,comparison_complete=0,comparison_target=144,
        integration_rebuilds_spent=4,integration_context_proofs_saved=1,integration_admission='NOT_COMPLETE',
        reported_once=True,delivery_ready=True,monitor='PAUSED'))
    lines=['# 终端净效益驱动的状态条件序列修复','',
        '**NOT_COMPLETE：接入进度保存发生工程失败，主退出1，后续阶段停止。**','',
        '## 计划与实际状态','',
        '|项目|计划|已发生/完成|证据状态|','|---|---:|---:|---|',
        '|源解/mask计划|1024|1024|仅计划文件；未完成H/B基线环境|',
        '|环境H/B基线|1024|0|未启动|',
        '|真实零残差接入完整修复|≤8|4次已消耗|仅1个上下文等价证明落盘；整体未通过|',
        '|新增小策略训练运行|4|0|未启动|','|参数更新|4096|0|未启动|',
        '|on-policy训练回报序列|32768|0|未产生|','|训练动作决策|≤327680|0|未启动|',
        '|接入小策略决策|单列|20|不是训练序列或独立样本|',
        '|512步开发比较|72|0|全部未启动|','|1024步最终比较|72|0|全部未启动|','',
        '512/1024检查点、训练loss/梯度、最终F−B/F−S/F−ALNS、费用差额及1/10/60秒比较端点均缺失。矩阵状态见matrix_status_144.csv，四头状态见training_status_4.csv。没有以训练指标或部分接入结果判断方法效果，也未生成开发候选。','',
        '## 环境来源与训练身份','',
        '源记录仅来自经济SWAP* attempt01的V1_development中B臂，种子4700/4701/4702、1/10/30/60秒前最近的已审计history。按(种子,时点)次序、实际有序路线tuple去重，不按U选优。r101/r201/rc101/rc201分别保留12/11/12/9个源解，全部fold0/train，main_Product1、品质0.8、名义货值；最终比较原件未进入训练池。','',
        'environment_plan.json包含每实例256个不同源解/mask计划，mask随机流9300/9301/9302/9303，重复在前向前重抽。它们是源解与mask组合，不是生成的客户实例，也不能称为1024个已完成训练环境。sources.json、source_provenance_44.csv及mask_rng_states.json保留来源与随机流。','',
        '本次明确新增4个小策略训练运行（F/S×9100/9101），原定32768条终端训练回报记录；这些训练预算已经单独登记，不能改称为无需训练/新增回报的方案。实际训练未启动，回报记录尚未产生，基础16/5/4/4及原12终点成本不退款、不重置。','',
        '## 工程失败与接入证据','',
        'terminal_sequence_worker.py::integrate按上下文写入同一integration_equivalence.json，复用的economic_shortlist_phaseB.save使用文件只创建模式x。第一份进度记录成功后，第二次写入同一路径触发FileExistsError。失败发生在真实接入阶段，没有进入环境准备、训练或在线比较。','',
        '按照零启动后工程修复/零自动重试边界，失败后未修改或重启数值实现。原件见remote/outputs/failure.log、completion.json、failure_context.txt、integration_equivalence.json及remote/run.log。','',
        '账本记录4次完整重建和2次骨干前向。已落盘证明只含r101的原B/零残差路线、金额及RNG核对；第二上下文的完整等价证明与逐重建费用未落盘，不能补造或把总体接入写为PASS。全局请求消耗已保存在completion.json，失败时最后一条策略轨迹在failure_context.txt；缺少的逐重建明细保留为未知。','',
        'quota.first_failure为空不表示本次成功：该错误来自文件写入接口，原始错误和退出状态由completion.error、failure.log及run.exit记录。没有将其改写成额度通过或数值负结果。','',
        '## 实际分池与失败成本','',
        '|池|上限|已发生|剩余|','|---|---:|---:|---:|',
        f'|环境/接入/训练严格|200000000|{q["prep_strict"]}|{remaining["prep_strict"]}|',
        '|在线核心严格|600000000|0|600000000|','|收尾/后处理严格|8000000|0|8000000|',
        f'|独立复算|8000000|{q["independent"]}|{remaining["independent"]}|',
        f'|全流程|816000000|{q["total"]}|{remaining["total"]}|',
        f'|骨干前向|450000|{q["forward_attempts"]}|{remaining["forward_attempts"]}|','',
        f'严格接口缓存命中{q["operations"]["cache_hit"]}次、miss {q["operations"]["cache_miss"]}次；本阶段未发生缓存外直接模型入口调用。独立计算{q["operations"]["independent_computation_attempts"]}次，另列于独立池。已保存全局计数的求和一致；不将这一核对表述为四次重建的完整逐项费用证明。单次重建已保存最大严格请求{q["max_rebuild_strict"]}，未触及50000保护。','',
        '这些消耗属于本专项的接入失败成本，不混入此前SWAP*、前瞻修复或基础训练账本。未发生ALNS子进程或搜索单元启动。所有剩余额度保持登记，但失败后不构成自动继续授权。','',
        '## 时间、资源及交付','',
        f'UTC开工{plan["budget_start_utc"]}，北京时间2026-10-28 11:33:02。交付登记端到端{elapsed:.3f}秒，实施与受影响接入上界{implementation_upper:.3f}秒；全部实施、检查、传输、等待、加载、失败回收与报告均计入。',
        f'工作器墙钟{ledger["worker_wall_seconds"]:.6f}秒，加载/JIT及接入{ledger["load_seconds"]:.6f}秒，资源等待{ledger["resource_wait_seconds"]:.6f}秒。环境准备、训练及在线搜索均未进入，不把未产生的训练指标填0。GPU驻留记录{ledger["GPU_allocated_seconds"]:.6f}秒，含启停时间戳舍入的保守扣账上界{gpu_upper:.3f}秒。',
        f'回收实测{recovery["seconds"]:.6f}秒。收尾/回收/报告采用整个专项端到端{elapsed:.3f}秒作为重叠保守上界，低于5400秒；不是阶段实测分账，不与其他阶段上界相加为总时间。','',
        '```json',json.dumps(resources,ensure_ascii=False,indent=2),'```','',
        f'{download["files"]}件输出下载SHA通过、{identity["files"]}件载荷首尾身份一致，{len(frozen)}件继承数值及依赖源码绑定保持。8项受影响无数据检查通过，真实接入整体NOT_COMPLETE。原始失败、首次未完成接入记录和全部成本保留，数值入口保持失败时字节。','',
        '实际数值入口：scripts/static_profit/terminal_sequence_worker.py；策略与特征：terminal_sequence_policy.py；分池：terminal_sequence_accounting.py。实际命令和环境见job.sh，完整源码载荷见payload.zip，授权与矩阵见authorization.json、execution.json，局部检查记录见regression/。','',
        '## 研究与冻结边界','',
        '本次为工程未完成，不是终端策略有效性或无效性的数值结论。512/1024同时间矩阵均未启动，不选最好训练种子、不回退中间检查点、不改推S，不换研究方向消耗余量。NLNS§3.2与§4的一手机制核对见本专项授权执行登记及原README；本包没有复现其完整训练规模、critic、并行或SA框架。','',
        'METHOD_FINAL、原12份1440步终点、基础16/5/4/4、全部历史失败、旧STOP及冻结对比方法保持。正式101—110、outer-test、CPU资格和108项统一比较关闭，监控PAUSED，无提交推送。整体MASKCO独立净效益改进研究目标保持。']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (OUT/'README.md').write_text('# 终端净效益序列修复\n\n**NOT_COMPLETE / 接入进度写入工程失败**。4次接入重建已消耗，仅1上下文等价证明落盘；环境、4头训练与144项比较未启动，无方法效果判定。\n\n[报告](RESULTS.md) · [144槽位](matrix_status_144.csv) · [四头状态](training_status_4.csv) · [账本](delivery_accounting.json)\n',encoding='utf-8')
    state=E/'项目当前状态.md';old=state.read_text(encoding='utf-8')
    state.write_text('> **终端净效益驱动序列修复attempt01：NOT_COMPLETE，已停止。** 本次独立授权4个小策略训练运行、4096更新及144项比较；单次启动后在真实接入进度第二次写入同一文件时触发FileExistsError，主退出1，未修复/重启。已消耗4次完整接入重建、2次骨干前向、20次接入策略决策；仅r101等价证明落盘，整体8次接入未通过。1024个源解/mask计划已登记，但环境基线0/1024，训练0/4、更新0/4096、比较0/144，无方法效果判定。环境/接入/训练严格3543、独立复算180、合计3723次，全局计数保存；第二上下文逐重建明细缺失不补造。16输出与109载荷身份、101继承源码绑定通过，会话结束。原方法、12终点、16/5/4/4、旧STOP及历史成本保持，正式测试关闭、监控PAUSED，无提交推送。整体MASKCO改进目标保持。[完整报告](results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt01/RESULTS.md)。\n\n'+old,encoding='utf-8')
    print(json.dumps(dict(status='NOT_COMPLETE',phase=completion['phase'],training_runs=0,searches=0,pools=pools,
        integration_spent=4,saved_contexts=1,end_to_end_s=elapsed,checks=checks),ensure_ascii=False))


if __name__=='__main__':main()
