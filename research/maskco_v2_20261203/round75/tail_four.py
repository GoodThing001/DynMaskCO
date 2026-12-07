"""Compare a factored four-route economic frontier against paired and triple tails."""

import argparse
from itertools import product
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2 / 'round66'))
from tail_cycles import K, TOP, arc_values, core, new_exact, np, pack, proposals, read, rotations, shortlist, top_cycles, write
from numba import njit

INTERMEDIATES = 4
EPS = 1e-6
SEEDS = (72318, 72319, 72320)


@njit
def keep_path(scores, candidates, middle, weight, route):
    if weight <= scores[-1]:
        return
    end = len(scores) - 1
    for index in range(len(scores)):
        incumbent = candidates[index]
        if incumbent >= 0 and route[incumbent] == route[middle]:
            if scores[index] >= weight:
                return
            end = index
            break
    position = end
    while position > 0 and weight > scores[position-1]:
        scores[position] = scores[position-1]
        candidates[position] = candidates[position-1]
        position -= 1
    scores[position] = weight
    candidates[position] = middle


@njit
def adjacency(values):
    size = len(values)
    outgoing = np.empty((size, size), dtype=np.int32)
    incoming = np.empty_like(outgoing)
    out_count = np.zeros(size, dtype=np.int32)
    in_count = np.zeros(size, dtype=np.int32)
    for origin in range(size):
        for target in range(size):
            if np.isfinite(values[origin, target]):
                outgoing[origin, out_count[origin]] = target
                incoming[target, in_count[target]] = origin
                out_count[origin] += 1
                in_count[target] += 1
    return outgoing, incoming, out_count, in_count


@njit
def top_four(route, values):
    size = len(route)
    outgoing, incoming, out_count, in_count = adjacency(values)
    forward_score = np.empty((size, INTERMEDIATES))
    reverse_score = np.empty_like(forward_score)
    forward_middle = np.empty((size, INTERMEDIATES), dtype=np.int32)
    reverse_middle = np.empty_like(forward_middle)
    best = np.full(TOP, -np.inf)
    indices = np.full((TOP, 4), -1, dtype=np.int32)
    combinations = 0
    for a in range(size):
        forward_score.fill(-np.inf)
        reverse_score.fill(-np.inf)
        forward_middle.fill(-1)
        reverse_middle.fill(-1)
        first_route = route[a]
        for i in range(out_count[a]):
            b = outgoing[a, i]
            if route[b] <= first_route:
                continue
            for j in range(out_count[b]):
                c = outgoing[b, j]
                if route[c] > first_route:
                    weight = values[a, b] + values[b, c]
                    keep_path(forward_score[c], forward_middle[c], b, weight, route)
        for i in range(in_count[a]):
            d = incoming[a, i]
            if route[d] <= first_route:
                continue
            for j in range(in_count[d]):
                c = incoming[d, j]
                if route[c] > first_route:
                    weight = values[c, d] + values[d, a]
                    keep_path(reverse_score[c], reverse_middle[c], d, weight, route)
        for c in range(a+1, size):
            for i in range(INTERMEDIATES):
                b = forward_middle[c, i]
                if b < 0:
                    break
                for j in range(INTERMEDIATES):
                    d = reverse_middle[c, j]
                    if d < 0:
                        break
                    if route[b] == route[d]:
                        continue
                    combinations += 1
                    score = forward_score[c, i] + reverse_score[c, j]
                    if score <= best[-1]:
                        continue
                    position = TOP-1
                    while position > 0 and score > best[position-1]:
                        best[position] = best[position-1]
                        indices[position] = indices[position-1]
                        position -= 1
                    best[position] = score
                    indices[position, 0], indices[position, 1], indices[position, 2], indices[position, 3] = a, b, c, d
    return best, indices, combinations


def verify_induced_graph(route, values):
    linked = np.isfinite(values)
    degree = linked.sum(axis=0) + linked.sum(axis=1)
    by_route = [sorted(np.flatnonzero(route == r), key=lambda i: (-degree[i], i))[:2] for r in np.unique(route)]
    families = sorted(by_route, key=lambda cuts: (-degree[cuts[0]], cuts[0]))[:18]
    selected = sorted(i for family in families for i in family)
    sub_route = route[selected]
    sub = values[np.ix_(selected, selected)]
    best, indices, count = top_four(sub_route, sub)
    expected, exhaustive = [], []
    for a, c in product(range(len(selected)), repeat=2):
        if sub_route[c] <= sub_route[a]:
            continue
        allowed = [m for m in range(len(selected)) if sub_route[m] > sub_route[a] and sub_route[m] != sub_route[c]]
        forward = [(float(sub[a,b]+sub[b,c]), b) for b in allowed if np.isfinite(sub[a,b]+sub[b,c])]
        reverse = [(float(sub[c,d]+sub[d,a]), d) for d in allowed if np.isfinite(sub[c,d]+sub[d,a])]
        for (x,b), (y,d) in product(forward, reverse):
            if sub_route[b] != sub_route[d]:
                exhaustive.append(x+y)

        def retained(paths):
            by_route = {}
            for score, middle in sorted(paths, key=lambda item: (-item[0], item[1])):
                by_route.setdefault(sub_route[middle], (score, middle))
            return list(by_route.values())[:INTERMEDIATES]

        for (x,b), (y,d) in product(retained(forward), retained(reverse)):
            if sub_route[b] != sub_route[d]:
                expected.append(x+y)
    finite = np.isfinite(best)
    if count != len(expected) or not np.allclose(best[finite], sorted(expected, reverse=True)[:TOP], atol=EPS, rtol=0.):
        raise ValueError('Factored restricted weights differ from the independent small-graph calculation')
    if exhaustive and abs(max(exhaustive)-best[0]) > EPS:
        raise ValueError('The checked graph differs under direct maximum four-cycle enumeration')
    if len({tuple(x) for x in indices[finite]}) != finite.sum():
        raise ValueError('Repeated four-cycle survived canonicalization')
    return dict(cut_states=len(selected), all_feasible_cycles=len(exhaustive), restricted_feasible_cycles=count,
                maximum_local_gain_U=max(exhaustive) if exhaustive else None)


def checked_rotations(task, routes, route, cuts, offsets, edges, values, indices):
    references = [task.route(r).net_benefit for r in routes]
    for score, vertices in zip(values, indices):
        if not np.isfinite(score):
            break
        rs = [int(route[i]) for i in vertices]
        ks = [int(cuts[v]-offsets[r]) for r, v in zip(rs, vertices)]
        if len(set(rs)) != 4 or rs[0] != min(rs):
            raise ValueError('Four cyclic route identities are invalid')
        changed = list(routes)
        total = 0.
        for i in range(4):
            j = (i+1) % 4
            changed[rs[i]] = routes[rs[i]][:ks[i]] + routes[rs[j]][ks[j]:]
            observed = task.route(changed[rs[i]])
            gain = observed.net_benefit - references[rs[i]]
            if not observed.feasible or abs(gain-edges[vertices[i],vertices[j]]) > EPS:
                raise ValueError('Reconstructed donor tail or head violates its arc audit')
            total += gain
        if abs(total-score) > EPS:
            raise ValueError('Four audited route values disagree with their economic bound')
        yield tuple(node for r in changed for node in r), dict(cut=list(zip(rs, ks)), economic_gain=float(score))


def read_parent(panel, source, case, seed):
    receipt = read(source / f'{case}_{seed}' / 'cycle.json')
    task, initial, _ = panel.task(case, 500)
    if (receipt['case'], receipt['N'], receipt['seed'], receipt['mode'], receipt['seconds']) != (case, 500, seed, 'cycle', 60.):
        raise ValueError('Wrong scheduled source endpoint')
    initial_source = tuple(map(tuple, receipt['initial_routes']))
    if receipt['identity'] != task.identity() or initial_source != initial or not 0 <= receipt['selected_s'] <= 60.:
        raise ValueError('Source instance, common initializer or selected clock differs')
    return task, tuple(map(tuple, receipt['routes'])), receipt['U']


def assess_parent(task, routes, parent_U, check_subgraph):
    true = task.evaluate(routes, audit=True)
    if not true['independently_audited'] or abs(true['net_benefit_U']-parent_U) > EPS:
        raise ValueError('Stored terminal differs from independently audited parent')
    graph_start = perf_counter()
    args = pack(task, routes)
    route, cuts, edges = arc_values(*args)
    graph_s = perf_counter() - graph_start
    started = perf_counter()
    triples, triplets, n_triple, arc_count = top_cycles(route, edges)
    triple_rank_s = perf_counter() - started
    started = perf_counter()
    quads, quadruplets, n_quad = top_four(route, edges)
    quad_rank_s = perf_counter() - started
    exact = new_exact()
    unedited = tuple(node for r in routes for node in r)
    split = exact(task, unedited)
    if split['strict_U'] < parent_U - EPS:
        raise ValueError('Unedited exact Split lost the archived feasible partition')
    reference = split['strict_U']
    shared = {}
    pair_stream = ((order, None) for order in proposals(task, routes, 'tail_economic'))
    triple_stream = rotations(routes, route, cuts, args[4], triples, triplets)
    quad_stream = checked_rotations(task, routes, route, cuts, args[4], edges, quads, quadruplets)
    arms = {name: shortlist(task, parent_U, routes, stream, unedited, reference, exact, shared)
            for name, stream in [('pair', pair_stream), ('triple', triple_stream), ('quad', quad_stream)]}
    delta = arms['quad']['gain_U'] - max(arms['pair']['gain_U'], arms['triple']['gain_U'])
    return dict(parent_U=parent_U, reference_U=reference, feasible_arcs=int(arc_count),
                feasible_triples=int(n_triple), restricted_feasible_quads=int(n_quad),
                graph_s=graph_s, triple_rank_s=triple_rank_s, quad_rank_s=quad_rank_s, quad_frontier_s=graph_s+quad_rank_s,
                independent_audits=2+len(shared), max_audit_error_U=max([split['audit_error_U'], *(r['audit_error_U'] for r in shared.values())]),
                graph_check=verify_induced_graph(route, edges) if check_subgraph else None,
                delta_U=delta, complement_U=max(0., delta), arms=arms)


def run(source, output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    if read(source / 'complete.json')['endpoints'] != 18:
        raise ValueError('Expected the completed round68 matrix')
    cases = sorted({case for case, size, _ in core.schedule() if size == 500})
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    panel = core.ExposedP10()
    task, routes, _ = read_parent(panel, source, cases[0], SEEDS[0])
    with core.operation_scope(task):
        warm = perf_counter()
        args = pack(task, routes)
        route, _, edges = arc_values(*args)
        top_four(route, edges)
        top_cycles(route, edges)
        next(proposals(task, routes, 'tail_economic'), None)
        warm_s = perf_counter() - warm
    rows, mother = [], {}
    for case in cases:
        group = []
        for seed in SEEDS:
            task, routes, parent_U = read_parent(panel, source, case, seed)
            with core.operation_scope(task):
                row = assess_parent(task, routes, parent_U, check_subgraph=(case == cases[0] and seed == SEEDS[0]))
            row.update(case=case, seed=seed)
            write(output / f'{case}_{seed}.json', row)
            group.append(row)
        mother[case] = dict(delta_U=fmean(r['delta_U'] for r in group), complement_U=fmean(r['complement_U'] for r in group))
        rows.extend(group)
    value = fmean(r['complement_U'] for r in mother.values())
    mothers_positive = sum(r['complement_U'] > EPS for r in mother.values())
    frontier_s = median(r['quad_frontier_s'] for r in rows)
    exactly_K = sum(all(arm['calls'] == K for arm in r['arms'].values()) for r in rows)
    summary = dict(status='COMPLETE', gate=mothers_positive >= 2 and value >= 1. and frontier_s <= .20 and exactly_K == len(rows),
                   parents=len(rows), cpu=cpu, K=K, complete_budget_parents=exactly_K, intermediates=INTERMEDIATES, top=TOP,
                   wall_s=perf_counter()-started, warm_s=warm_s, median_quad_frontier_s=frontier_s,
                   mother=mother, complement_U=value, delta_U=fmean(r['delta_U'] for r in mother.values()),
                   positive_mothers=mothers_positive, independent_audits=sum(r['independent_audits'] for r in rows),
                   max_audit_error_U=max(r['max_audit_error_U'] for r in rows),
                   memory_peak_bytes=core.psutil.Process().memory_info().peak_wset,
                   graph_check=rows[0]['graph_check'])
    write(output / 'summary.json', summary)
    print(summary, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, choices=(3,), default=3)
    args = parser.parse_args()
    run(args.source, args.output, args.cpu)
