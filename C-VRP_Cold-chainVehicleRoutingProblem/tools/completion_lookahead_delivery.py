"""Finalize the approved continuation's delivery and current-state pointer."""
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/completion_lookahead_campaign_20261027/attempt03'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def main():
    summary=read(OUT/'summary.json');plan=read(OUT/'execution.json');completion=summary['completion']
    session=read(OUT/'final_session.json')
    if session['tmux_present'] or session['run_exit']!='0':raise ValueError('owned session not complete')
    start=dt.datetime.fromisoformat(read(OUT/'authorization.json')['start_utc'])
    now=dt.datetime.now(dt.timezone.utc);elapsed=(now-start).total_seconds()
    after_report=elapsed-summary['continuation_e2e_s']
    phase=summary['phase_costs'];post=phase['post_cumulative_upper_s']+after_report
    ledger=completion['ledger'];quota=completion['quota'];resources=summary['resources']
    checks=dict(continuation_4h=elapsed<14400,cumulative_active_8h=elapsed+1994.7<28800,
        implementation_2h=phase['implementation_cumulative_upper_s']<7200,post_1h=post<3600,
        load_30m=ledger['load_seconds']<1800,wait_30m=ledger['resource_wait_seconds']<1800,
        GPU_4h=ledger['GPU_allocated_seconds']<14400,forwards_200k=ledger['maskco_forwards']<=200000,
        new_starts_129=ledger['new_search_starts']<=129,total_starts_134=ledger['launch_attempts_total']<=134,
        logical_cell_30m=max(quota['logical_cells'].values())<=30000000,
        RSS_4GiB=resources['sampled_tree_peak_RSS_MiB']<=4096,output_10GiB=resources['output_bytes']<=10*2**30,
        new_pool_reconciliation=summary['new_pool_reconciliation']['status']=='PASS_EXACT_NEW_POOLS')
    checks.update({k:quota[k]<=plan['cumulative_request_limits'][k] for k in ('core_strict','post_closing_strict','independent','total')})
    if not all(checks.values()):raise ValueError('delivery budget check failed: '+str(checks))
    delivery=dict(status='PASS_APPROVED_AMENDMENT_CONSERVATIVE_ADMISSION',checks=checks,
        delivered_utc=now.isoformat(),continuation_e2e_s=elapsed,cumulative_active_e2e_s=elapsed+1994.7,
        post_report_finalization_s=after_report,post_cumulative_upper_s=post,
        old_split_verification='NOT_COMPLETE_HISTORICAL_CHILD_SPLIT_UNKNOWN',
        known_actual_requests=summary['known_actual_total_including_history'],
        conservative_request_occupancy=summary['conservative_admission_total_including_history'],
        session=session,reported_once=True)
    save(OUT/'delivery_accounting.json',delivery)
    summary['delivery']=delivery;save(OUT/'summary.json',summary)
    state=read(OUT/'campaign_state.json');state.update(reported_once=True,delivery_ready=True,
        delivered_utc=now.isoformat(),owned_session_ended=True);save(OUT/'campaign_state.json',state)
    final=summary['panels']['R1_final']
    b,r=final['per_case'],final['R_B']
    quality=sum(b[c]['B']['quality_loss_value_U']-b[c]['R']['quality_loss_value_U'] for c in r)/4
    distance=sum(b[c]['B']['distance_km']-b[c]['R']['distance_km'] for c in r)/4
    cold=sum(b[c]['B']['refrigeration_cost_U']-b[c]['R']['refrigeration_cost_U'] for c in r)/4
    extra=f'''
## 最终交付登记

最终R1−B四实例等权收益为{final['mean_R_B']:.6f}U，其中品质收益{quality:.6f}U、距离收益{distance:.6f}U、制冷收益{cold:.6f}U。R1−ALNS为{final['mean_R_ALNS']:.6f}U，四实例均为正；该同批差额与原B相对门槛分别判定。

新增三池由单元记录、45次加载预热严格请求及155,474次后处理路线复算精确重建，PASS_EXACT_NEW_POOLS。含历史已知实际请求为{delivery['known_actual_requests']:,}，累计准入保守占用为{delivery['conservative_request_occupancy']:,}；历史失败ALNS的严格/独立拆分继续未知，未退款或回填。

启动准入空闲显存21,447MiB，满足5,120MiB门槛。共享运行期采样最小空闲显存969MiB；5,120MiB为原执行器的启动准入门槛，运行期采样与启动准入分别保留。本作业退出0，无显存分配失败记录。

完整路径计数取原path记录，包含已完成但迟到的路径；预算内完整候选、被选择路径及审计接受history分别计数，迟到路径不提高60秒成绩。ALNS实际迭代次数未单独保存，未用配置上限填充该项。

交付截至北京时间{now.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')}，续接端到端{elapsed:.3f}秒，含历史的累计活动时间{elapsed+1994.7:.3f}秒；回收/后处理/报告累计保守上界{post:.3f}秒。各项批准保护均通过本次保守准入及新增账本核对；旧分账未知的身份保持。自有tmux会话已结束，未修改周期监控。

实际运行入口为`C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_amended_worker.py`，完整命令及CPU/GPU环境见本目录`job.sh`。推理修复入口为`completion_lookahead_repair.py::repair_with_completion_lookahead`，本轮锁定版本及配置见`remote/outputs/locked_selection.json`。95项继承源码绑定保持，数值函数AST及修复模块字节一致。
'''
    with (OUT/'RESULTS.md').open('a',encoding='utf-8') as stream:stream.write(extra)
    (OUT/'README.md').write_text('''# 完成收益前瞻修复预算修订续接

**COMPLETE / STOP_COMPLETION_LOOKAHEAD_TWO_VERSION_RULE**。R1与R2各48项、锁定R1最终36项全部完成；最终R−B为+2.145600U、改善2/4实例，未过原继续门槛。仅本配方停止，整体MASKCO改进研究目标保持。

[完整报告](RESULTS.md) · [132槽位状态表](matrix_status_132.csv) · [机器汇总](summary.json) · [最终预算登记](delivery_accounting.json)

原件见remote/，实际载荷见payload.zip，执行命令见job.sh，数值语义继承见semantic_reuse_proof.json及inherited_source_bindings.json。原批次NOT_COMPLETE及两次失败原件保持。
''',encoding='utf-8')
    status_file=E/'项目当前状态.md';old=status_file.read_text(encoding='utf-8')
    entry='''> **完成收益前瞻修复预算修订续接attempt03：COMPLETE / STOP_COMPLETION_LOOKAHEAD_TWO_VERSION_RULE。** 经用户明确批准最后一次工程修复与预算修订，继承3单元及8次零分支接入，新增129次、累计134次搜索启动，R1/R2各48项及锁定R1最终36项全部完成，退出0。开发R−B分别+0.697882/−7.671430U；最终R−B +2.145600U、改善2/4、最差−8.618527U，未满足均值与实例数门槛，按原规则停止本配方；同批R−ALNS +47.953900U。三阶段155,474条路线复算通过，最大差2.91e-11；新增三池精确对账通过，历史失败分账仍未知，保守预留不退回。664输出SHA、100载荷身份及95继承源码绑定通过，自有会话结束。原批次NOT_COMPLETE及历史原件保持；METHOD_FINAL、12终点、16/5/4/4及旧STOP不变，正式测试关闭、监控PAUSED，无提交推送。整体MASKCO独立净效益改进研究目标保持。[完整报告](results/static_delivery/completion_lookahead_campaign_20261027/attempt03/RESULTS.md)。

'''
    status_file.write_text(entry+old,encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],decision=summary['decision'],delivery=delivery,
                         final_cost_gains=dict(quality=quality,distance=distance,refrigeration=cold)),ensure_ascii=False))


if __name__=='__main__':main()
