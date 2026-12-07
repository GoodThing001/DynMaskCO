"""Reconcile recovered execution receipts without evaluating routes."""
from collections import Counter
import datetime as dt
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEYS = ('prep_strict', 'core_strict', 'post_closing_strict', 'independent', 'forward_attempts')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    folder = ROOT / 'mechanism/probe'
    out = folder / 'recovered/outputs'
    failure = read(out / 'failure.json')
    records = [json.loads(line) for line in (out / 'receipts.jsonl').read_text(encoding='utf-8').splitlines() if line]
    costs = Counter()
    for record in records:
        costs.update(record['cost'])
    actual = {key: costs[key] for key in KEYS}
    expected = {key: failure['quota'][key] for key in KEYS}
    recovery = read(folder / 'RECOVERY.json')
    previous = read(ROOT / 'previous_attempt.json')
    old = Path(previous['root'])
    old_common = old / 'mechanism/probe/recovered/outputs/cells/EF_A_xtw_n101_derived_17000_COMMON/terminal.json.gz'
    with gzip.open(old_common, 'rt', encoding='utf-8') as stream:
        old_terminal = json.load(stream)
    old_records = [json.loads(line) for line in (old / 'mechanism/probe/recovered/outputs/receipts.jsonl').read_text(encoding='utf-8').splitlines() if line]
    old_cost = next(row['cost'] for row in old_records if row['kind'] == 'search' and row['id'] == failure['current'])
    controller = read(out / 'cells' / failure['current'] / 'controller.json')
    finish = dt.datetime.now(dt.timezone.utc)
    auth = read(ROOT / 'authorization.json')
    elapsed = (finish - dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    narrative = ('首块n101／17000的128步公共前缀在70秒独立保护处中断；'
                 '前缀完成0/22，经济调用0/22，分叉0/66，完整配对块0/22，事后独立审计0/88。'
                 '机制比较NOT_ESTIMATED，未选版。')
    report = dict(
        experiment_status='NOT_COMPLETE', scientific_comparison='NOT_ESTIMATED',
        failure_class='REGISTERED_PREFIX_WALL_LIMIT', prefix_limit_s=70,
        summary=narrative, worker_elapsed_s=failure['elapsed_s'],
        completed_paired_blocks=failure['ledger']['blocks'],
        completed_search_tickets=failure['ledger']['complete'],
        started_search_tickets=failure['ledger']['search_starts'],
        post_audited_tickets=failure['ledger']['audited'],
        economic_calls=failure['ledger']['economic_calls'],
        observed_receipt_count=len(records),
        receipt_kinds=dict(Counter(row['kind'] for row in records)),
        search_receipt_status=dict(Counter(row['status'] for row in records if row['kind'] == 'search')),
        partial_receipt_reconciliation='PASS' if actual == expected else 'MISMATCH',
        observed_request_totals=actual, observed_request_total=sum(actual.values()),
        worker_terminal_quota=expected, complete_campaign_accounting='UNKNOWN',
        previous_known_request_totals=previous['known_request_totals'],
        previous_actual_cost_refunded=False, previous_results_pooled=False,
        timing_diagnosis=dict(
            previous_prefix_finished_s=old_terminal['prefix_trace'][-1]['elapsed_s'],
            previous_common_finished_s=old_terminal['timing']['search_finished_s'],
            previous_common_core_requests=old_cost['core_strict'],
            current_common_ticket_elapsed_s=controller['elapsed_s'],
            current_common_core_requests=actual['core_strict'],
            interrupted_iteration='UNKNOWN', historical_cpu_utilization='UNKNOWN',
            slowdown_cause='UNRESOLVED', qualification_records_affinity_not_available_cpu_share=True),
        recovery_status=recovery['status'], worker_exit=recovery['worker_exit'],
        worker_exited=recovery['worker_exited'], review_utc=finish.isoformat(),
        total_elapsed_including_review_s=elapsed, approved_wall_cap_s=18000,
        numerical_retries=0, analysis_route_evaluations=0, B='NOT_RUN', C='NOT_RUN')
    (ROOT / 'failure_review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = ['# A执行完整性与费用核查', '',
        '**NOT_COMPLETE；机制优劣与相对ALNS收益均未估计。**', '', narrative, '',
        '工作器在repair插入枚举的时间检查处退出1；回收PASS，已确认退出。当前恢复未产生候选或完整搜索终点。'
        '原尝试与本次恢复分别保留，不合并部分分叉结果。', '',
        '## 时间预算与原因', '',
        '总预算为18000秒：准备700、A4500、B6700、C5600、收尾500。'
        'A前缀70秒、每分叉35秒、候选1秒、整块185秒；各分叉拥有独立时间窗口。'
        '预算加总及阶段嵌套自洽，但执行表明单个前缀70秒的吞吐假设不成立。', '',
        '| 同种子公共票据 | 原尝试 | 本次恢复 |', '|---|---:|---:|',
        f"| 前缀128步 | {old_terminal['prefix_trace'][-1]['elapsed_s']:.3f}秒完成 | 70秒内未完成 |",
        f"| 公共票据耗时 | {old_terminal['timing']['search_finished_s']:.3f}秒 | {controller['elapsed_s']:.3f}秒（FAILED） |",
        f"| 核心请求（含缓存） | {old_cost['core_strict']:,} | {actual['core_strict']:,} |", '',
        '代码差异限于时间保护与时间记录；原有算子、128步前缀、种子、候选范围及选版门槛保持一致。'
        '恢复版的前缀时间检查已正确触发，不存在沿用96秒整块截断的现象。'
        '原公共票据含候选计算，本次只有未完成前缀，因此请求/秒仅能描述执行吞吐，不能作为同等工作量的精确速度比。', '',
        '准入记录只确认CPU0亲和性、单线程及可用内存/磁盘，没有历史CPU占用或进程CPU时间。'
        '失败路径未持久化逐步trace，实际中断迭代数UNKNOWN。共享负载、CPU频率等降速原因均未证实。'
        '当前资源快照无法补回执行期间的CPU记录。', '',
        '## 后续执行判断', '',
        '三臂机制仍值得检验，此次失败不能支持或否定任何一臂。'
        '下一次执行准备应优先补充每个前缀和分叉的进程CPU时间、墙钟时间、已完成迭代数及失败进度留存，'
        '用同一起点的固定工作量区分CPU供给下降与算法工作量增加。'
        '在这些证据缺失时，仅按第一次前缀耗时的倍数增加硬上限，不能证明余量充足。'
        '后续时限须纳入22个完整块和B/C保留预算；保持三臂、固定迭代数、候选窗口及门槛。'
        '本次授权的显式恢复已结束，数值自动重试0，B/C均NOT_RUN。', '',
        '## 已发生费用', '',
        f"原始收据{len(records)}条；类型{report['receipt_kinds']}，搜索状态{report['search_receipt_status']}。"
        f"逐项累计与终止quota一致：{report['partial_receipt_reconciliation']}。", '',
        '```json', json.dumps(actual, ensure_ascii=False, indent=2), '```', '',
        f"本次合计{sum(actual.values()):,}次请求；包含缓存访问，不等同底层计算次数。"
        '完整阶段账本UNKNOWN，已发生部分费用可核对，不填零。', '',
        '旧尝试费用另记：', '```json', json.dumps(previous['known_request_totals'], ensure_ascii=False, indent=2), '```', '',
        f"含准备、执行和本次核查，至{finish.isoformat()}累计{elapsed:.3f}/18000秒。"
        '费用不退款，未发生训练、权重加载或模型前向。', '',
        '原始证据：`mechanism/probe/recovered/outputs/failure.json`、`receipts.jsonl`、'
        '`mechanism/probe/RECOVERY.json`、`failure_review.json`、`previous_attempt.json`。', '']
    (ROOT / 'A执行完整性核查.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
