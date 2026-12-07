"""Close the paired archive screen from recovered case and audit records."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean
import json
import math

HERE = Path(__file__).resolve().parent
ARMS = ('ORDERED', 'ONCE', 'ACTIVE')
EPS = 1e-7


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def check_counts(row):
    cost = Counter(row)
    if cost['strict_requests'] != cost['cache_hit'] + cost['cache_miss'] or (
            cost['strict_actual_computation_attempts'] != cost['cache_miss']):
        raise ValueError('strict-request reconciliation')
    return cost


def main():
    recovered = HERE / 'recovered'
    receipt = read(recovered / 'recovery.json')
    if not (receipt['exit'] == 0 and receipt['download_verified'] and receipt['inputs_verified']):
        raise ValueError('screen not complete with verified recovery')
    completion = read(recovered / 'outputs/completion.json')
    rows = [json.loads(line) for line in (recovered / 'outputs/records.jsonl').read_text().splitlines()]
    inputs = {r['id']: r for r in read(HERE / 'plan.json')['sources']}
    if len(rows) != 76 or len(inputs) != 76 or set(inputs) != {r['id'] for r in rows}:
        raise ValueError('matrix incomplete')
    tally = Counter()
    cases = defaultdict(dict)
    stats = {arm: Counter() for arm in ARMS}
    for row in rows:
        original = inputs[row['id']]
        if any(row[k] != original[k] for k in ('case', 'seed', 'geometry', 'u60_archive')):
            raise ValueError('paired identity changed')
        if abs(row['u55'] - original['score']['net_benefit_U']) > EPS:
            raise ValueError('source score changed')
        baseline = check_counts(row['baseline_counts'])
        if baseline['strict_requests'] != len(original['routes']) or baseline['independent'] != len(original['routes']):
            raise ValueError('source audit fee mismatch')
        tally.update(baseline)
        results = {a['arm']: a for a in row['results']}
        if len(row['results']) != 3 or set(results) != set(ARMS):
            raise ValueError('incomplete arms')
        for arm, result in results.items():
            prior = row['u55']
            credited_audits = 0
            for state in result['history']:
                score = state['score']
                if (not score['independently_audited'] or not 0 <= state['elapsed_s'] <= 5
                        or score['net_benefit_U'] <= prior + EPS
                        or sorted(c for r in state['routes'] for c in r) != list(range(1, 101))):
                    raise ValueError('invalid accepted screen result')
                prior = score['net_benefit_U']
                credited_audits += len(state['routes'])
            if not math.isclose(prior - row['u55'], result['gain_U'], rel_tol=0, abs_tol=EPS):
                raise ValueError('final score differs from last timely audited score')
            cost = check_counts(result['counts'])
            if cost['independent'] < credited_audits:
                raise ValueError('missing accepted-state independent calls')
            tally.update(cost)
            stats[arm].update(cost)
            stats[arm].update(calls=1, late=int(result['late']), passes=len(result['history']),
                              elapsed_s=result['elapsed_s'],
                              vehicle_change=(result['history'][-1]['score']['used_vehicles']
                                              - len(original['routes'])) if result['history'] else 0)
        if tally != Counter(row['cumulative']):
            raise ValueError('per-case fee mismatch')
        cases[row['geometry'], row['case']][row['seed']] = dict(
            {arm: result['gain_U'] for arm, result in results.items()}, archive_loss=row['u60_archive'] - row['u55'])
    if tally != Counter(completion['counts']):
        raise ValueError('global fee mismatch')
    by_group = {}
    for geometry, size in (('RC', 15), ('R', 23)):
        paired = {}
        for (g, case), seeds in cases.items():
            if g != geometry:
                continue
            if set(seeds) != {8300, 8301}:
                raise ValueError('unpaired case')
            value = {k: fmean(row[k] for row in seeds.values()) for k in (*ARMS, 'archive_loss')}
            value.update(vs_C60=value['ACTIVE'] - value['archive_loss'],
                         vs_ORDERED=value['ACTIVE'] - value['ORDERED'],
                         vs_ONCE=value['ACTIVE'] - value['ONCE'])
            paired[case] = value
        if len(paired) != size:
            raise ValueError('incomplete geometry')
        by_group[geometry] = dict(
            mean={k: fmean(row[k] for row in paired.values()) for k in next(iter(paired.values()))},
            positive=sum(row['vs_C60'] > EPS for row in paired.values()),
            worst=min(row['vs_C60'] for row in paired.values()), cases=paired)
    rc, r = by_group['RC'], by_group['R']
    checks = dict(rc_mean=rc['mean']['vs_C60'] >= 25, rc_positive=rc['positive'] >= 8,
                  rc_worst=rc['worst'] >= -25, r_mean=r['mean']['vs_C60'] >= -EPS,
                  beyond_ordered=rc['mean']['vs_ORDERED'] >= 5, beyond_once=rc['mean']['vs_ONCE'] > EPS)
    summary = dict(status='COMPLETE', decision='PROCEED_ONLINE_PILOT' if all(checks.values()) else 'STOP_REANCHOR_SCREEN',
                   checks=checks, geometry=by_group, counts=tally, operations=stats, remote_s=completion['elapsed_s'])
    with (HERE / 'summary.json').open('x', encoding='utf8') as f:
        json.dump(summary, f, indent=2, allow_nan=False)
    for g, result in by_group.items():
        print(g, result['mean'], result['positive'], result['worst'])
    print(summary['decision'], checks, dict(tally), summary['remote_s'])


if __name__ == '__main__':
    main()
