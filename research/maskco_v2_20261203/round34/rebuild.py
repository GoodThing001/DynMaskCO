"""Run three complete native reconstructions from each frozen destruction."""

import argparse
import ctypes
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND33 = HERE.parent / 'round33'
sys.path.insert(0, str(ROUND33))
from collect_native import F64, I32, I64, compile_library, np, pack, psutil, unpack
from slot_corpus import FreightDevTask, jsonl

METHODS = ('heat', 'distance', 'physical')
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, payload):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)


def build(output, compiler, cached):
    source = HERE.parent / 'round15/bundle02/frozen_solver/masked_repair.cpp'
    code = source.read_text(encoding='utf-8')
    pieces = [
        ('long long calls = 0;', '''long long calls = 0;
    bool physical = false;
    int* trace = nullptr;
    long long slot_probes = 0, feasible_probes = 0, steps = 0;'''),
        ('Suggestion choose_slot(', (HERE / 'fixed_departure.inc').read_text(encoding='utf-8') + '\nSuggestion choose_slot('),
        ('if (mass > e.p[6] + eps) continue;', '''if (mass > e.p[6] + eps) continue;
        FixedDeparture proxy;
        if (e.physical) proxy.prepare(e, route);'''),
        ('double h = heat[101*a+i] + heat[101*i+b] - heat[101*a+b];', '''double h = e.physical ? proxy.gain(e, i, pos, a, b, detour)
                                  : heat[101*a+i] + heat[101*i+b] - heat[101*a+b];'''),
        ('return value-values[s.route];', '''++e.slot_probes;
        if (std::isfinite(value)) ++e.feasible_probes;
        return value-values[s.route];'''),
        ('if (best.route == int(routes.size())) {', '''if (e.trace) {
        e.trace[3 * e.steps] = i;
        e.trace[3 * e.steps + 1] = best.route;
        e.trace[3 * e.steps + 2] = best.pos;
        ++e.steps;
    }
    if (best.route == int(routes.size())) {'''),
    ]
    for baseline, replacement in pieces:
        if code.count(baseline) != 1:
            raise ValueError(f'Expected one frozen native anchor: {baseline}')
        code = code.replace(baseline, replacement)
    if cached:
        code = code.replace('struct Economy {', 'struct FixedDeparture;\nstruct Economy {')
        code = code.replace('bool physical = false;', 'bool physical = false;\n    std::vector<FixedDeparture>* cache = nullptr;')
        code = code.replace('std::vector<double> completion, wait{0.}, mass{0.}, mass_wait{0.};',
                            'Route cached_route;\n    std::vector<double> completion, wait, mass, mass_wait;')
        code = code.replace('departure = e.node(0, 5);', '''cached_route = route;
        completion.clear();
        wait.assign(1, 0.);
        mass.assign(1, 0.);
        mass_wait.assign(1, 0.);
        departure = e.node(0, 5);''')
        code = code.replace('FixedDeparture proxy;\n        if (e.physical) proxy.prepare(e, route);',
                            '''FixedDeparture* proxy = nullptr;
        if (e.physical) {
            proxy = &(*e.cache)[r];
            if (proxy->cached_route != route) proxy->prepare(e, route);
        }''')
        code = code.replace('e.physical ? proxy.gain(', 'e.physical ? proxy->gain(')
        code = code.replace('Solution rebuilt;\n    std::vector<double> values;', '''Solution rebuilt;
    std::vector<FixedDeparture> prefix_cache(e.physical ? customers : 0);
    e.cache = &prefix_cache;
    std::vector<double> values;''')
    cpp = output / 'rebuild.cpp'
    cpp.write_text(code + '\n' + (HERE / 'rebuild_exports.inc').read_text(encoding='utf-8'), encoding='utf-8')
    library = compile_library(cpp, output / 'rebuild.dll', compiler)
    library.rebuild_probe.argtypes = [F64, F64, F64, F64, I32, I32, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, I32, I32, I64]
    library.rebuild_probe.restype = ctypes.c_double
    library.proxy_probe.argtypes = [F64, F64, F64, I32, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    library.proxy_probe.restype = ctypes.c_double
    return library


def verify_proxy(library, arrays):
    contexts = {row['context_id']: row for row in jsonl(ROUND33 / 'collect_data01/contexts.jsonl')}
    count, maximum = 0, 0.0
    for record in jsonl(ROUND33 / 'labels01/labels.jsonl'):
        context = contexts[record['context_id']]
        routes = [np.asarray(route, dtype=np.int32) for route in context['partial_routes']]
        for slot in record['slots']:
            route = routes[slot['route_index']]
            value = library.proxy_probe(*arrays[record['case']], route, len(route), record['customer'], slot['position'])
            maximum = max(maximum, abs(value - slot['physical_gain_U']))
            count += 1
    if count != 25582 or maximum > EPS:
        raise ValueError(f'C++ economic priority differs from audited Python feature: {count}, {maximum}')
    return dict(slots=count, max_error_U=maximum)


def aggregate(rows):
    days = sorted({r['case'] for r in rows})
    by_day = {}
    counts = {}
    for method in METHODS:
        by_day[method] = {day: fmean(r['methods'][method]['U'] for r in rows if r['case'] == day) for day in days}
        counts[method] = {key: fmean(r['methods'][method][key] for r in rows)
                          for key in ('wall_s', 'route_calls', 'slot_probes', 'feasible_probes', 'parent_kept_U')}
    contrasts = {rule: {day: by_day['physical'][day] - by_day[rule][day] for day in days} for rule in METHODS[:-1]}
    result = {rule: dict(mean_U=fmean(values.values()), wins=sum(v > EPS for v in values.values()),
                         losses=sum(v < -EPS for v in values.values()), by_day=values,
                         changed_routes=sum(r['methods']['physical']['routes'] != r['methods'][rule]['routes'] for r in rows),
                         changed_trace=sum(r['methods']['physical']['trace'] != r['methods'][rule]['trace'] for r in rows))
              for rule, values in contrasts.items()}
    return dict(count=len(rows), physical_minus=result, mean_costs=counts,
                gate=all(row['mean_U'] > EPS for row in result.values()))


def main(output, compiler, cpu, cached=False):
    process = psutil.Process()
    process.cpu_affinity([cpu])
    source = ROUND33 / 'collect_data01'
    manifest = read(source / 'manifest.json')['pools']
    trajectories = read(source / 'native.json')['trajectories']
    if len(trajectories) != 80 or read(source / 'summary.json')['status'] != 'COMPLETE':
        raise ValueError('Expected the 80 audited frozen reconstructions')
    arrays = {case: tuple(np.ascontiguousarray(item[k], dtype=np.float64) for k in ('nodes', 'distance', 'params'))
              for case, item in read(source / 'inputs.json').items()}
    distance = {case: np.ascontiguousarray(-item[1]) for case, item in arrays.items()}
    tasks = {case: FreightDevTask(case) for case in arrays}
    output.mkdir(parents=True, exist_ok=False)
    begin = perf_counter()
    library = build(output, compiler, cached)
    compile_s = perf_counter() - begin
    parity = verify_proxy(library, arrays)
    rows, max_route_error = [], 0.0
    with np.load(ROUND33 / 'heat_bank01/heatmaps.npz', allow_pickle=False) as maps:
        for index, trajectory in enumerate(trajectories):
            pool_id, mode = trajectory['pool_id'], trajectory['mode']
            pool = manifest[pool_id]
            case, task = pool['case'], tasks[pool['case']]
            parent = pack(pool['parent_routes'])
            expected = task.evaluate(pool['parent_routes'], audit=True)['net_benefit_U']
            if abs(expected - pool['parent_U']) > EPS:
                raise ValueError(f'Frozen parent differs at {pool_id}')
            mask = np.asarray(trajectory['contexts'][0]['removed_order'], dtype=np.int32)
            heat = np.ascontiguousarray(maps[pool_id])
            order = np.random.default_rng([72358, index]).permutation(METHODS)
            outcomes = {}
            for method in order:
                answer = np.full(201, -1, dtype=np.int32)
                trace = np.full(len(mask) * 3, -1, dtype=np.int32)
                stats = np.zeros(4, dtype=np.int64)
                started = perf_counter()
                score = library.rebuild_probe(*arrays[case], heat if method == 'heat' else distance[case],
                                              parent, mask, len(mask), mode == 'regret', method == 'physical',
                                              answer, trace, stats)
                elapsed = perf_counter() - started
                routes = unpack(answer)
                value = task.evaluate(routes, audit=True)['net_benefit_U']
                max_route_error = max(max_route_error, abs(value - score))
                if max_route_error > EPS or stats[3] != len(mask):
                    raise ValueError(f'Incomplete or inconsistent native rebuild: {pool_id}, {mode}, {method}')
                if method == 'distance' and routes != trajectory['reconstructed_routes']:
                    raise ValueError(f'Native distance replay changed from acquisition: {pool_id}, {mode}')
                outcomes[method] = dict(U=value, routes=routes, trace=trace.reshape(-1, 3).tolist(),
                    wall_s=elapsed, route_calls=int(stats[0]), slot_probes=int(stats[1]), feasible_probes=int(stats[2]),
                    parent_kept_U=max(value, expected), parent_preserved=value >= expected - EPS)
            rows.append(dict(pool_id=pool_id, case=case, phase_s=pool['cutoff_s'], mode=mode,
                             parent_U=expected, mask=mask.tolist(), arm_order=order.tolist(), methods=outcomes))
    report = aggregate(rows)
    report.update(status='COMPLETE', compile_s=compile_s, cpu=cpu, cached=cached, proxy_parity=parity,
                  distance_reproduction=len(rows), independent_rebuilds=len(rows)*len(METHODS),
                  max_route_error_U=max_route_error, wall_s=perf_counter()-begin,
                  by_stage={f'{phase}_{mode}': aggregate([r for r in rows if (r['phase_s'], r['mode']) == (phase, mode)])
                            for phase in (10, 45) for mode in ('greedy', 'regret')},
                  parent_preserved={key: sum(r['methods'][key]['parent_preserved'] for r in rows) for key in METHODS})
    write(output / 'reconstructions.json', rows)
    write(output / 'summary.json', report)
    print(json.dumps({k: {n: v[n] for n in ('mean_U', 'wins', 'losses')} for k, v in report['physical_minus'].items()}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--cpu', type=int, required=True)
    parser.add_argument('--cached', action='store_true')
    args = parser.parse_args()
    main(args.output.resolve(), args.compiler, args.cpu, args.cached)
