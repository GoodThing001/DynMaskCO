"""Price all directed cyclic block seams with incremental wait-aware cross-segments."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'round111'))
from cyclic_matching import (EPS, block_values, compress_edges, core, cyclic_family, dp_edges,
                             matching_pairs, new_exact, njit, np, pack, pack_variants,
                             registered_states)
from boundary_dp import _route_value


@njit
def append_customer(node, previous, raw, distance, mass, mass_time, latest, wait, nodes, roads, params):
    arc = roads[previous, node]
    start = raw + arc / params[0]
    finish = start + nodes[node, 6]
    demand = nodes[node, 3]
    return (finish, distance + arc, mass + demand, mass_time + demand * finish,
            min(latest, nodes[node, 5] - start), max(wait, nodes[node, 4] - start))


@njit
def price_prefix(current, last, count, levels, masses, weighted_levels, nodes, roads, params):
    raw, distance, mass, mass_time, latest, wait = current
    returning = roads[last, 0]
    return_prefix = raw + returning / params[0]
    departure = min(latest, nodes[0, 5] - return_prefix)
    hold = max(0., wait - departure)
    if (departure < nodes[0, 4] - 1e-7 or return_prefix + max(departure, wait) > nodes[0, 5] + 1e-7
            or 1. - params[1] * (raw + hold) < params[2] - 1e-7):
        return -np.inf
    low, high = 0, count
    while low < high:
        mid = (low + high) // 2
        if levels[mid] <= departure:
            low = mid + 1
        else:
            high = mid
    waiting_mass = mass - masses[low]
    weighted_wait = weighted_levels[count] - weighted_levels[low] - departure * waiting_mass
    revenue = params[3] * (mass - params[1] * (mass_time + weighted_wait))
    return revenue - params[4] * (distance + returning) - params[5] * (return_prefix + hold)


@njit
def left_suffix_states(nodes, roads, params, order, a, b, states, levels, masses, weighted_levels, valid):
    for k in range(b - a):
        previous = 0
        current = (0., 0., 0., 0., nodes[0, 5], -np.inf)
        masses[k, 0] = weighted_levels[k, 0] = 0.
        valid[k] = False
        for u in range(a + k, b):
            node = order[u]
            current = append_customer(node, previous, *current, nodes, roads, params)
            raw, _, mass, _, latest, wait = current
            if (mass > params[6] + 1e-7 or latest < nodes[0, 4] - 1e-7
                    or raw - nodes[node, 6] + wait > nodes[node, 5] + 1e-7):
                break
            pos = u - (a + k)
            levels[k, pos] = wait
            masses[k, pos + 1] = mass
            weighted_levels[k, pos + 1] = weighted_levels[k, pos] + nodes[node, 3] * wait
            previous = node
        else:
            for col in range(6):
                states[k, col] = current[col]
            valid[k] = True


@njit
def fused_edges(nodes, roads, params, order, offsets, refs, starts, prefix, suffix, solo_gain,
                wait_bounds=None):
    blocks = len(starts) - 1
    longest = np.max(np.diff(offsets))
    levels = np.empty((longest, 2 * longest))
    masses = np.empty((longest, 2 * longest + 1))
    weighted = np.empty_like(masses)
    states = np.empty((longest, 6))
    valid = np.empty(longest, dtype=np.bool_)
    raw_gain = np.full((blocks, blocks), -np.inf)
    chosen = np.zeros((blocks, blocks, 2), dtype=np.int32)
    hard = np.zeros((len(nodes), len(nodes)), dtype=np.int8)
    hard[:, :] = -1
    edge = np.empty(2, dtype=np.int32)
    visited, crossing = 0, 0
    for left in range(blocks):
        if wait_bounds is not None:
            for right in range(blocks):
                raw_gain[left, right] = solo_gain[left] + solo_gain[right]
        for i in range(starts[left], starts[left + 1]):
            a, b = offsets[i], offsets[i + 1]
            left_size = b - a
            tail = order[b - 1]
            left_suffix_states(nodes, roads, params, order, a, b, states, levels, masses, weighted, valid)
            for right in range(blocks):
                if left == right:
                    continue
                for j in range(starts[right], starts[right + 1]):
                    c, d = offsets[j], offsets[j + 1]
                    head = order[c]
                    best = prefix[i, left_size] + prefix[j, d - c]
                    if wait_bounds is not None:
                        saved = roads[tail, 0] + roads[0, head] - roads[tail, head]
                        delay = (roads[0, tail] + roads[tail, head] - roads[0, head]) / params[0] + nodes[tail, 6]
                        optimistic = ((params[4] + params[5] / params[0]) * saved
                                      + params[5] * min(wait_bounds[i, 0], wait_bounds[j, 1])
                                      - params[3] * params[1] * nodes[head, 3] * delay)
                        if best - refs[i] - refs[j] + max(0., optimistic) < raw_gain[left, right] - 1e-6:
                            continue
                    if hard[tail, head] < 0:
                        edge[0], edge[1] = tail, head
                        hard[tail, head] = np.isfinite(_route_value(nodes, roads, params, edge, 2))
                    if hard[tail, head]:
                        visited += 1
                        for k in range(left_size - 1, -1, -1):
                            if not valid[k]:
                                break
                            raw, distance, mass, mass_time, latest, wait = states[k]
                            current = (raw, distance, mass, mass_time, latest, wait)
                            previous = tail
                            base = left_size - k
                            first_feasible = False
                            for l in range(c, d):
                                node = order[l]
                                current = append_customer(node, previous, *current, nodes, roads, params)
                                raw, _, mass, _, latest, wait = current
                                if (mass > params[6] + 1e-7 or latest < nodes[0, 4] - 1e-7
                                        or raw - nodes[node, 6] + wait > nodes[node, 5] + 1e-7):
                                    break
                                pos = base + l - c
                                levels[k, pos] = wait
                                masses[k, pos + 1] = mass
                                weighted[k, pos + 1] = weighted[k, pos] + nodes[node, 3] * wait
                                price = price_prefix(current, node, pos + 1, levels[k], masses[k], weighted[k],
                                                     nodes, roads, params)
                                crossing += 1
                                if not np.isfinite(price):
                                    break
                                first_feasible = True
                                candidate = prefix[i, k] + price + suffix[j, l - c + 1]
                                if candidate > best + 1e-7:
                                    best = candidate
                                previous = node
                            if not first_feasible:
                                break
                    gain = max(0., best - refs[i] - refs[j])
                    if gain > raw_gain[left, right]:
                        raw_gain[left, right] = gain
                        chosen[left, right, 0] = i
                        chosen[left, right, 1] = j
    for a in range(blocks):
        raw_gain[a, a] = 0.
        for b in range(blocks):
            if a != b:
                raw_gain[a, b] -= solo_gain[a] + solo_gain[b]
    return raw_gain, chosen, visited, crossing


def price_graph(args, families, method):
    nodes, roads, params, _, _, refs = args
    order, offsets, reference, starts = pack_variants(families, refs)
    prefix, suffix, _ = block_values(nodes, roads, params, order, offsets)
    solo = prefix[np.arange(len(reference)), np.diff(offsets)] - reference
    best = np.asarray([a + np.argmax(solo[a:b]) for a, b in zip(starts, starts[1:])])
    solo_gain = solo[best]
    if method == 'incremental':
        gain, chosen, feasible, crossings = fused_edges(nodes, roads, params, order, offsets, reference,
                                                        starts, prefix, suffix, solo_gain)
    else:
        dense, _, feasible, crossings = dp_edges(nodes, roads, params, order, offsets, reference)
        gain, chosen = compress_edges(dense, starts, solo_gain)
    return gain, chosen, best, solo_gain, feasible, crossings


def proposal(families, graph):
    gain, chosen, best, solo, _, _ = graph
    pairs, value, _ = matching_pairs(gain)
    used = set()
    pieces = {}
    for a, b in pairs:
        pieces[min(a, b)] = tuple(map(int, chosen[a, b]))
        used.update((a, b))
    pieces.update((i, (j,)) for i, j in enumerate(best) if i not in used)
    flat = [v[0] for family in families for v in family]
    solution = tuple(node for i in sorted(pieces) for j in pieces[i] for node in flat[j])
    return solution, float(np.sum(solo)) + value


def validate_parent(donor, index, repeats):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    state = donor['state']
    routes = tuple(map(tuple, state['routes']))
    audited = task.evaluate(routes, audit=True)
    if (task.identity() != donor['identity'] or not audited['independently_audited']
            or abs(audited['net_benefit_U'] - state['U']) > EPS):
        raise ValueError('Stored parent differs from the strict original task')
    families = tuple(cyclic_family(r) for r in routes)
    with core.operation_scope(task):
        args = pack(task, routes)
        prices, final, timings = {}, {}, dict(dense=[], incremental=[])
        for repeat in range(repeats):
            order = ('dense', 'incremental') if (repeat + index) % 2 == 0 else ('incremental', 'dense')
            for method in order:
                t = perf_counter()
                prices[method] = price_graph(args, families, method)
                final[method] = proposal(families, prices[method])
                timings[method].append(perf_counter() - t)
        error = float(np.max(np.abs(prices['dense'][0] - prices['incremental'][0]), initial=0.))
        exact = new_exact()
        realized, independent_error = {}, {}
        for method, (sequence, certificate) in final.items():
            outcome = exact(task, sequence)
            realized[method] = outcome['strict_U'] - state['U']
            independent_error[method] = outcome['audit_error_U']
            if realized[method] < certificate - EPS:
                raise ValueError('Orientation matching does not provide a valid economic certificate')
        cert_error = abs(final['dense'][1] - final['incremental'][1])
        if error > EPS or cert_error > EPS or abs(realized['dense'] - realized['incremental']) > EPS:
            raise ValueError(f"Equivalence failure {donor['case']}: {error}, {cert_error}, {realized}")
    return dict(source=donor['source'], case=donor['case'], seed=donor['seed'], donor=donor['history_file'],
                graph_error_U=error, certificate_error_U=cert_error, gain_U=realized,
                independent_error_U=independent_error,
                variants=sum(map(len, families)), times_s={m: median(t) for m, t in timings.items()},
                visits={m: prices[m][4:] for m in prices}, audits=3)


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, t_cpu = perf_counter(), process_time()
    donors = list(registered_states())
    if smoke:
        donors = [next(d for d in donors if d['source'] == s) for s in ('VRPPDL', 'GH', 'XTW')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(cpu=cpu, smoke=smoke, parents=[d['history_file'] for d in donors]))
    warm = perf_counter()
    validate_parent(donors[0], 0, 1)
    warm_s = perf_counter() - warm
    rows = []
    for i, donor in enumerate(donors):
        row = validate_parent(donor, i, 1 if smoke else 3)
        core.write(output / f"{row['source']}_{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['source'], row['case'], row['seed'], row['times_s'], row['graph_error_U'], flush=True)
    stats = {}
    for source in ('GH', 'XTW', 'VRPPDL'):
        group = [r for r in rows if r['source'] == source]
        means = {m: fmean(r['times_s'][m] for r in group) for m in ('dense', 'incremental')}
        stats[source] = dict(states=len(group), mean_s=means, saving=1 - means['incremental'] / means['dense'],
                             max_error_U=max(r['graph_error_U'] for r in group))
    result = dict(status='COMPLETE', gate=all(stats[s]['saving'] >= .30 for s in ('GH', 'XTW')),
                  cpu=cpu, warm_s=warm_s, wall_s=perf_counter() - t, cpu_s=process_time() - t_cpu,
                  audits=sum(r['audits'] for r in rows), stats=stats)
    core.write(output / 'summary.json', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    run(args.output, args.cpu, args.smoke)
