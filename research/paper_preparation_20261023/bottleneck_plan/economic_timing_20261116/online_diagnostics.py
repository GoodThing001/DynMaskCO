"""Read completed timing-policy archives; never evaluate routes or launch work."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
ARMS = ('ALNS', 'LATE', 'INTERLEAVED')
COMPONENTS = ('native', 'long', 'rr', 'swap')
EPS = 1e-7


def read(path):
    with path.open(encoding='utf-8-sig') as stream:
        return json.load(stream)


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def mean(values):
    values = list(values)
    return fmean(values) if values and all(numeric(v) for v in values) else None


def duration(start, end):
    return max(0., end-start) if numeric(start) and numeric(end) and end >= start else None


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list))
                             else ('UNKNOWN' if value is None else value) for key, value in row.items()})


def analyse_cell(cell, terminal):
    identity = {key: cell[key] for key in ('id', 'arm', 'geometry', 'case', 'block_seed')}
    history = terminal['history']
    calls = terminal.get('economic_calls', [])
    if cell['arm'] != 'ALNS' and len(calls) != 2:
        raise ValueError('Scheduled call record count differs: '+cell['id'])
    initial = history[0]['score']['net_benefit_U']
    final = terminal['final']['net_benefit_U']
    economic_gains = Counter({name: 0. for name in COMPONENTS})
    economic_gain, alns_gain, continuation_gain = 0., 0., 0.
    completed_calls = [call for call in calls if call.get('status') == 'COMPLETE']
    first_end = completed_calls[0].get('actual_end_s') if completed_calls else None
    alns_by_interval = Counter()
    previous = initial
    for event in history[1:]:
        gain = event['score']['net_benefit_U']-previous
        previous = event['score']['net_benefit_U']
        cause = event.get('cause', '')
        if cause.startswith('ECONOMIC_'):
            component = cause.removeprefix('ECONOMIC_')
            economic_gains[component] += gain
            economic_gain += gain
        else:
            alns_gain += gain
            prior_calls = [call for call in completed_calls if numeric(call.get('actual_end_s'))
                           and call['actual_end_s'] <= event['elapsed_s']]
            key = 'after_call_'+str(prior_calls[-1]['call']) if prior_calls else 'before_first_completed_call'
            alns_by_interval[key] += gain
            if numeric(first_end) and event['elapsed_s'] >= first_end:
                continuation_gain += gain

    call_rows, component_rows, known_durations = [], [], []
    for call in calls:
        actual_wall = duration(call.get('actual_start_s'), call.get('actual_end_s'))
        if call.get('skipped'):
            actual_wall = 0.
        known_durations.append(actual_wall)
        result = call.get('result', {})
        row = dict(identity, call=call['call'], status=call.get('status'),
                   scheduled_start_s=call.get('scheduled_start_s'),
                   scheduled_end_s=call.get('scheduled_end_s'),
                   actual_boundary_s=call.get('actual_boundary_s'), delay_s=call.get('delay_s'),
                   skipped=call.get('skipped'), actual_start_s=call.get('actual_start_s'),
                   actual_end_s=call.get('actual_end_s'), actual_call_wall_s=actual_wall,
                   source_elapsed_s=call.get('source_elapsed_s'),
                   source_net_benefit_U=call.get('source_net_benefit_U'),
                   gain_U=call.get('gain_U'), accepted=call.get('accepted'),
                   late=result.get('late'), shared_usage_after=result.get('state'))
        call_rows.append(row)
        for record in result.get('records', []):
            # Skipped components may omit both timestamps. They did no search;
            # exact bookkeeping overhead is not recoverable from this schema.
            elapsed = duration(record.get('started_s'), record.get('finished_s'))
            component_rows.append(dict(identity, call=call['call'],
                component=record['component'], status=record.get('status'),
                started_s=record.get('started_s'), finished_s=record.get('finished_s'),
                actual_component_wall_s=elapsed,
                search_executed=record.get('status') == 'COMPLETE',
                deadline_s=record.get('deadline_s'), gain_U=record.get('gain_U'),
                accepted=record.get('acceptances'), exit=record.get('exit'),
                late=record.get('late'), counts=record.get('counts', {}),
                native=record.get('native', {}), cuts=record.get('cuts', [])))

    total_call_wall = sum(known_durations) if all(numeric(v) for v in known_durations) else None
    all_call_gain = sum(call.get('gain_U', 0.) for call in calls)
    row = dict(identity, initial_U=initial, final_U=final, history_total_gain_U=previous-initial,
               economic_direct_gain_U=economic_gain, alns_history_gain_U=alns_gain,
               alns_continuation_after_first_call_U=continuation_gain if completed_calls else None,
               alns_gain_by_interval=dict(alns_by_interval),
               closing_endpoint_residual_U=final-previous,
               call_gain_minus_economic_history_U=all_call_gain-economic_gain,
               scheduled_calls=len(calls), actual_calls=len(completed_calls),
               skipped_calls=sum(bool(call.get('skipped')) for call in calls),
               missed_window_calls=sum(call.get('status') == 'MISSED_WINDOW' for call in calls),
               mean_boundary_delay_s=mean(call.get('delay_s') for call in calls),
               actual_economic_call_wall_s=total_call_wall,
               alns_active_wall_s=None,
               nominal_60_minus_economic_wall_estimate_s=60.-total_call_wall if numeric(total_call_wall) else None,
               search_finished_s=terminal.get('timing', {}).get('search_finished_s'),
               independent_late_rejections=terminal.get('timing', {}).get('rejected_late_candidates'),
               economic_usage=terminal.get('economic_usage'),
               session_requests=terminal.get('session_requests'),
               component=terminal.get('component'))
    row.update({name+'_direct_gain_U': economic_gains[name] for name in COMPONENTS})
    row.update({name+'_wall_s': sum(r['actual_component_wall_s'] for r in component_rows
                                  if r['component'] == name and r['search_executed'])
                if all(numeric(r['actual_component_wall_s']) for r in component_rows
                       if r['component'] == name and r['search_executed']) else None
                for name in COMPONENTS})
    return row, call_rows, component_rows


def paired_geometry(rows):
    blocks = defaultdict(dict)
    for row in rows:
        blocks[row['geometry'], row['case'], row['block_seed']][row['arm']] = row
    if any(set(arms) != set(ARMS) for arms in blocks.values()):
        raise ValueError('Complete paired three-arm blocks required')
    grouped = defaultdict(list)
    pair_rows = []
    for (geo, case, seed), arms in blocks.items():
        for left, right in (('INTERLEAVED', 'ALNS'), ('LATE', 'ALNS'), ('INTERLEAVED', 'LATE')):
            a, b = arms[left], arms[right]
            values = dict(final_difference_U=a['final_U']-b['final_U'],
                initial_difference_U=a['initial_U']-b['initial_U'],
                direct_economic_difference_U=a['economic_direct_gain_U']-b['economic_direct_gain_U'],
                non_economic_history_difference_U=a['alns_history_gain_U']-b['alns_history_gain_U'],
                closing_residual_difference_U=a['closing_endpoint_residual_U']-b['closing_endpoint_residual_U'])
            values['decomposition_residual_U'] = values['final_difference_U']-sum(values[k] for k in (
                'initial_difference_U', 'direct_economic_difference_U',
                'non_economic_history_difference_U', 'closing_residual_difference_U'))
            name = left+'_minus_'+right
            pair_rows.append(dict(geometry=geo, case=case, block_seed=seed, comparison=name, **values))
            grouped[geo, name].append((seed, values))
    geometry_rows = []
    for (geo, name), entries in sorted(grouped.items()):
        by_seed = defaultdict(list)
        for seed, values in entries:
            by_seed[seed].append(values)
        seed_means = {seed: {key: mean(row[key] for row in values) for key in values[0]}
                      for seed, values in by_seed.items()}
        if len(seed_means) != 3:
            raise ValueError('Expected three seeds per geometry')
        values = [row['final_difference_U'] for row in seed_means.values()]
        geometry_rows.append(dict(geometry=geo, comparison=name, seed_count=3,
            improved_seeds=sum(v > EPS for v in values), tied_seeds=sum(abs(v) <= EPS for v in values),
            worsened_seeds=sum(v < -EPS for v in values),
            **{key: mean(row[key] for row in seed_means.values()) for key in next(iter(seed_means.values()))},
            by_seed=seed_means))
    return pair_rows, geometry_rows


def arm_summary(rows, calls, components):
    result = {}
    numeric_keys = ('final_U', 'economic_direct_gain_U', 'alns_history_gain_U',
        'alns_continuation_after_first_call_U', 'actual_economic_call_wall_s',
        'nominal_60_minus_economic_wall_estimate_s', 'mean_boundary_delay_s',
        *(name+'_direct_gain_U' for name in COMPONENTS), *(name+'_wall_s' for name in COMPONENTS))
    for arm in ARMS:
        selected = [row for row in rows if row['arm'] == arm]
        by_geo = defaultdict(list)
        for row in selected:
            by_geo[row['geometry']].append(row)
        equal = {key: mean(mean(row[key] for row in values) for values in by_geo.values())
                 for key in numeric_keys}
        arm_calls = [call for call in calls if call['arm'] == arm]
        result[arm] = dict(cells=len(selected), geometries=len(by_geo), geometry_equal_mean=equal,
            calls_status=dict(Counter(call['status'] for call in arm_calls)),
            actual_calls=sum(row['actual_calls'] for row in selected),
            skipped_calls=sum(row['skipped_calls'] for row in selected),
            component_status={name: dict(Counter(row['status'] for row in components
                if row['arm'] == arm and row['component'] == name)) for name in COMPONENTS},
            economic_usage_totals={key: sum(row['economic_usage'][key] for row in selected)
                if all(isinstance(row.get('economic_usage'), dict) and numeric(row['economic_usage'].get(key))
                       for row in selected) else None
                for key in ('native_prefixes', 'native_strict', 'long_requests', 'rr_requests', 'swap_requests', 'calls')},
            session_requests_totals={key: sum(row['session_requests'][key] for row in selected)
                if all(isinstance(row.get('session_requests'), dict) and numeric(row['session_requests'].get(key))
                       for row in selected) else None
                for key in ('alns_strict_requests', 'economic_strict_requests', 'closing_strict_requests')})
    return result


def fmt(value):
    return f'{value:.6f}' if numeric(value) else 'UNKNOWN'


def markdown(report):
    lines = ['# 调用时机诊断', '',
        f"阶段 `{report['phase']}`；完整性 `{report['status']}`；原业务判定 `{report['registered_decision']}`。",
        '数值来自回收终点与已审计历史，不重新评价路线。每个几何先平均三种子，再做几何等权汇总。', '',
        '| 臂 | 完成调用 | 跳过调用 | 调用耗时/单元秒 | 直接经济收益 U | 首次调用后 ALNS 历史改善 U |',
        '|---|---:|---:|---:|---:|---:|']
    for arm, data in report['by_arm'].items():
        values = data['geometry_equal_mean']
        lines.append(f"| {arm} | {data['actual_calls']} | {data['skipped_calls']} | "
            f"{fmt(values['actual_economic_call_wall_s'])} | {fmt(values['economic_direct_gain_U'])} | "
            f"{fmt(values['alns_continuation_after_first_call_U'])} |")
    lines += ['', '| 臂 | native U | long U | RR U | SWAP U |', '|---|---:|---:|---:|---:|']
    for arm, data in report['by_arm'].items():
        lines.append('| '+arm+' | '+' | '.join(fmt(data['geometry_equal_mean'][key+'_direct_gain_U']) for key in COMPONENTS)+' |')
    lines += ['', '| 几何 | 比较 | 平均差 U | 改善种子/3 | 经济直接差 U | 非经济历史差 U |',
              '|---|---|---:|---:|---:|---:|']
    for row in report['by_geometry']:
        lines.append(f"| {row['geometry']} | {row['comparison']} | {fmt(row['final_difference_U'])} | "
                     f"{row['improved_seeds']}/3 | {fmt(row['direct_economic_difference_U'])} | "
                     f"{fmt(row['non_economic_history_difference_U'])} |")
    lines += ['', '## 解释边界', '',
        '终点差 = 初始差 + 经济调用直接改善差 + 非经济 ALNS 历史改善差 + 关闭复算残差。'
        '这是记录轨迹的描述性恒等分解。经济调用会改变后续 current、best 和路线缓存，'
        '后续 ALNS 改善并非独立的因果贡献，也不是未调用经济算子时的反事实。', '',
        '实际调用耗时来自 actual_start/actual_end；组件耗时只对具有完整起止的执行记录求和。'
        'SKIPPED 记录若无完整计时，耗时为 UNKNOWN。ALNS 精确活跃秒数为 UNKNOWN；'
        '60 减经济调用墙钟仅是剩余窗口估计，还包含初始化、审计、框架开销和可能的跨截止运行。', '',
        '缺失窗口不剔除，延迟与跳过原因见调用 CSV。组件累计请求见 JSON，'
        '阈值及原业务判定保持阶段 summary 原值。', '',
        '文件：`online_diagnostics.json`、`timing_cells.csv`、`timing_calls.csv`、'
        '`timing_components.csv`、`timing_pairs.csv`、`timing_geometries.csv`。']
    return '\n'.join(lines)+'\n'


def analyse(folder, phase):
    summary_path = folder/'summary.json'
    if not summary_path.is_file():
        return dict(phase=phase, status='NOT_RUN_OR_NOT_COMPLETE', analysed=False)
    summary = read(summary_path)
    if summary.get('status') != 'COMPLETE':
        return dict(phase=phase, status=summary.get('status', 'UNKNOWN'), analysed=False)
    plan = read(folder/'plan.json')
    if summary.get('valid') != len(plan['cells']) or summary.get('expected') != len(plan['cells']):
        raise ValueError('Complete summary and plan counts differ')
    rows, calls, components = [], [], []
    for cell in plan['cells']:
        path = folder/'recovered/outputs/cells'/cell['id']/'terminal.json.gz'
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            terminal = json.load(stream)
        if terminal.get('failure') or not terminal['final']['independently_audited']:
            raise ValueError('Terminal not complete and audited: '+cell['id'])
        row, call_rows, component_rows = analyse_cell(cell, terminal)
        rows.append(row)
        calls.extend(call_rows)
        components.extend(component_rows)
    pairs, geometries = paired_geometry(rows)
    report = dict(status='COMPLETE', phase=phase, analysed=True,
                  registered_decision=summary['decision'], registered_checks=summary.get('checks'),
                  cells=len(rows), by_arm=arm_summary(rows, calls, components),
                  by_geometry=geometries, cells_detail=rows,
                  interpretation='descriptive trajectory decomposition; not causal attribution',
                  alns_exact_active_seconds='UNKNOWN',
                  source_summary=str(summary_path.resolve()),
                  actual_data_reevaluations=0, server_connections=0)
    write_json(folder/'online_diagnostics.json', report)
    for name, data in (('cells', rows), ('calls', calls), ('components', components),
                       ('pairs', pairs), ('geometries', geometries)):
        write_csv(folder/('timing_'+name+'.csv'), data)
    (folder/'调用时机诊断.md').write_text(markdown(report), encoding='utf-8')
    return dict(phase=phase, status='COMPLETE', analysed=True, cells=len(rows),
                output=str((folder/'online_diagnostics.json').resolve()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--phase', choices=('dev', 'confirm', 'all'), default='all')
    args = parser.parse_args()
    phases = ('dev', 'confirm') if args.phase == 'all' else (args.phase,)
    for phase in phases:
        print(json.dumps(analyse(HERE/'online'/phase, phase), ensure_ascii=False))


if __name__ == '__main__':
    main()
