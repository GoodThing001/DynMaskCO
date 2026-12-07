"""Label the downstream effect of choosing each pending customer first."""

import argparse
import ctypes
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / name) for name in ('round33', 'data', 'round15/bundle02/frozen_solver')]
from collect_native import F64, I32, I64, np, pack, psutil, unpack
from slot_corpus import FreightDevTask, jsonl
from block_split import split

ARMS = ('heat', 'distance', 'physical', 'oracle')
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main(output, cpu, cohort, diagnostic):
    psutil.Process().cpu_affinity([cpu])
    source = cohort / 'collect_data01'
    native = V2 / 'round35/pilot01/native'
    kernel = ctypes.CDLL(str(V2 / 'round35/cache01/rebuild.dll')).rebuild_probe
    kernel.argtypes = [F64, F64, F64, F64, I32, I32, ctypes.c_int, ctypes.c_int, ctypes.c_int, I32, I32, I64]
    kernel.restype = ctypes.c_double
    exact = ctypes.CDLL(str(native / 'split.dll')).split_order
    exact.argtypes = [F64, F64, F64, I32, ctypes.c_int, I32, I64]
    exact.restype = ctypes.c_double
    inputs = {case: tuple(np.ascontiguousarray(item[key], dtype=np.float64) for key in ('nodes', 'distance', 'params'))
              for case, item in read(source / 'inputs.json').items()}
    tasks = {case: FreightDevTask(case) for case in inputs}
    contexts = {row['context_id']: row for row in jsonl(source / 'contexts.jsonl')}
    panel = [row for row in read(diagnostic) if len(row['customers']) >= 2]
    rows, max_error, calls = [], 0., 0
    begin = perf_counter()
    with np.load(cohort / 'heat_bank01/heatmaps.npz', allow_pickle=False) as maps:
        for row in panel:
            ctx = contexts[row['context']]
            case = row['case']
            task, arrays = tasks[case], inputs[case]
            heat = np.ascontiguousarray(maps[ctx['pool_id']])
            values = {}
            for act in row['customers']:
                customer = act['customer']
                route_idx, pos = act['methods']['heat']['route_position']
                partial = [list(r) for r in ctx['partial_routes']]
                if route_idx < len(partial):
                    partial[route_idx].insert(pos, customer)
                else:
                    partial.append([customer])
                parent = pack(partial)
                mask = np.asarray([i for i in ctx['pending'] if i != customer], dtype=np.int32)
                answer = np.full(201, -1, dtype=np.int32)
                trace = np.full(mask.size*3, -1, dtype=np.int32)
                stats = np.zeros(4, dtype=np.int64)
                begin_arm = perf_counter()
                score = kernel(*arrays, heat, parent, mask, len(mask), 1, 0, answer, trace, stats)
                rebuild_s = perf_counter() - begin_arm
                routes = unpack(answer)
                audit = task.evaluate(routes, audit=True)
                started = perf_counter()
                order = tuple(node for route in routes for node in route)
                split_U, split_routes, splits = split(exact, arrays, order)
                split_s = perf_counter() - started
                audited_split = task.evaluate(split_routes, audit=True)
                max_error = max(max_error, abs(audit['net_benefit_U'] - score),
                                abs(audited_split['net_benefit_U'] - split_U))
                if (max_error > EPS or int(stats[3]) != len(mask) or split_U + EPS < score
                    or tuple(node for route in split_routes for node in route) != order):
                    raise ValueError(f'Invalid branch {row["context"]} for customer {customer}')
                values[customer] = dict(customer=customer, position=[route_idx, pos], native_U=audit['net_benefit_U'],
                    split_U=audited_split['net_benefit_U'], routes=routes, split_routes=split_routes,
                    distance_km=audited_split['distance_km'], quality_loss_U=audited_split['quality_loss_value_U'],
                    cooling_U=audited_split['refrigeration_cost_U'], rebuild_s=rebuild_s, split_s=split_s,
                    route_calls=int(stats[0]), split_route_calls=splits)
                calls += 1
            best = max(sorted(values), key=lambda i: values[i]['split_U'])
            selected = {arm: row['arms'][arm]['customer'] for arm in ARMS[:-1]}
            selected['oracle'] = best
            rows.append(dict(case=case, context=row['context'], seed=ctx['seed'], phase_s=ctx['cutoff_s'],
                             stage=ctx['stage'], selected=selected, labels=values))
    expected = sum(row['mode'] == 'regret' and len(row['pending']) >= 2 for row in contexts.values())
    branches = sum(len(row['pending']) for row in contexts.values() if row['mode'] == 'regret' and len(row['pending']) >= 2)
    if len(rows) != expected or calls != branches:
        raise ValueError('The preregistered full set of competitive contexts and branches is incomplete')
    gains = {arm: {case: fmean(row['labels'][row['selected'][arm]]['split_U'] - row['labels'][row['selected']['heat']]['split_U']
                       for row in rows if row['case'] == case) for case in tasks} for arm in ARMS}
    panel_means = {name: fmean(row[name] for r in rows for row in r['labels'].values())
                   for name in ('rebuild_s', 'split_s', 'route_calls', 'split_route_calls')}
    summary = dict(status='PASS', contexts=len(rows), branches=calls, validations=2*calls, cost=panel_means,
        cpu=cpu, wall_s=perf_counter()-begin, max_error_U=max_error, vs_heat_U={arm: fmean(v.values()) for arm, v in gains.items()},
        by_day=gains, oracle_positive_states=sum(r['labels'][r['selected']['oracle']]['split_U'] -
            r['labels'][r['selected']['heat']]['split_U'] > EPS for r in rows),
        oracle_positive_days=sum(value > EPS for value in gains['oracle'].values()))
    output.mkdir(parents=True, exist_ok=False)
    for name, data in (('summary', summary), ('labels', rows)):
        with (output / f'{name}.json').open('x', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cpu', type=int, required=True)
    parser.add_argument('--cohort', type=Path, default=V2 / 'round33')
    parser.add_argument('--diagnostic', type=Path, default=V2 / 'round38/diagnostic01/contexts.json')
    args = parser.parse_args()
    main(args.output, args.cpu, args.cohort, args.diagnostic)
