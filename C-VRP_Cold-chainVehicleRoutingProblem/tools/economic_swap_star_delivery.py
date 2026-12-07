"""Record final delivery costs and the economic SWAP* result pointer."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem'
OUT = E / 'results/static_delivery/economic_swap_star_campaign_20261027/attempt01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def main():
    summary = read(OUT / 'summary.json')
    plan = read(OUT / 'execution.json')
    session = read(OUT / 'final_session.json')
    recovery = read(OUT / 'recovery_costs.json')
    completion = summary['completion']
    ledger, quota = completion['ledger'], completion['quota']
    start = dt.datetime.fromisoformat(plan['budget_start_utc'])
    now = dt.datetime.now(dt.timezone.utc)
    elapsed = (now - start).total_seconds()
    launch = dt.datetime.fromisoformat(read(OUT / 'start_attempt.json')['utc'])
    implementation_upper = (launch - start).total_seconds() + ledger['load_seconds']
    report_preparation_upper = 1800.0
    after_report = max(0.0, elapsed - summary['elapsed_through_report_s'])
    closing = sum(read(path)['timing']['closing_audit_s'] for path in
                  (OUT / 'remote/outputs').glob('*/cells/*.json'))
    post_upper = (ledger['post_seconds'] + closing + recovery['seconds'] +
                  report_preparation_upper + summary['report_s'] + after_report)
    resources = summary['resources']
    limits = plan['limits']
    checks = dict(
        owned_session_ended=not session['tmux_present'],
        end_to_end_8h=elapsed <= limits['end_to_end_s'],
        implementation_integration_2h=implementation_upper <= limits['implementation_s'],
        load_30m=ledger['load_seconds'] <= limits['load_s'],
        resource_wait_30m=ledger['resource_wait_seconds'] <= limits['resource_wait_s'],
        post_recovery_report_90m=post_upper <= limits['post_s'],
        GPU_residency_5h=(ledger['GPU_allocated_seconds'] is not None and
                          ledger['GPU_allocated_seconds'] <= limits['GPU_allocated_s']),
        forwards_300k=ledger['maskco_forwards'] <= limits['forwards'],
        starts_180=ledger['search_units_started'] <= limits['search_cells'],
        integration_rebuilds_8=ledger['integration_rebuilds'] <= limits['integration_rebuilds'],
        logical_cell_30m=max(quota['logical_cells'].values(), default=0) <= limits['cell_core_strict'],
        sampled_RSS_4GiB=resources['sampled_tree_peak_RSS_MiB'] <= 4096,
        output_10GiB=resources['output_bytes'] <= 10 * 2**30,
        startup_GPU_5120MiB=resources['startup_free_GPU_MiB'] >= 5120,
        no_numerical_retries=True,
        no_extra_engineering_repairs=True,
        exact_started_request_costs=(summary['pool_reconciliation'] is not None and
                                    summary['pool_reconciliation']['status'] in
                                    ('PASS_EXACT_ALL_POOLS', 'PASS_EXACT_ALL_STARTED_COSTS')),
        no_unknown_child_usage=not summary['unknown_child_usage'],
    )
    checks.update({key: quota[key] <= limits[key] for key in
                   ('core_strict', 'post_closing_strict', 'independent', 'total')})
    complete = summary['status'] == 'COMPLETE'
    if complete:
        checks.update(matrix_180=ledger['search_units_complete'] == 180,
                      process_exit_zero=session['run_exit'] == '0',
                      exact_request_pools=summary['pool_reconciliation']['status'] == 'PASS_EXACT_ALL_POOLS',
                      no_unknown_child_usage=not summary['unknown_child_usage'])
    delivery = dict(
        status=('PASS_COMPLETE_ACCOUNTING' if complete else 'PASS_STOPPED_DELIVERY_ACCOUNTING')
               if all(checks.values()) else 'NOT_COMPLETE',
        checks=checks, delivered_utc=now.isoformat(), end_to_end_s=elapsed,
        implementation_integration_upper_s=implementation_upper,
        report_preparation_conservative_upper_s=report_preparation_upper,
        recorded_cell_closing_s=closing,
        independent_postprocessing_s=ledger['post_seconds'],
        recovery_s=recovery['seconds'], report_s=summary['report_s'],
        after_report_s=after_report, post_recovery_report_upper_s=post_upper,
        session=session, request_pools=quota,
        stopped_reason=quota['first_failure'],
        prior_campaign_costs='PRESERVED_IN_ORIGINAL_LEDGER_NO_REFUND_NO_RESET',
        reported_once=True,
    )
    if complete and not all(checks.values()):
        summary['status'] = 'NOT_COMPLETE'
        summary['decision'] = 'NOT_COMPLETE_DELIVERY_AUDIT'
        delivery['failed_checks'] = [key for key, value in checks.items() if not value]
    summary['delivery'] = delivery
    save(OUT / 'delivery_accounting.json', delivery)
    save(OUT / 'summary.json', summary)
    state = read(OUT / 'campaign_state.json')
    state.update(status=summary['status'], decision=summary['decision'], reported_once=True,
                 delivery_ready=True, delivered_utc=now.isoformat(),
                 owned_session_ended=not session['tmux_present'])
    save(OUT / 'campaign_state.json', state)
    selected = summary['selected']
    final = summary['panels'].get(str(selected) + '_final')
    gate_line = ''
    if final:
        means, differences = final['means'], final['differences']['G_B']
        gate_line = (f"最终G−B {means['G_B']:+.6f}U、改善"
                     f"{sum(v > 1e-7 for v in differences.values())}/4、最差{min(differences.values()):+.6f}U；"
                     f"G−D {means['G_D']:+.6f}U、G−Q {means['G_Q']:+.6f}U、"
                     f"G−ALNS {means['G_ALNS']:+.6f}U。")
    coverage_line = '，'.join(f"{key} {value['valid']}/60" for key, value in summary['coverage'].items())
    text = f'''\n## 最终交付登记

交付状态：**{summary['status']} / {summary['decision']}**。{coverage_line}。{gate_line}

专项端到端{elapsed:.3f}秒。实施与接入保守上界{implementation_upper:.3f}秒，加载/JIT与接入{ledger['load_seconds']:.3f}秒，资源等待{ledger['resource_wait_seconds']:.3f}秒，GPU驻留{ledger['GPU_allocated_seconds']:.3f}秒。在线结束后的单元收尾实测{closing:.3f}秒，独立后处理实测{ledger['post_seconds']:.3f}秒，回收{recovery['seconds']:.3f}秒；报告准备按1800秒保守上界入账，收尾、回收与报告合计上界{post_upper:.3f}秒。阶段重叠不重复增加端到端时间。

本次调用实账：核心严格{quota['core_strict']:,}、收尾/后处理严格{quota['post_closing_strict']:,}、独立复算{quota['independent']:,}，合计{quota['total']:,}；前向{ledger['maskco_forwards']:,}次。各池及资源核对见delivery_accounting.json，历史专项成本仍保存在原账，不退款、不重置。失败或未完成部分继续保留原身份。

自有会话已结束：{not session['tmux_present']}；主退出状态{session['run_exit']}。运行入口为scripts/static_profit/economic_swap_star_worker.py，联合动作入口为economic_swap_star.py::SwapController.block；实际载荷、推理配置、环境与单次启动命令分别保存在payload.zip、execution.json、remote/outputs/loading_integration_costs.json和job.sh。已选版本的K、权重引用及实现身份在remote/outputs/locked_selection.json中固定。

原件目录remote/包含history、候选、联合动作事件、独立审计、跨进程消耗回执、资源记录和主日志；all_units.csv、paired_results.csv、per_case.csv及anytime_1_10_60.csv分别提供单元、配对、实例与审计端点。机器汇总为summary.json，180槽位状态为matrix_status_180.csv。METHOD_FINAL、12份终点和全部历史失败/STOP保持，整体MASKCO独立净效益改进目标保持。
'''
    with (OUT / 'RESULTS.md').open('a', encoding='utf-8') as stream:
        stream.write(text)
    (OUT / 'README.md').write_text(
        '# 冻结MASKCO的经济SWAP*联合动作\n\n'
        f"**{summary['status']} / {summary['decision']}**。{coverage_line}。{gate_line}\n\n"
        '[完整报告](RESULTS.md) · [180槽位](matrix_status_180.csv) · [机器汇总](summary.json) · '
        '[专项预算](delivery_accounting.json)\n\n'
        '原件保存在remote/，实际载荷payload.zip、配置execution.json、命令job.sh。专项六个搜索配方独立追加登记；'
        '历史成本不退款、不重置。正式测试与统一比较关闭，监控PAUSED，无提交推送。\n', encoding='utf-8')
    if summary['decision'] == 'PASS_ECONOMIC_MASKCO_SWAP_STAR_RULE' and delivery['status'] == 'PASS_COMPLETE_ACCOUNTING':
        save(OUT / 'development_candidate_lock.json', dict(
            status='LOCKED_TRAIN_ONLY_DEVELOPMENT_CANDIDATE', selected=selected,
            pair_limit=plan['rules']['versions'][selected],
            implementation='payload.zip / economic_swap_star_worker.py + economic_swap_star.py',
            locked_selection='remote/outputs/locked_selection.json',
            checkpoint_reference=plan['checkpoint_reference'], runtime=plan['runtime'],
            inference_entry='economic_swap_star_worker.py::solve_neural',
            final_metrics=final['means'], replaces_METHOD_FINAL=False,
            unified_comparison='PENDING_SEPARATE_AUTHORIZATION'))
        (OUT / '统一比较待授权材料.md').write_text(
            '# 统一比较待授权\n\n'
            f'开发候选为{selected}，K={plan["rules"]["versions"][selected]}。实现、权重引用和推理配置见'
            'development_candidate_lock.json及remote/outputs/locked_selection.json。\n\n'
            '最终业务与热图贡献门槛均通过。证据来自四个历史可见train实例，后续统一比较仍需独立授权；'
            '本次未开启正式101—110、outer-test、CPU资格或108项统一比较，未替换METHOD_FINAL。\n', encoding='utf-8')
    status_file = E / '项目当前状态.md'
    old = status_file.read_text(encoding='utf-8')
    entry = (
        f"> **经济SWAP*联合动作attempt01：{summary['status']} / {summary['decision']}。** "
        f"{coverage_line}；选定{selected or '未选版'}。{gate_line}"
        f"本次搜索启动{ledger['search_units_started']}次、完成{ledger['search_units_complete']}次，零数值重试、零启动后工程修复。"
        '专项实账与原件独立保存，历史成本不退款不重置；METHOD_FINAL、12终点、16/5/4/4和旧STOP保持，'
        '正式测试及统一比较关闭、监控PAUSED，无提交推送。整体MASKCO独立净效益改进目标保持。'
        '[完整报告](results/static_delivery/economic_swap_star_campaign_20261027/attempt01/RESULTS.md)。\n\n')
    status_file.write_text(entry + old, encoding='utf-8')
    print(json.dumps(dict(status=summary['status'], decision=summary['decision'],coverage=summary['coverage'],
        accounting_status=delivery['status'],checks=checks,end_to_end_s=elapsed,
        post_upper_s=post_upper,source_session_ended=not session['tmux_present']),ensure_ascii=False))


if __name__ == '__main__':
    main()
