"""Reconcile a stopped worker's receipts without reevaluating any routes."""
from collections import Counter
import datetime as dt
import gzip
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    folder=ROOT/'mechanism/probe'
    out=folder/'recovered/outputs'
    failure=read(out/'failure.json')
    records=[json.loads(line) for line in (out/'receipts.jsonl').read_text(encoding='utf-8').splitlines() if line]
    total=Counter()
    for row in records:
        total.update(row['cost'])
    expected={k:failure['quota'][k] for k in KEYS}
    actual={k:total[k] for k in KEYS}
    timing=[]
    for path in sorted((out/'cells').glob('*/terminal.json.gz')):
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            terminal=json.load(stream)
        trace=terminal.get('prefix_trace') or terminal.get('branch_trace')
        timing.append(dict(id=path.parent.name,arm=terminal['research_arm'],
            completed_iterations=len(trace),
            prefix_finished_s=trace[-1]['elapsed_s'] if terminal['research_arm']=='COMMON' else None,
            branch_wall_s=terminal.get('branch_wall_s'),
            terminal_finished_s=terminal['timing']['search_finished_s']))
    finish=dt.datetime.now(dt.timezone.utc)
    auth=read(ROOT/'authorization.json')
    elapsed=(finish-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    recovery=read(folder/'RECOVERY.json')
    report=dict(experiment_status='NOT_COMPLETE',scientific_comparison='NOT_ESTIMATED',
        failure_class='REGISTERED_BLOCK_WALL_LIMIT',block_limit_s=96,
        worker_elapsed_s=failure['elapsed_s'],completed_paired_blocks=0,
        completed_search_tickets=failure['ledger']['complete'],
        started_search_tickets=failure['ledger']['search_starts'],
        post_audited_tickets=failure['ledger']['audited'],
        retained_terminal_timings=timing,
        observed_receipt_count=len(records),
        receipt_kinds=dict(Counter(r['kind'] for r in records)),
        search_receipt_status=dict(Counter(r['status'] for r in records if r['kind']=='search')),
        partial_receipt_reconciliation='PASS' if actual==expected else 'MISMATCH',
        observed_request_totals=actual,worker_terminal_quota=expected,
        complete_campaign_accounting='UNKNOWN',
        recovery_status=recovery['status'],worker_exit=recovery['worker_exit'],
        worker_exited=recovery['worker_exited'],
        review_utc=finish.isoformat(),total_elapsed_including_review_s=elapsed,
        approved_wall_cap_s=18000,numerical_retries=0,analysis_route_evaluations=0,
        B='NOT_RUN',C='NOT_RUN')
    (ROOT/'failure_review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# A执行完整性与费用核查','',
        '**NOT_COMPLETE；机制优劣与相对ALNS收益均未估计。** 首块n101／17000在第三分叉的repair插入枚举中达到96秒块限；随后外层保护也触发。工作器退出1，回收PASS且已确认退出。','',
        '实际完成一次128迭代公共前缀及一次FULL候选计算，ARCHIVE_ONLY和BEST_ONLY各完成64迭代；RESET_BOTH未形成完整终点。完整配对块0/22，事后独立审计0/88；不能依据两个完成分叉作机制选版。','',
        '| 票据 | 已完成迭代 | 前缀结束秒 | 分叉耗时秒 | 终点写出前累计秒 |',
        '|---|---:|---:|---:|---:|']
    for row in timing:
        fmt=lambda x: f'{x:.3f}' if x is not None else '—'
        lines.append(f"| {row['arm']} | {row['completed_iterations']} | {fmt(row['prefix_finished_s'])} | "
                     f"{fmt(row['branch_wall_s'])} | {row['terminal_finished_s']:.3f} |")
    lines += ['','## 执行预算判断','',
        '96秒共用块限不足以完成本次128＋3×64迭代。较晚执行的分叉只获得前序工作剩余时间，'
        '因此本次截断也不能解释为RESET_BOTH固有更慢。相同三臂的顺序随机化不能挽救缺失配对。'
        '现有准入快照不含完整CPU负载轨迹，不能将耗时差归因于共享负载。',
        '反馈研究方向仍待检验。后续执行设计应给共同前缀与各分叉独立且足够的保护余量，'
        '并在总预算中计入完整320迭代的实际成本；保持候选、迭代数与比较门槛固定。'
        '本轮按登记的零重试规则结束，B/C均NOT_RUN。','',
        '## 已发生费用','',
        f"回收原始收据{len(records)}条：11条数据准入、4条已启动搜索；其中3条搜索COMPLETE、1条FAILED。"
        f"逐项累计与工作器终止quota一致，部分费用对账{report['partial_receipt_reconciliation']}。"
        '这不等于完整实验账本或结果审计通过。',
        '```json',json.dumps(actual,ensure_ascii=False,indent=2),'```','',
        '阶段summary的missing_receipts来自尚未生成的完整completion.accounting视图，'
        '不能将其中列出的全部项目解释为原始收据丢失；本文件直接核查已回收receipts.jsonl。',
        f"含研究、准备、实际尝试与本次收尾，至{finish.isoformat()}累计{elapsed:.3f}/18000秒。",
        '已发生在线独立评价保留原身份；没有新增路线评价、候选或数值重跑。', '',
        '证据：`mechanism/probe/recovered/outputs/failure.json`、`receipts.jsonl`、'
        '`cells/*/terminal.json.gz`、`mechanism/probe/RECOVERY.json`、`failure_review.json`。','']
    (ROOT/'A执行完整性核查.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
