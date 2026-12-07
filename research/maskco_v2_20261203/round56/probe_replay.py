"""Charge both short probes in a replay of strict paired search trajectories."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

PROBE_SECONDS = {0.3: 0.1, 1.2: 0.15}
OPERATORS = ('relocation', 'macro')


def replay(row):
    horizon = row['budget_s']
    probe = PROBE_SECONDS[horizon]
    parent = row['parent_U']

    def best_by(arm, seconds):
        return max((a['U'] - parent for a in row[arm]['history']
                    if a['global_elapsed_s'] <= seconds + 1e-12), default=0.)

    for arm in OPERATORS:
        if abs(best_by(arm, horizon) - row[arm]['gain_U']) > 1e-6:
            raise ValueError(f'Trajectory does not recover the endpoint for {row["parent_id"]}/{arm}')
    probes = {arm: best_by(arm, probe) for arm in OPERATORS}
    continuation = {arm: max(best_by(arm, horizon - probe), *probes.values()) for arm in OPERATORS}
    greedy = 'relocation' if probes['relocation'] > probes['macro'] + 1e-6 else 'macro'
    utility = {arm: row[arm]['gain_U'] for arm in OPERATORS}
    utility.update(equal_time=max(best_by(arm, horizon / 2) for arm in OPERATORS),
                   probe_then_relocation=continuation['relocation'], probe_then_macro=continuation['macro'],
                   greedy_probe=continuation[greedy], oracle=max(continuation.values()))
    return dict(**{field: row[field] for field in ('parent_id', 'geometry', 'source', 'N', 'phase', 'parent_U')},
                budget_s=horizon, probe_s=probe, probe_gain_U=probes, greedy=greedy, utility=utility)


def aggregate(rows, field=None):
    groups = defaultdict(list)
    for row in rows:
        groups[(row[field] if field else 'ALL', row['geometry'])].append(row)
    result = defaultdict(list)
    for (label, _), records in groups.items():
        result[label].append({
            arm: fmean(row['utility'][arm] for row in records) for arm in records[0]['utility']})
    return {label: {arm: fmean(row[arm] for row in groups) for arm in groups[0]}
            for label, groups in result.items()}


def run(labels, output):
    started = perf_counter()
    source = json.loads((labels / 'summary.json').read_text(encoding='utf-8'))
    if source['status'] != 'COMPLETE':
        raise ValueError('Two completed strict traces per parent and horizon are required')
    with (labels / 'labels.jsonl').open(encoding='utf-8') as stream:
        records = [replay(json.loads(line)) for line in stream]
    if len(records) != source['pairs']:
        raise ValueError('Incomplete replay receipt')
    horizon_summaries = {}
    for horizon in PROBE_SECONDS:
        rows = [r for r in records if r['budget_s'] == horizon]
        total = aggregate(rows)['ALL']
        strongest = max(total[a] for a in ('relocation', 'macro', 'equal_time'))
        horizon_summaries[str(horizon)] = dict(
            utility=total, oracle_margin_U=total['oracle'] - strongest, greedy_margin_U=total['greedy_probe'] - strongest,
            probe_informative_parents=sum(abs(r['probe_gain_U']['relocation'] - r['probe_gain_U']['macro']) > 1e-6 for r in rows),
            by_source=aggregate(rows, 'source'), by_scale=aggregate(rows, 'N'))
    result = dict(status='COMPLETE', parent_pairs=len(records), summary=horizon_summaries,
                  wall_s=perf_counter()-started)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'decisions.jsonl').write_text(''.join(json.dumps(r, allow_nan=False) + '\n' for r in records), encoding='utf-8')
    (output / 'summary.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print({h: (r['oracle_margin_U'], r['greedy_margin_U']) for h, r in horizon_summaries.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.labels, args.output)
