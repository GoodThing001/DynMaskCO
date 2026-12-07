"""Close the matched archive screen and quantify each stage separately."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
EPS = 1e-7


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def main():
    recovered = HERE/'recovered'
    receipt = read(recovered/'recovery.json')
    if receipt['exit'] or not receipt['inputs_verified'] or not receipt['download_verified']:
        raise ValueError('remote completion and recovery are required')
    out = recovered/'outputs'
    finished = read(out/'completion.json')
    sources = {x['id']:x for x in read(HERE/'plan.json')['sources']}
    rows = [json.loads(x) for x in (out/'records.jsonl').read_text().splitlines()]
    if len(rows) != 76 or {r['id'] for r in rows} != set(sources):
        raise ValueError('archive matrix incomplete')
    tally = Counter()
    cases = defaultdict(dict)
    operations = defaultdict(Counter)
    for row in rows:
        src = sources[row['id']]
        if any(row[k] != src[k] for k in ('case','seed','geometry','c60')):
            raise ValueError('source identity mismatch')
        tally.update(row['base_counts'])
        a = {r['arm']:r for r in row['results']}
        best, mix = a['BEST_REPAIR'], a['MIX_REPAIR']
        for arm, result in a.items():
            cost = Counter(result['counts'])
            if cost['strict_requests'] != cost['cache_hit']+cost['cache_miss']:
                raise ValueError('route call accounting')
            if any(e['elapsed_s'] > 5 or not e['score']['independently_audited']
                   for e in result['tail']['history']):
                raise ValueError('late or unaudited credited improvement')
            tally.update(cost)
            operations[arm].update(cost)
        if tally != Counter(row['cumulative']) or abs(max(row['parents_U'])-best['initial_U']) > EPS:
            raise ValueError('paired cost or best-parent discrepancy')
        cases[row['geometry'],row['case']][row['seed']] = dict(
            best=best['initial_U']-row['c60'], mix=mix['initial_U']-row['c60'],
            best_repair=best['terminal_U']-row['c60'], mix_repair=mix['terminal_U']-row['c60'],
            mix_increment=mix['terminal_U']-best['terminal_U'],
            polish_increment=mix['terminal_U']-mix['initial_U'])
    if tally != Counter(finished['counts']):
        raise ValueError('round fee closure')
    groups = {}
    for g,n in (('RC',15),('R',23)):
        result = {}
        for (geo, case), runs in cases.items():
            if geo != g:
                continue
            if set(runs) != {8501,8502}:
                raise ValueError('unpaired instance')
            result[case] = {k:fmean(x[k] for x in runs.values()) for k in next(iter(runs.values()))}
        if len(result) != n:
            raise ValueError('geometry count')
        groups[g] = dict(mean={k:fmean(x[k] for x in result.values()) for k in next(iter(result.values()))},
                         improved=sum(x['mix_repair'] > EPS for x in result.values()),
                         worst=min(x['mix_repair'] for x in result.values()), instances=result)
    rc, r = groups['RC'],groups['R']
    checks = dict(rc_mean=rc['mean']['mix_repair'] >= 35, rc_positive=rc['improved'] >= 10,
                  rc_worst=rc['worst'] >= -25, r_mean=r['mean']['mix_repair'] > EPS,
                  beyond_best_repair=rc['mean']['mix_increment'] >= 8, beyond_mix=rc['mean']['polish_increment'] > EPS)
    result = dict(status='COMPLETE', decision='PROCEED_ONLINE_MIX' if all(checks.values()) else 'STOP_MIX_SCREEN',
                  checks=checks, geometry=groups, counts=tally, operations=operations, remote_s=finished['elapsed_s'])
    with (HERE/'summary.json').open('x', encoding='utf8') as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
    print(result['decision'],checks,dict(tally),result['remote_s'])
    for g,row in groups.items():
        print(g,row['mean'],row['improved'],row['worst'])


if __name__ == '__main__':
    main()
