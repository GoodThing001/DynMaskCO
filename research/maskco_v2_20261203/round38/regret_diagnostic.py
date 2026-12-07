"""Evaluate native regret customer choices on all pending customers."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2 / 'round33'))
from fit_slots import shortlist, np
from slot_corpus import FreightDevTask, RouteFeatures, jsonl

RULES = ('heat', 'distance', 'physical')
EPS = 1e-6


def reference(gains, singleton):
    values = sorted((float(gain), -index) for index, gain in enumerate(gains) if np.isfinite(gain))
    values.append((singleton, -len(gains)))
    values.sort(reverse=True)
    best = values[0][0]
    second = values[1][0] if len(values) > 1 else 0.
    return best, second


def decision(task, prices, routes, customer, heat):
    keys, distance, physics, frozen, values = [], [], [], [], []
    singleton = task.route((customer,)).net_benefit
    mass = task.ins['nodes'][customer][3]
    for rid, (route, price) in enumerate(zip(routes, prices)):
        load = mass
        for node in route:
            load += task.ins['nodes'][node][3]
        if load > price.capacity + 1e-7:
            continue
        for pos in range(len(route)+1):
            a, b, detour, physical, _ = price.slot(customer, pos)
            after = task.route(route[:pos] + (customer,) + route[pos:])
            keys.append((rid, pos))
            distance.append(detour)
            physics.append(physical)
            frozen.append(float(heat[a, customer] + heat[customer, b] - heat[a, b]))
            values.append(after.net_benefit - price.before.net_benefit if after.feasible else -np.inf)
    values, distance = np.asarray(values), np.asarray(distance)
    best, second = reference(values, singleton)
    scope = dict(mode='regret', distance_order=np.argsort(distance, kind='stable'), gains=values,
                 detours=distance, singleton_U=singleton, oracle_U=best)
    result = dict(customer=customer, oracle_best=best, oracle_second=second, oracle_regret=best-second,
                  capacity_slots=len(values), methods={})
    for arm, score in zip(RULES, map(np.asarray, (frozen, -distance, physics))):
        chosen = shortlist(scope, score)
        position = chosen['slot_index']
        top, runner_up = chosen['strict_gain_U'], chosen['second_strict_gain_U']
        result['methods'][arm] = dict(regret=chosen['regret_margin_U'], best=top, second=runner_up,
                                     route_position=keys[position] if position is not None else (len(routes), 0))
    return result


def judge(pool, arm):
    ordered = sorted(pool, key=lambda row: row['customer'])
    oracle = max(ordered, key=lambda r: r['oracle_regret'])
    getter = lambda row: row['methods'][arm]
    best_value = max(ordered, key=lambda r: r['oracle_best'] - (getter(r)['second'] or 0.))
    second_value = max(ordered, key=lambda r: getter(r)['best'] - r['oracle_second'])
    chosen = max(ordered, key=lambda r: getter(r)['regret'])
    return dict(customer=chosen['customer'], route_position=getter(chosen)['route_position'],
                oracle_customer=oracle['customer'], choice_gap_U=oracle['oracle_regret'] - chosen['oracle_regret'],
                choice_gap_exact_best_U=oracle['oracle_regret'] - best_value['oracle_regret'],
                choice_gap_exact_second_U=oracle['oracle_regret'] - second_value['oracle_regret'],
                missed_best=sum(r['oracle_best'] - getter(r)['best'] > EPS for r in ordered),
                missed_second=sum(r['oracle_second'] - (getter(r)['second'] or 0.) > EPS for r in ordered))


def main(output, cohort):
    started = perf_counter()
    source = cohort
    contexts = [r for r in jsonl(source / 'collect_data01/contexts.jsonl') if r['mode'] == 'regret']
    manifest = json.loads((source / 'collect_data01/manifest.json').read_text(encoding='utf-8'))
    if len(contexts) != 3 * len(manifest['pools']):
        raise ValueError('Expected all frozen native regret contexts')
    tasks = {case: FreightDevTask(case) for case in {r['case'] for r in contexts}}
    records = []
    with np.load(source / 'heat_bank01/heatmaps.npz', allow_pickle=False) as maps:
        for row in contexts:
            task = tasks[row['case']]
            routes = tuple(map(tuple, row['partial_routes']))
            prices = [RouteFeatures(task, route, task.route(route)) for route in routes]
            heat = maps[row['pool_id']]
            all_customers = [decision(task, prices, routes, i, heat) for i in row['pending']]
            arms = {arm: judge(all_customers, arm) for arm in RULES}
            if (arms['distance']['customer'], arms['distance']['route_position']) != (
                    row['actual_selected_customer'], (row['actual_route_index'], row['actual_position'])):
                raise ValueError(f'Original distance customer/slot parity failed at {row["context_id"]}')
            records.append(dict(case=row['case'], context=row['context_id'], seed=row['seed'], stage=row['stage'],
                                cutoff_s=row['cutoff_s'], customers=all_customers, arms=arms))
    primary = [row for row in records if len(row['customers']) > 1]
    fields = ('choice_gap_U', 'choice_gap_exact_best_U', 'choice_gap_exact_second_U')
    endpoints = {}
    for arm in RULES:
        ops = [row['arms'][arm] for row in primary]
        endpoints[arm] = {key: fmean(row[key] for row in ops) for key in fields}
        endpoints[arm].update(positive_choice_gaps=sum(row['choice_gap_U'] > EPS for row in ops),
                              missed_best=sum(row['missed_best'] for row in ops),
                              missed_second=sum(row['missed_second'] for row in ops))
    summary = dict(status='PASS', contexts=len(records), choices_with_competition=len(primary),
                   pending_decisions=sum(len(row['customers']) for row in primary),
                   audited_slots=sum(c['capacity_slots'] for row in records for c in row['customers']),
                   native_distance_parity=len(records), wall_s=perf_counter()-started, methods=endpoints)
    output.mkdir(parents=True, exist_ok=False)
    for name, data in (('summary', summary), ('contexts', records)):
        (output / f'{name}.json').write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cohort', type=Path, default=V2 / 'round33')
    args = parser.parse_args()
    main(args.output, args.cohort)
