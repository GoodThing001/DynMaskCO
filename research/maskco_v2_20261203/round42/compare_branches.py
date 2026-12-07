"""Replay two complete branches at equal decision budgets."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
from statistics import fmean

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
EPS = 1e-6
METHODS = ('heat_second', 'uniform_expected', 'uniform_sampled', 'complement')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def collect(labels, diagnostic, raw, seed):
    rows = read(labels)
    context = {r['context']: r for r in read(diagnostic)}
    with raw.open(encoding='utf-8') as stream:
        parts = {r['context_id']: r for r in map(json.loads, stream)}
    for record in rows:
        key = record['context']
        cs = context[key]['customers']
        candidates = sorted(cs, key=lambda c: (-c['methods']['heat']['regret'], c['customer']))
        first, second, *tail = candidates
        if first['customer'] != record['selected']['heat']:
            raise ValueError(f'Original heat winner differs in {key}')
        values = {int(k): v for k, v in record['labels'].items()}
        if values.keys() != {c['customer'] for c in candidates}:
            raise ValueError(f'Incomplete strictly evaluated branch set in {key}')
        alternative = [second, *tail]
        first_route, first_pos = first['methods']['heat']['route_position']
        existing = len(parts[key]['partial_routes'])
        other = [c for c in alternative if c['methods']['heat']['route_position'][0] < existing
                 and c['methods']['heat']['route_position'][0] != first_route]
        singleton = [c for c in alternative if c['methods']['heat']['route_position'][0] == existing]
        if other:
            complement = other[0]
        elif singleton and first_route < existing:
            complement = singleton[0]
        else:
            complement = max(alternative, key=lambda c: abs(c['methods']['heat']['route_position'][1] - first_pos))
        sampled = random.Random(f'72368/{key}').choice(alternative)
        baseline = values[first['customer']]['split_U']

        def outcome(candidate):
            arm = values[candidate['customer']]
            return dict(U=max(0., arm['split_U'] - baseline),
                        extra_s=arm['rebuild_s'] + arm['split_s'])

        choices = {'heat_second': second, 'uniform_sampled': sampled, 'complement': complement}
        observed = {name: dict(customer=c['customer'], **outcome(c)) for name, c in choices.items()}
        random_rows = [outcome(c) for c in alternative]
        observed['uniform_expected'] = {k: fmean(v[k] for v in random_rows) for k in ('U', 'extra_s')}
        observed['oracle'] = max(v['U'] for v in random_rows)
        lead = values[first['customer']]
        yield dict(case=record['case'], seed=record.get('seed', seed), context=key, first=first['customer'],
                   first_s=lead['rebuild_s'] + lead['split_s'], methods=observed)


def panel(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row['case'], row['seed'])].append(row)
    daily = defaultdict(list)
    for (case, _), items in grouped.items():
        daily[case].append({m: fmean(x['methods'][m]['U'] for x in items) for m in METHODS})
    means = {day: {m: fmean(t[m] for t in parts) for m in METHODS} for day, parts in daily.items()}
    result = {m: dict(U=fmean(v[m] for v in means.values()), improves=sum(r['methods'][m]['U'] > EPS for r in rows),
                      two_branches_ms=1000*fmean(r['first_s']+r['methods'][m]['extra_s'] for r in rows))
              for m in METHODS}
    return dict(contexts=len(rows), days=len(daily), by_day=means, arms=result,
                days_complement_beats_both=sum(v['complement'] > max(v['heat_second'], v['uniform_expected']) + EPS
                                               for v in means.values()),
                complement_beats_both=result['complement']['U'] > max(result[m]['U'] for m in METHODS[:2]) + EPS,
                oracle=fmean(r['methods']['oracle'] for r in rows))


def main(output):
    prior = list(collect(V2/'round39/labels01/labels.json', V2/'round38/diagnostic01/contexts.json',
                         V2/'round33/collect_data01/contexts.jsonl', 72319))
    fresh = list(collect(V2/'round41/labels01/labels.json', V2/'round41/diagnostic01/contexts.json',
                         V2/'round41/collect_data01/contexts.jsonl', None))
    if len(prior) != 80 or len(fresh) != 160 or {r['seed'] for r in fresh} != {72318, 72320}:
        raise ValueError('Expected both complete registered reconstruction panels')
    individual = {s: panel([r for r in fresh if r['seed'] == s]) for s in (72318, 72320)}
    pooled = panel(fresh)
    report = dict(status='PASS', exploratory=panel(prior), by_seed=individual, primary=pooled,
        gate=all(x['complement_beats_both'] for x in individual.values()) and pooled['days_complement_beats_both'] >= 5)
    output.mkdir(parents=True, exist_ok=False)
    for name, payload in (('summary', report), ('decisions', prior+fresh)):
        (output/f'{name}.json').write_text(json.dumps(payload, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(dict(gate=report['gate'], by_seed={s:p['arms'] for s,p in individual.items()}, arms=pooled['arms'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    main(parser.parse_args().output)
