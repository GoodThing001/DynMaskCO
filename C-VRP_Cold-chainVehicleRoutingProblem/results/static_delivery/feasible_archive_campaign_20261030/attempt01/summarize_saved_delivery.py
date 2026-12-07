"""Summarize saved delivery artifacts without rerunning any audit or solver."""
import csv
import datetime as dt
import json
import math
from pathlib import Path

PROJECT = Path(r'D:\PyCharm_\MASKCO-Main')
ATTEMPT = Path(__file__).resolve().parent
RAW = PROJECT / '_fa01/outputs'
CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('B', 'Q', 'M', 'M-D', 'ALNS')
METRICS = ('net_benefit_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(name, value):
    with (ATTEMPT/name).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    plan=read(ATTEMPT/'execution.json');completion=read(RAW/'completion.json')
    accounting=read(ATTEMPT/'report/accounting_reconstruction.json')
    delivery=read(ATTEMPT/'delivery_accounting.json')
    verification=read(ATTEMPT/'download_verification.json');identity=read(ATTEMPT/'postrun_identity.json')
    integration=read(RAW/'integration.json');session=read(ATTEMPT/'session_closed.json')
    rows=list(csv.DictReader((ATTEMPT/'report/all_cells_60.csv').open(encoding='utf-8-sig')))
    by_id={row['id']:row for row in rows}
    per={case:{} for case in CASES}
    for case in CASES:
        for arm in ARMS:
            selected=[row for row in rows if row['case']==case and row['arm']==arm]
            per[case][arm]={k:math.fsum(float(row[k]) for row in selected)/len(selected) for k in METRICS}
    means={arm:{k:math.fsum(per[c][arm][k] for c in CASES)/4 for k in METRICS} for arm in ARMS}
    differences={case:{'M-'+arm:per[case]['M']['net_benefit_U']-per[case][arm]['net_benefit_U']
        for arm in ('B','Q','M-D','ALNS')} for case in CASES}
    delta_means={key:math.fsum(differences[c][key] for c in CASES)/4 for key in differences[CASES[0]]}
    expenses={c:{k:per[c]['B'][k]-per[c]['M'][k] for k in
        ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U')} for c in CASES}
    with (ATTEMPT/'paired_business_descriptive.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        fields=['case','M-B','M-Q','M-M-D','M-ALNS','quality_saving_U','distance_saving_U','cooling_saving_U','vehicles_M_minus_B']
        writer=csv.DictWriter(stream,fields);writer.writeheader()
        for c in CASES:
            writer.writerow(dict(case=c,**differences[c],quality_saving_U=expenses[c]['quality_loss_value_U'],
                distance_saving_U=expenses[c]['distance_cost_U'],cooling_saving_U=expenses[c]['refrigeration_cost_U'],
                vehicles_M_minus_B=per[c]['M']['used_vehicles']-per[c]['B']['used_vehicles']))
    with (ATTEMPT/'all_starts_60.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,['order','id','case','seed','arm','numerical_status','attempt','saved_cost','raw_cell','candidate_log'])
        writer.writeheader()
        for index,cell in enumerate(plan['cells'],1):
            row=by_id[cell['id']]
            writer.writerow(dict(order=index,id=cell['id'],case=cell['case'],seed=cell['seed'],arm=cell['arm'],
                numerical_status=row['status'],attempt='attempt01',saved_cost=row['cost'],
                raw_cell=str(RAW/'cells'/(cell['id']+'.json')),candidate_log=str(RAW/'candidates'/(cell['id']+'.jsonl'))))
    arm_records={}
    for arm in ARMS:
        selected=[row for row in rows if row['arm']==arm]
        counts=[json.loads(row['counts']) for row in selected]
        phases=[json.loads(row['phase_seconds']) for row in selected]
        keys=sorted(set().union(*(c.keys() for c in counts)))
        aggregate={k:dict(saved_sum=sum(c[k] for c in counts if k in c),records_present=sum(k in c for c in counts),
            missing_records=sum(k not in c for c in counts),complete_sum=sum(c[k] for c in counts) if all(k in c for c in counts) else None) for k in keys}
        phase_keys=sorted(set().union(*(c.keys() for c in phases)))
        phase_totals={k:dict(saved_sum_s=math.fsum(c[k] for c in phases if k in c),records_present=sum(k in c for c in phases)) for k in phase_keys}
        valid=[float(row['valid_iterations']) if row['valid_iterations'] else None for row in selected]
        arm_records[arm]=dict(counts=aggregate,phase_seconds=phase_totals,
            complete_valid_iterations=None if any(v is None for v in valid) else sum(valid),
            throughput_per_online_s=None if any(v is None for v in valid) else sum(valid)/720,
            timing_note='Inclusive timers overlap; do not sum as wall time. Missing counter keys retained as unknown.')
    save('counts_and_timing_saved.json',arm_records)
    quota=completion['quota'];limits=plan['request_limits']
    names=('prep_strict','core_strict','post_closing_strict','independent','total','forward_attempts')
    pools={k:quota[k] for k in names};remaining={k:limits[k]-quota[k] for k in names}
    capacity=[json.loads(line) for line in (RAW/'capacity.jsonl').read_text(encoding='utf-8').splitlines()]
    shared=[json.loads(line) for line in (RAW/'shared_resources.jsonl').read_text(encoding='utf-8').splitlines()]
    resources=dict(runtime=plan['runtime'],sampled_tree_RSS_peak_MiB=max(x['rss_bytes'] for x in capacity)/2**20,
        shared_free_GPU_MiB_min=min(x['gpu_free_mib'] for x in shared),shared_free_GPU_MiB_max=max(x['gpu_free_mib'] for x in shared),
        raw_output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file()),archive_bytes=(ATTEMPT/'evidence.zip').stat().st_size,
        GPU_recorded_s=completion['ledger']['GPU_allocated_s'],sampled_peaks_are_not_exact_global_peaks=True)
    save('resources_saved_summary.json',resources)
    active=dt.datetime.fromisoformat(read(ATTEMPT.parent/'authorization.json')['active_start_utc'])
    now=dt.datetime.now(dt.timezone.utc)
    launch=dt.datetime.fromisoformat(read(ATTEMPT/'launch_once.json')['utc'])
    remote_finish=dt.datetime.strptime((PROJECT/'_fa01/root/finished_utc.txt').read_text().strip(),'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
    ledger=completion['ledger']
    residual=ledger['worker_wall_s']-sum(ledger[k] for k in ('load_seconds','integration_seconds','post_seconds','online_seconds'))
    times=dict(prior_preparation_booked_upper_s=2400,execution_active_start_utc=active.isoformat(),
        report_observed_utc=now.isoformat(),execution_active_s=(now-active).total_seconds(),
        cumulative_end_to_end_booked_upper_s=2400+(now-active).total_seconds(),
        implementation_cumulative_upper_s=2400+(launch-active).total_seconds()+max(0,residual),
        worker_load_JIT_s=ledger['load_seconds'],worker_integration_s=ledger['integration_seconds'],
        worker_online_actual_s=ledger['online_seconds'],credited_online_budget_s=ledger['online_budget_s'],
        online_atomic_or_output_overrun_s=ledger['online_seconds']-ledger['online_budget_s'],
        worker_post_s=ledger['post_seconds'],unclassified_worker_control_or_loading_s=residual,
        audit_post_upper_s=ledger['post_seconds']+max(0,residual),
        recovery_delivery_report_upper_s=(now-remote_finish).total_seconds()+1,
        automatic_delivery_s=delivery['delivery_s'],GPU_worker_recorded_s=ledger['GPU_allocated_s'],approval_pause_s=None,
        policy='Unclassified worker residual charged conservatively to implementation and post upper bounds; overlapping bounds are not additive wall time. Current execution includes opening review; preparation charge never reset.')
    save('final_delivery_accounting.json',dict(status='NOT_COMPLETE',numerical_status=completion['status'],
        fee_reconstruction_status=accounting['status'],fee_reconstruction_error=accounting['reconstruction_error'],
        independently_reconstructed_pools=None,saved_worker_pools=pools,remaining_against_saved_pools=remaining,
        numerical_start_count=60,numerical_completed_count=60,integration_rebuilds=8,training=0,fits=0,new_checkpoints=0,
        time=times,session=session,numerical_retries=0,post_failure_repairs=0,post_failure_audit_retries=0,
        historical_project_costs_reference=str(PROJECT/'research/paper_preparation_20261023/bottleneck_plan/feasible_archive_prepared_20261030/project_history_references.json')))
    save('descriptive_business_summary.json',dict(status='DESCRIPTIVE_SAVED_FULL_MATRIX_NOT_A_VALIDATED_METHOD_DECISION',
        cells=len(rows),per_case=per,equal_case_means=means,differences=differences,difference_means=delta_means,
        method_decision='NOT_COMPLETE',business_rule_evaluated=False,learning_contribution_evaluated=False))
    text='# 完整可行解质量与多样性档案：attempt01\n\n'
    text+='**整体NOT_COMPLETE；60/60数值单元、8次接入及原独立后处理完成，数值退出0；费用逐记录重建未闭合，连续执行入口退出1。**\n\n'
    text+='## 停止原因与交付身份\n\n'
    text+="接入四上下文的counts原件均没有direct_model_requests字段。报告器直接索引该字段，费用重建记录reconstruction_error为`'direct_model_requests'`，独立重建结果各池保持null，未判业务门槛。该报告接口遗漏应由本包实现承担；已按零自动修复/重试边界停止，未修改实现、补字段、重新审计或再次回收。\n\n"
    text+=f'原始费用失败记录：[accounting_reconstruction.json](report/accounting_reconstruction.json)；原入口交付报告和状态保留于[report/RESULTS.md](report/RESULTS.md)和[report/summary.json](report/summary.json)。本文件仅汇总已保存证据，不升级结论。\n\n'
    text+='## 完整已保存金额的描述性汇总\n\n'
    text+='先平均各实例三个搜索种子，再对四实例等权。金额来自既有完整60项表，费用核验未完成，不能作为已通过的改进方法或学习贡献判定。\n\n'
    text+='|实例|M−B/U|M−Q/U|M−M-D/U|M−ALNS/U|\n|---|---:|---:|---:|---:|\n'
    for c in CASES:text+='|'+c+'|'+ '|'.join(f'{differences[c][k]:.6f}' for k in ('M-B','M-Q','M-M-D','M-ALNS'))+'|\n'
    text+='|四实例等权|'+'|'.join(f'{delta_means[k]:.6f}' for k in ('M-B','M-Q','M-M-D','M-ALNS'))+'|\n\n'
    text+='|臂|净效益/U|品质损失/U|距离费/U|制冷费/U|车辆数|\n|---|---:|---:|---:|---:|---:|\n'
    for arm in ARMS:text+='|'+arm+'|'+'|'.join(f'{means[arm][k]:.6f}' for k in METRICS)+'|\n'
    text+='\n每实例费用差分见[paired_business_descriptive.csv](paired_business_descriptive.csv)，完整分量和逐搜索种子值见[60项原表](report/all_cells_60.csv)。本批四例均为历史可见train条件；搜索种子不当独立实例，未作正式泛化或显著性结论。没有生成锁定M、validation或统一比较申请。\n\n'
    text+='## 原始独立审计、身份与记录\n\n'
    proof=completion['audit']
    text+=f'接入：{integration["status"]}，4上下文、8重建。搜索60次启动、60有效完成，零失败搜索重试。独立后处理：{proof["status"]}，{proof["states"]}个状态、{proof["routes"]}条路线，最大绝对差{proof["max_absolute_error"]:.12g}。骨干参数前后digest一致。\n\n'
    text+=f'一次回收文件{verification["files"]}件逐文件核对通过，运行载荷{len(identity["files"])}件身份通过；原件保存在远端`{plan["paths"]["outputs"]}`，实际源码为`{plan["paths"]["workspace"]}`。原始压缩包[evidence.zip](evidence.zip)，本地解包目录`{PROJECT/"_fa01"}`。自有工作器和tmux会话已结束，未发送信号。\n\n'
    text+='[60次启动表](all_starts_60.csv)保留顺序、attempt、逐单元原件、候选及保存成本。[1/10/30/60秒端点](report/endpoints.csv)只取原history按时已审计事件；[逐臂计数和耗时](counts_and_timing_saved.json)保留重建、入池、重复、前向、迭代、吞吐及各嵌套计时。缺失键保留未知，known sum不冒充完整总量；嵌套计时不相加当墙钟。\n\n'
    text+='## 保存分账与累计时间\n\n'
    text+='下表是工作器已保存精确计数及按保存值算出的剩余保护，不是逐记录独立费用核验通过。独立重建失败值未填0。所有消耗属于本专项；旧项目成本只引用原账，不重复扣入新池。\n\n'
    text+='|池|保存消耗|累计上限|按保存值剩余|\n|---|---:|---:|---:|\n'
    for k in names:text+=f'|{k}|{pools[k]}|{limits[k]}|{remaining[k]}|\n'
    text+=f'\n准备扣账2400秒保留；从本轮实际开工至当前报告{times["execution_active_s"]:.6f}秒，累计端到端保守占用{times["cumulative_end_to_end_booked_upper_s"]:.6f}/14400秒。实施累计上界{times["implementation_cumulative_upper_s"]:.6f}/5400秒；加载/JIT {ledger["load_seconds"]:.6f}/900秒；接入{ledger["integration_seconds"]:.6f}/600秒。计分在线3600秒，实际online_finished合计{ledger["online_seconds"]:.6f}秒，其中原子操作/输出越界{times["online_atomic_or_output_overrun_s"]:.6f}秒只占外层余量，不增加有效搜索。\n\n'
    text+=f'工作器收尾/后处理{ledger["post_seconds"]:.6f}秒，含未分类控制段的保守后处理上界{times["audit_post_upper_s"]:.6f}/900秒；回收、身份和报告上界{times["recovery_delivery_report_upper_s"]:.6f}/1500秒。未分类工作器段{residual:.6f}秒分别保守覆盖实施与后处理上界，不将重叠上界相加冒充实际墙钟。审批无作业暂停单列未知秒数，不重置旧准备扣账。详细保存于[final_delivery_accounting.json](final_delivery_accounting.json)。\n\n'
    text+=f'实际CPU0/线程1、共享GPU0 `{plan["runtime"]["gpu_uuid"]}`；GPU记录驻留{ledger["GPU_allocated_s"]:.6f}秒，包含CPU对照。采样自有树RSS峰值{resources["sampled_tree_RSS_peak_MiB"]:.3f}MiB，数值输出{resources["raw_output_bytes"]}字节，压缩包{resources["archive_bytes"]}字节。共享显存是共享负载记录，准入11052MiB；采样峰值不等于连续精确极值。\n\n'
    text+='## 冻结与证据边界\n\n'
    text+='容量4、五臂、种子5100/5101/5102及全部数值语义保持，训练、拟合、新检查点0。实际配置[execution.json](execution.json)，运行入口`source/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/feasible_archive_worker.py`，真实命令见父目录actual_command.json和job.sh。\n\n'
    text+='正式判定为NOT_COMPLETE，不设置STOP_FEASIBLE_ARCHIVE_RULE或通过标签，不选择其他臂、版本或终点。METHOD_FINAL、12原终点、16/5/4/4、全部旧STOP及历史原件保持。终端序列attempt06仍有其独立交付缺口；本次未回收或修复它。正式101—110、outer-test、CPU资格与108项关闭，六对比方法不改，监控PAUSED，无提交推送。\n'
    (ATTEMPT/'RESULTS.md').write_text(text,encoding='utf-8')
    print(json.dumps(dict(status='NOT_COMPLETE',numerical=60,fee_error=accounting['reconstruction_error'],descriptive_means=delta_means,time=times),ensure_ascii=True))


if __name__=='__main__':main()
