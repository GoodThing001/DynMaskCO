"""Reconcile the flexible-fleet screen and apply its prospective gates."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean
import json

HERE = Path(__file__).resolve().parent
ARMS = ('SPLIT', 'FIXED2', 'FLEX')
EPS = 1e-7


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
    if len(rows) != 76 or len(inputs) != 76 or set(inputs) != {r['id'] for r in rows}:
        raise ValueError('matrix incomplete')
    tally = Counter()
    by_case = defaultdict(dict)
    geometry = {}
    stats = {arm: Counter() for arm in ARMS}
    for row in rows:
        original = inputs[row['id']]
        if any(row[k] != original[k] for k in ('case', 'seed', 'geometry', 'u60_archive')):
            raise ValueError('paired identity changed')
        if abs(row['u58_5'] - original['score']['net_benefit_U']) > EPS:
            raise ValueError('source reference changed')
        vehicles = len(original['routes'])
        tally.update(strict_requests=vehicles, strict_evaluations=vehicles, independent=vehicles)
        arms = {a['arm']: a for a in row['results']}
        if len(row['results']) != 3 or set(arms) != set(ARMS):
            raise ValueError('incomplete paired arms')
        for arm, result in arms.items():
            endpoint = result['endpoint']
            if endpoint is not None and (not endpoint['independently_audited'] or result['late']
                    or abs(endpoint['net_benefit_U'] - row['u58_5'] - result['gain_U']) > EPS):
                raise ValueError('invalid accepted tail endpoint')
            if arm in ('SPLIT', 'FIXED2') and result['vehicle_change_from_split']:
                raise ValueError('fixed-count pairing altered the split fleet')
            if result['gain_U'] + EPS < result['split_gain_U'] or result['split_gain_U'] < -EPS:
                raise ValueError('tail returned a loss relative to its own start')
            cost = Counter(result['counts'])
            if cost['strict_requests'] != cost['strict_evaluations'] + cost['cache_hits']:
                raise ValueError('request/evaluation/cache discrepancy')
            tally.update(cost)
            stats[arm].update(calls=1, late=int(result['late']), selected=len(result['selected']),
                              split_accepted=int(result['split_accepted']), split_gain_U=result['split_gain_U'],
                              vehicle_change_from_split=result['vehicle_change_from_split'],
                              elapsed_s=result['elapsed_s'])
            stats[arm].update(cost)
        if tally != Counter(row['cumulative']):
            raise ValueError('per-source cost discrepancy')
        by_case[row['case']][row['seed']] = dict({a: arms[a]['gain_U'] for a in ARMS},
                                                 archive_loss=row['u60_archive']-row['u58_5'])
        geometry[row['case']] = row['geometry']
    if tally != Counter(completion['counts']):
        raise ValueError('global cost discrepancy')

    by_group = {}
    for g, size in (('RC', 15), ('R', 23)):
        cases = [case for case in sorted(by_case) if geometry[case] == g]
        if len(cases) != size or any(set(by_case[c]) != {8300, 8301} for c in cases):
            raise ValueError('invalid case or seed pairing')
        paired = {}
        for case in cases:
            values = {k: fmean(row[k] for row in by_case[case].values()) for k in (*ARMS, 'archive_loss')}
            values.update(vs_C60=values['FLEX']-values['archive_loss'],
                          vs_FIXED2=values['FLEX']-values['FIXED2'], vs_SPLIT=values['FLEX']-values['SPLIT'])
            paired[case] = values
        mean = {k: fmean(row[k] for row in paired.values()) for k in next(iter(paired.values()))}
        by_group[g] = dict(mean=mean, positive_vs_C60=sum(v['vs_C60'] > EPS for v in paired.values()),
                           worst_vs_C60=min(v['vs_C60'] for v in paired.values()), cases=paired)
    rc, r = by_group['RC'], by_group['R']
    checks = dict(rc_mean=rc['mean']['vs_C60'] >= 25, rc_positive=rc['positive_vs_C60'] >= 8,
                  rc_worst=rc['worst_vs_C60'] >= -25, r_mean=r['mean']['vs_C60'] >= -EPS,
                  beyond_fixed=rc['mean']['vs_FIXED2'] >= 5, beyond_split=rc['mean']['vs_SPLIT'] > EPS)
    result = dict(status='COMPLETE', decision='PROCEED_ONLINE_PILOT' if all(checks.values()) else 'STOP_FLEX_SCREEN',
                  checks=checks, geometry=by_group, operations=stats, counts=tally,
                  remote_s=completion['elapsed_s'])
    with (HERE / 'summary.json').open('x', encoding='utf8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    for g, details in by_group.items():
        print(g, details['mean'], details['positive_vs_C60'], details['worst_vs_C60'])
    print(result['decision'], checks, dict(tally), result['remote_s'])


if __name__ == '__main__':
    main()
