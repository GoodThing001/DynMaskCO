"""Paired full-matrix report from the audited final receipts."""
from collections import Counter, defaultdict
import csv
import datetime as dt
import json
import math
from pathlib import Path
import random
from statistics import fmean, median
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'round05_online'))
from analyze import EPS, KEYS, endpoint, read

ARMS = ('OFS_C', 'TAIL_PAIR', 'TAIL_TRIPLE', 'TAIL_LABELLED', 'ALNS')
COMPARATORS = tuple(a for a in ARMS if a != 'TAIL_LABELLED')
SEEDS = (8801, 8802)
EXTRA = ('tail_gain_U', 'base55_difference_U', 'foregone_C_gain_U')


def write_json(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def write_csv(name, rows):
    with (HERE/name).open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def interval(values):
    rng = random.Random(82347)
    n = len(values)
    boot = sorted(fmean(values[rng.randrange(n)] for _ in range(n)) for _ in range(10_000))
    return [boot[250], boot[9749]]


def before_tail(history):
    return [entry for entry in history if entry['elapsed_s'] <= 55][-1]


def close_activity(worker_seconds, decision):
    start = read(HERE/'activity_start.json')
    seconds = time.perf_counter() - start['started_monotonic_s']
    closed = worker_seconds <= seconds <= start['total_wall_cap_s']
    receipt = dict(**start, closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                   activity_elapsed_s=seconds, remote_worker_s=worker_seconds,
                   remaining_s=start['total_wall_cap_s']-seconds,
                   status='COMPLETE' if closed else 'NOT_COMPLETE', decision=decision if closed else None)
    write_json(HERE/'activity_close.json', receipt)
    return receipt


def append_report(summary):
    labels = dict(OFS_C='C60', TAIL_PAIR='PAIR', TAIL_TRIPLE='TRIPLE', ALNS='ALNS')
    lines = ['', '## 已审计开发结果', '',
             '| 几何 | LABELLED 相对 | 净效益 U | 改善实例 | 最差实例 U | 品质损失 U | 距离费 U | 制冷费 U | 车辆数 |',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for g, comparisons in summary['geometry'].items():
        for a, r in comparisons.items():
            m = r['mean']
            size = 15 if g == 'RC' else 23
            lines.append(f"| {g} | {labels[a]} | {m['U']:+.4f} | {r['improved']}/{size} | "
                         f"{r['worst_case']} {r['worst']:+.4f} | {m['quality_loss_U']:+.4f} | "
                         f"{m['distance_fee_U']:+.4f} | {m['refrigeration_U']:+.4f} | {m['vehicles']:+.4f} |")
    lines += ['', '实例内先平均两种子。各几何的配对分布、描述性 bootstrap 区间和逐种子均值见机器汇总。', '',
              '| 几何 | LABELLED 自身尾段收益 U | 55 秒起点 LABELLED−C U | C 最后 5 秒收益 U | 往返仓差 km | 客户间差 km |',
              '|---|---:|---:|---:|---:|---:|']
    for g, group in summary['geometry'].items():
        m = group['OFS_C']['mean']
        lines.append(f"| {g} | {m['tail_gain_U']:+.4f} | {m['base55_difference_U']:+.4f} | "
                     f"{m['foregone_C_gain_U']:+.4f} | {m['depot_km']:+.4f} | {m['internal_km']:+.4f} |")
    m = summary['mechanisms']['TAIL_LABELLED']
    a = summary['audits']
    c = summary['counts']
    lines += ['', f"LABELLED 共接受 {m['tail_accepted']:,} 次组合改善，终点新增有向路线 {m['new_final_routes']:,} 条，"
              f"尾段墙钟 {m['tail_wall_s']:.3f} 秒。原生枚举邻组 {m['native_groups']:,} 次，"
              f"截断 {m['native_truncated']:,} 次，缓存重用 {m['group_cache_hits']:,} 次。尾段冻结严格请求 {m['strict_requests']:,} 次，"
              f"实际严格计算 {m['strict_actual_computation_attempts']:,} 次。", '',
              '| 尾段 | 原生前缀 | 必要条件排除 | 支配排除 | 尾段实际秒 |',
              '|---|---:|---:|---:|---:|']
    for arm in ('TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED'):
        ops=summary['mechanisms'][arm]
        lines.append(f"| {arm.removeprefix('TAIL_')} | {ops['native_prefixes']:,} | {ops['native_pruned']:,} | "
                     f"{ops['native_dominated']:,} | {ops['tail_wall_s']:.3f} |")
    lines += ['', 
              f"380 个完整单元，独立后审计 {a['states']:,} 个状态、{a['routes']:,} 次路线复算。"
              f"逐记录费用重建通过。回收核对 {summary['recovered_files']:,} 件，自有工作器退出 0。", '',
              f"全批准备、核心及收尾严格请求分别为 {c['prep_strict']:,}、{c['core_strict']:,}、"
              f"{c['post_closing_strict']:,} 次，独立复算 {c['independent']:,} 次，前向尝试 {c['forward_attempts']:,} 次，"
              f"训练 0。工作器实耗 {summary['remote_s']:.3f} 秒。", '',
              '[实例配对](by_instance.csv) · [逐种子配对](by_seed.csv) · [380 项状态](matrix_status.csv) · '
              '[机器汇总](summary.json) · [活动关账](activity_close.json) · [回收凭证](recovered/recovery.json)', '']
    with (HERE/'ROUND.md').open('a', encoding='utf8') as stream:
        stream.write('\n'.join(lines))


def main():
    recovered = HERE/'recovered'
    recovery = read(recovered/'recovery.json')
    if not (recovery['exit'] == 0 and recovery['download_verified'] and recovery['inputs_verified']):
        raise ValueError('worker exit or recovery verification incomplete')
    out = recovered/'outputs'
    production = read(out/'completion.json')
    plan = read(HERE/'plan.json')
    if (production['status'] != 'COMPLETE' or production['accounting']['status'] != 'PASS'
            or len(plan['cells']) != 380 or production['ledger']['complete'] != 380
            or production['ledger']['search_starts'] != 380 or len(production['accounting']['records']) != 761):
        raise ValueError('matrix or production fee closure incomplete')

    pairs, stats, audits, matrix = defaultdict(dict), defaultdict(Counter), Counter(), []
    native = Counter()
    for cell in plan['cells']:
        cid, arm = cell['id'], cell['arm']
        path = out/'cells'/cid
        controller, terminal, fee = (read(path/n) for n in ('controller.json', 'terminal.json.gz', 'receipt.json'))
        post = read(out/'audit'/f'{cid}_receipt.json')
        final = terminal['final']
        if (controller['status'] != 'COMPLETE' or fee['status'] != 'COMPLETE' or post['status'] != 'COMPLETE'
                or terminal['anytime']['60']['incumbent']['score'] != final or not final['independently_audited']):
            raise ValueError('missing timely audited endpoint ' + cid)
        block = (cell['geometry'], cell['case'], cell['search_seed'])
        if arm in pairs[block]:
            raise ValueError('duplicate slot ' + cid)
        pairs[block][arm] = terminal
        stats[arm].update(cells=1, core_rebuilds=terminal['iterations'],
                          online_s=terminal['timing']['search_finished_s'], outer_s=controller['elapsed_s'])
        stats[arm].update(fee['cost'])
        audits.update(states=post['states'], routes=post['cost']['independent'], wall_s=post['elapsed_s'])
        if arm.startswith('TAIL_'):
            t = terminal['tail']
            source_routes = set(tuple(r) for r in before_tail(terminal['history'])['routes'])
            final_routes = set(tuple(r) for r in terminal['routes'])
            stats[arm].update(t['counts'])
            stats[arm].update(t['native'])
            native.update(t['native'])
            stats[arm].update(tail_accepted=len(t['history']), tail_late=int(t['late']),
                              tail_wall_s=t['actual_wall_s'], tail_gain_U=t['gain_U'],
                              new_final_routes=len(final_routes - source_routes), post_audits=post['states'])
        matrix.append(dict(id=cid, case=cell['case'], geometry=cell['geometry'], search_seed=cell['search_seed'],
                           arm=arm, status='AUDITED_COMPLETE', online_s=terminal['timing']['search_finished_s'],
                           outer_s=controller['elapsed_s'], iterations=terminal['iterations'], **endpoint(terminal),
                           **fee['cost'], post_states=post['states'], post_independent=post['cost']['independent']))
    if len(pairs) != 76 or any(set(row) != set(ARMS) for row in pairs.values()):
        raise ValueError('incomplete paired matrix')
    worker_ops = production['quota']['operations']
    if any(value != worker_ops.get(key, 0) for key,value in native.items()):
        raise ValueError('native operation reconciliation')

    seed_rows = []
    grouped = defaultdict(dict)
    for (geo, case, seed), result in sorted(pairs.items()):
        active = result['TAIL_LABELLED']
        v = endpoint(active)
        for cmp in COMPARATORS:
            baseline = endpoint(result[cmp])
            ds = {k:v[k] - baseline[k] for k in KEYS}
            if abs(math.fsum(ds[k] for k in ('U', 'quality_loss_U', 'distance_fee_U', 'refrigeration_U'))) > EPS:
                raise ValueError('fee decomposition discrepancy')
            if cmp == 'OFS_C':
                c55 = before_tail(result[cmp]['history'])['score']['net_benefit_U']
                t = active['tail']
                ds.update(tail_gain_U=t['gain_U'], base55_difference_U=t['base_net_benefit_U']-c55,
                          foregone_C_gain_U=baseline['U']-c55)
                if abs(ds['U']-ds['tail_gain_U']-ds['base55_difference_U']+ds['foregone_C_gain_U']) > EPS:
                    raise ValueError('55-second decomposition discrepancy')
            seed_rows.append(dict(geometry=geo, case=case, search_seed=seed, comparator=cmp, **ds))
            grouped[geo, case, cmp][seed] = ds
    case_rows = []
    by_geo = defaultdict(dict)
    for (geo, case, cmp), rows in sorted(grouped.items()):
        if set(rows) != set(SEEDS):
            raise ValueError('two-seed pairing not complete')
        value = {k: fmean(row[k] for row in rows.values()) for k in next(iter(rows.values()))}
        case_rows.append(dict(geometry=geo, case=case, comparator=cmp, **value))
    for geo, size in (('RC', 15), ('R', 23)):
        for cmp in COMPARATORS:
            rows = [r for r in case_rows if (r['geometry'], r['comparator']) == (geo, cmp)]
            if len(rows) != size:
                raise ValueError('geometry count not complete')
            amounts = [r['U'] for r in rows]
            keys = KEYS + EXTRA if cmp == 'OFS_C' else KEYS
            by_geo[geo][cmp] = dict(mean={k:fmean(row[k] for row in rows) for k in keys},
                improved=sum(u > EPS for u in amounts), ties=sum(abs(u) <= EPS for u in amounts),
                worst=min(amounts), worst_case=min(rows, key=lambda r:r['U'])['case'],
                median_U=median(amounts), paired_bootstrap_95_U=interval(amounts),
                seed_means_U={seed:fmean(r['U'] for r in seed_rows if (r['geometry'], r['comparator'], r['search_seed'])
                                          == (geo, cmp, seed)) for seed in SEEDS})
    rc, r = by_geo['RC'], by_geo['R']
    checks = dict(rc_C=rc['OFS_C']['mean']['U'] >= 35, rc_improved=rc['OFS_C']['improved'] >= 10,
                  rc_worst=rc['OFS_C']['worst'] >= -25, rc_seed_signs=min(rc['OFS_C']['seed_means_U'].values()) > EPS,
                  r_C=r['OFS_C']['mean']['U'] >= -EPS, rc_PAIR=rc['TAIL_PAIR']['mean']['U'] >= 5,
                  rc_TRIPLE=rc['TAIL_TRIPLE']['mean']['U'] >= -5, both_ALNS=min(g['ALNS']['mean']['U'] for g in (rc,r)) > EPS,
                  macro_ALNS=fmean(g['ALNS']['mean']['U'] for g in (rc,r)) >= 25)
    decision = 'DEVELOPMENT_CANDIDATE' if all(checks.values()) else 'STOP_FIXED_RECIPE'
    summary = dict(status='COMPLETE', decision=decision, checks=checks, geometry=by_geo, mechanisms=stats,
                   audits=audits, counts=production['accounting']['known_receipt_totals'], native=native,
                   timing=production['ledger'], remote_s=production['elapsed_s'],
                   recovered_files=len(recovery['files']))
    fields = ['geometry', 'case', 'comparator', *KEYS, *EXTRA]
    case_rows = [{k:r.get(k, '') for k in fields} for r in case_rows]
    seed_rows = [{k:r.get(k, '') for k in [*fields[:3], 'search_seed', *fields[3:]]} for r in seed_rows]
    write_csv('matrix_status.csv', matrix)
    write_csv('by_instance.csv', case_rows)
    write_csv('by_seed.csv', seed_rows)
    append_report(summary)
    close = close_activity(summary['remote_s'], decision)
    summary.update(activity=close, status=close['status'], decision=close['decision'])
    write_json(HERE/'summary.json', summary)
    with (HERE/'ROUND.md').open('a', encoding='utf8') as stream:
        stream.write(f"\n**{close['status']} / {close['decision'] or '未判定'}**。连续活动耗时 "
                     f"{close['activity_elapsed_s']:.3f} 秒，剩余 {close['remaining_s']:.3f} 秒。\n")
    for g, result in by_geo.items():
        print(g, {a:(v['mean']['U'], v['improved'], v['worst'], v['paired_bootstrap_95_U'])
                  for a,v in result.items()})
    print(decision, checks, summary['counts'], summary['remote_s'])


if __name__ == '__main__':
    main()
