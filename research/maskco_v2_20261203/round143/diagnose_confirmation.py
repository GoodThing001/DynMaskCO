"""Describe the seven confirmation losses using saved in-budget incumbents only."""

import json
from pathlib import Path
from statistics import fmean, median

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'confirmation01/returned01/formal01'
CHECKPOINTS = (5, 15, 30, 45, 56, 58, 59.2, 60)
ORIGINS = ('single', 'pair', 'triple', 'two_layer', 'continued_pair')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def at(arm, second):
    return max((a['U'] for a in arm['history'] if a['elapsed_s'] <= second), default=arm['initial_U'])


def diagnose():
    summary = read(SOURCE / 'summary.json')
    if summary['status'] != 'PASS' or summary['endpoints'] != 162:
        raise ValueError('Require archived audited confirmation results')
    losses = {name: value for name, value in summary['contrasts']['v1']['by_day'].items() if value < -1e-6}
    if len(losses) != 7:
        raise ValueError('Expected seven loss days')
    blocks = []
    for pair in summary['records']:
        if pair['case'] not in losses:
            continue
        row = read(SOURCE / 'blocks' / f"{pair['key']}.json")
        v1, v2, alns = (row['arms'][name] for name in ('v1', 'v2', 'alns60'))
        source_gap = {str(t): at(v2, t)-at(v1, t) for t in CHECKPOINTS}
        prefix = at(v2, 45)
        v1_post = v1['U'] - at(v1, 45)
        gains = dict.fromkeys(ORIGINS, 0.)
        prev = v2['initial_U']
        for event in v2['history']:
            if event['origin'] in gains:
                gains[event['origin']] += event['U'] - prev
            prev = event['U']
        # A suffix event can occur before 45 only if that prefix stopped early.
        handoff = max(event['U'] for event in v2['history'] if event['origin'] in ('initial', 'alns'))
        post = v2['U'] - prefix
        if abs(sum(gains.values()) - (v2['U'] - handoff)) > 1e-6:
            raise ValueError('Suffix components do not add to the archived total')
        if abs(source_gap['45'] + post - v1_post - source_gap['60']) > 1e-6:
            raise ValueError('Matched-time decomposition does not add to the endpoint gap')
        graph = v2['graph']
        tail = v2['telemetry']
        blocks.append(dict(case=pair['case'], seed=pair['seed'], gap_by_second_U=source_gap,
                           v2_post45_U=post, v1_post45_U=v1_post, v2_minus_continuous45_U=prefix-at(alns, 45),
                           handoff_U=handoff, gains_U=gains, graph=graph,
                           timings={key: tail[key] for key in ('alns_return_s','single_return_s','pair_return_s','triple_return_s',
                                                               'alns_iterations','single_calls','pair_calls','triple_calls','continued_calls')},
                           alns_full_post45_U=alns['U']-at(alns, 45)))
    if len(blocks) != 21:
        raise ValueError('Require three seeds on each loss day')
    days = {}
    for case in sorted(losses):
        rows = [b for b in blocks if b['case'] == case]
        days[case] = dict(gaps={str(t): fmean(r['gap_by_second_U'][str(t)] for r in rows) for t in CHECKPOINTS},
                          v2_post45_U=fmean(r['v2_post45_U'] for r in rows),
                          v1_post45_U=fmean(r['v1_post45_U'] for r in rows),
                          means={m: fmean(r['gains_U'][m] for r in rows) for m in ORIGINS},
                          graph_accepts=sum(r['graph']['accepted'] for r in rows))
    totals = dict(gaps={str(t):fmean(b['gap_by_second_U'][str(t)] for b in blocks) for t in CHECKPOINTS},
                  v2_post45_U=fmean(r['v2_post45_U'] for r in blocks), v1_post45_U=fmean(r['v1_post45_U'] for r in blocks),
                  mean_stage_gain_U={m:fmean(r['gains_U'][m] for r in blocks) for m in ORIGINS},
                  graph_attempts=sum(r['graph']['attempted'] for r in blocks), graph_timely=sum(r['graph']['timely'] for r in blocks),
                  graph_accepts=sum(r['graph']['accepted'] for r in blocks),
                  graph_duration_median_s=median(r['graph']['evaluated_s']-r['graph']['started_s'] for r in blocks if r['graph']['timely']),
                  graph_done_median_s=median(r['graph']['evaluated_s'] for r in blocks if r['graph']['timely']),
                  stage_return_medians_s={k:median(r['timings'][k] for r in blocks) for k in ('alns_return_s','single_return_s','pair_return_s','triple_return_s')},
                  mean_v2_minus_continuous45_U=fmean(r['v2_minus_continuous45_U'] for r in blocks),
                  mean_alns_full_post45_U=fmean(r['alns_full_post45_U'] for r in blocks))
    with (HERE / 'loss_trace_analysis.json').open('x', encoding='utf-8') as output:
        json.dump(dict(totals=totals, days=days, blocks=blocks), output, indent=2, allow_nan=False)
    print(json.dumps(dict(totals=totals, days=days), ensure_ascii=False))


if __name__ == '__main__':
    diagnose()
