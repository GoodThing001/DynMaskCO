"""Close the screened comparisons from complete, verified receipts."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean
import json

HERE = Path(__file__).resolve().parent
ARMS = ('PAIR_PACK', 'BEST3', 'PACK3')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def main():
    recovered = HERE / 'recovered'
    receipt = read(recovered / 'recovery.json')
    if not (receipt['exit'] == 0 and receipt['download_verified'] and receipt['inputs_verified']):
        raise ValueError('round not complete with verified recovery')
    completion = read(recovered / 'outputs/completion.json')
    rows = [json.loads(x) for x in (recovered / 'outputs/records.jsonl').read_text().splitlines()]
    inputs = {x['id']: x for x in read(HERE / 'plan.json')['sources']}
    if len(rows) != 76 or len(inputs) != 76 or len({r['id'] for r in rows}) != 76:
        raise ValueError('matrix incomplete')
    tally = Counter()
    by_case = defaultdict(list)
    geometry = {}
    operation_stats = {arm: Counter() for arm in ARMS}
    for row in rows:
        original = inputs[row['id']]
        if row['case'] != original['case'] or row['seed'] != original['seed']:
            raise ValueError('wrong case or seed')
        if abs(row['u58_5'] - original['score']['net_benefit_U']) > 1e-7 or row['u60_archive'] != original['u60_archive']:
            raise ValueError('source reference changed')
        vehicles = len(original['routes'])
        tally.update(strict_requests=2*vehicles, strict_evaluations=vehicles, cache_hits=vehicles,
                     independent=vehicles)
        arms = {a['arm']: a for a in row['results']}
        if len(row['results']) != 3 or set(arms) != set(ARMS):
            raise ValueError('incomplete paired arms')
        for arm, result in arms.items():
            endpoint = result['endpoint']
            if endpoint is not None and (not endpoint['independently_audited'] or endpoint['used_vehicles'] != vehicles
                    or result['late']):
                raise ValueError('invalid accepted tail endpoint')
            cost = Counter(result['counts'])
            if cost['strict_requests'] != cost['strict_evaluations'] + cost['cache_hits']:
                raise ValueError('arm request/evaluation/cache discrepancy')
            tally.update(cost)
            operation_stats[arm].update(calls=1, late=int(result['late']), groups=result['tried'],
                                        selected=len(result['selected']), elapsed_s=result['elapsed_s'])
            operation_stats[arm].update(cost)
        if tally != Counter(row['cumulative']):
            raise ValueError('per-source cost closure')
        by_case[row['case']].append(dict({a: arms[a]['gain_U'] for a in ARMS},
                                         archive_loss=row['u60_archive']-row['u58_5']))
        geometry[row['case']] = row['geometry']
    if tally != Counter(completion['counts']):
        raise ValueError('global cost closure')

    by_group = {}
    for g in ('RC', 'R'):
        cases = [case for case in sorted(by_case) if geometry[case] == g]
        if len(cases) != {'RC': 15, 'R': 23}[g] or any(len(by_case[c]) != 2 for c in cases):
            raise ValueError('pairing or geometry coverage')
        paired = {}
        for case in cases:
            values = {k: fmean(row[k] for row in by_case[case]) for k in (*ARMS, 'archive_loss')}
            values.update(vs_C60=values['PACK3']-values['archive_loss'],
                          vs_PAIR=values['PACK3']-values['PAIR_PACK'],
                          vs_BEST=values['PACK3']-values['BEST3'])
            paired[case] = values
        mean = {k: fmean(row[k] for row in paired.values()) for k in next(iter(paired.values()))}
        by_group[g] = dict(mean=mean, positive_vs_C60=sum(v['vs_C60'] > 1e-7 for v in paired.values()),
                           worst_vs_C60=min(v['vs_C60'] for v in paired.values()), cases=paired)
    rc, r = by_group['RC'], by_group['R']
    checks = dict(rc_mean=rc['mean']['vs_C60'] >= 25, rc_positive=rc['positive_vs_C60'] >= 8,
                  rc_worst=rc['worst_vs_C60'] >= -25, r_mean=r['mean']['vs_C60'] >= -1e-7,
                  beyond_pairs=rc['mean']['vs_PAIR'] > 1e-7, beyond_best=rc['mean']['vs_BEST'] > 1e-7)
    result = dict(status='COMPLETE', decision='PROCEED_ONLINE_PILOT' if all(checks.values()) else 'STOP_TAIL_SCREEN',
                  checks=checks, geometry=by_group, operations=operation_stats, counts=tally,
                  remote_s=completion['elapsed_s'])
    with (HERE / 'summary.json').open('x', encoding='utf8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    for g, details in by_group.items():
        print(g, details['mean'], details['positive_vs_C60'], details['worst_vs_C60'])
    print(result['decision'], checks, dict(tally), result['remote_s'])


if __name__ == '__main__':
    main()
