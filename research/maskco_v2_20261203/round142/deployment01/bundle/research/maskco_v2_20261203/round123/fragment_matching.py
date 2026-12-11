"""Combine short pieces of incumbent routes using the exact screened cyclic graph."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round118', 'round107')]
from economic_screen import price
from fused_seams import (EPS, _route_value, core, cyclic_family, new_exact, njit, np, pack,
                         proposal, registered_states)
from paid_switch import donor_rows, panel_for

MODES = ('intact', 'midpoint', 'split_cost', 'bridge')


@njit
def proposed_cuts(nodes, road, params, order, offsets, refs):
    result = np.zeros((len(refs), 3), dtype=np.int32)
    single = np.zeros(len(nodes))
    pair = np.empty(2, dtype=np.int32)
    for i in range(1, len(single)):
        pair[0] = i
        single[i] = _route_value(nodes, road, params, pair, 1)
    for i in range(len(refs)):
        lo, hi = offsets[i], offsets[i + 1]
        if hi - lo <= 1:
            continue
        result[i, 0] = (hi - lo) // 2
        best_cost, best_bridge = -np.inf, -np.inf
        for cut in range(lo + 1, hi):
            loss = refs[i] - _route_value(nodes, road, params, order[lo:cut], cut - lo)
            loss -= _route_value(nodes, road, params, order[cut:hi], hi - cut)
            if -loss > best_cost:
                best_cost = -loss
                result[i, 1] = cut - lo
            outbound, inbound = 0., 0.
            x, y = order[cut - 1], order[cut]
            for j in range(len(refs)):
                if i == j:
                    continue
                head, tail = order[offsets[j]], order[offsets[j + 1] - 1]
                pair[0], pair[1] = x, head
                outbound = max(outbound, _route_value(nodes, road, params, pair, 2) - single[x] - single[head])
                pair[0], pair[1] = tail, y
                inbound = max(inbound, _route_value(nodes, road, params, pair, 2) - single[tail] - single[y])
            score = outbound + inbound - loss
            if score > best_bridge:
                best_bridge = score
                result[i, 2] = cut - lo
    return result


def fragmentation(routes, cuts):
    return tuple(piece for r, cut in zip(routes, cuts) for piece in (r[:cut], r[cut:]) if piece)


def graph_offer(task, blocks, parent_u):
    args = pack(task, blocks)
    families = tuple(cyclic_family(r) for r in blocks)
    graph = price(args, families, 'economic_screen')
    giant, lower_bound = proposal(families, graph)
    adjusted_bound = float(np.sum(args[-1])) + lower_bound - parent_u
    if adjusted_bound < -EPS:
        raise ValueError('Graph fails to preserve the feasible original route regrouping')
    return giant, adjusted_bound, sum(map(len, families))


def candidate(task, blocks, parent_u, evaluate):
    t = perf_counter()
    giant, adjusted_bound, variants = graph_offer(task, blocks, parent_u)
    built = perf_counter()
    outcome = evaluate(task, giant)
    gain = outcome['strict_U'] - parent_u
    if gain + EPS < adjusted_bound:
        raise ValueError('Strict full Split fell below the fragmented graph certificate')
    return dict(gain_U=gain, certificate_U=adjusted_bound, graph_s=built - t,
                split_s=perf_counter()-built, blocks=len(blocks),
                variants=variants, original_error_U=outcome['audit_error_U'],
                giant=giant, routes=outcome['routes'])


def bank():
    yield from (dict(d, bank='switch', panel=panel_for(d['source']), size=500)
                for d in donor_rows(ROOT / 'round102/actual01'))
    yield from (dict(d, bank='terminal', donor=d['history_file']) for d in registered_states())


def evaluate_parent(donor, index):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    original = donor['state']
    routes = tuple(map(tuple, original['routes']))
    checked = task.evaluate(routes, audit=True)
    if (task.identity() != donor['identity'] or not checked['independently_audited']
            or abs(checked['net_benefit_U'] - original['U']) > EPS):
        raise ValueError('Archived route parent does not independently reprice')
    with core.operation_scope(task):
        t = perf_counter()
        cuts = proposed_cuts(*pack(task, routes))
        cutoff_s = perf_counter() - t
        evaluate = new_exact()
        scores = {}
        for mode in np.random.default_rng([72553, index]).permutation(MODES).tolist():
            blocks = routes if mode == 'intact' else fragmentation(routes, cuts[:, MODES.index(mode) - 1])
            scores[mode] = candidate(task, blocks, original['U'], evaluate)
    return dict(bank=donor['bank'], source=donor['source'], case=donor['case'], seed=donor['seed'],
                donor=donor['donor'], scoring_s=cutoff_s, cut_list=cuts.tolist(), arms=scores, audits=5)


def summarize(rows):
    output = {}
    for panel in ('switch', 'terminal'):
        output[panel] = {}
        for source in ('GH', 'XTW', 'VRPPDL'):
            group = [r for r in rows if r['bank'] == panel and r['source'] == source]
            if not group:
                continue
            mothers = {}
            for name in sorted({r['case'] for r in group}):
                local = [r for r in group if r['case'] == name]
                mothers[name] = {m: fmean(r['arms'][m]['gain_U'] for r in local) for m in MODES}
                mothers[name]['oracle'] = fmean(max(r['arms'][m]['gain_U'] for m in MODES[1:]) for r in local)
            means = {m: fmean(x[m] for x in mothers.values()) for m in (*MODES, 'oracle')}
            best = max(MODES[1:], key=means.__getitem__)
            output[panel][source] = dict(mothers=mothers, means_U=means, best_cut=best,
                incremental_U={m: means[m]-means['intact'] for m in MODES[1:]},
                improved={m: sum(x[m]>x['intact']+EPS for x in mothers.values()) for m in MODES[1:]},
                hindsight_U=means['oracle']-means[best],
                graph_ms={m: 1e3*fmean(r['arms'][m]['graph_s'] for r in group) for m in MODES},
                all_cut_rules_ms=1e3*fmean(r['scoring_s'] for r in group))
    return output


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, t_cpu = perf_counter(), process_time()
    archive = list(bank())
    if smoke:
        archive = [next(d for d in archive if d['source'] == s) for s in ('GH', 'XTW', 'VRPPDL')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(cpu=cpu, smoke=smoke, arms=MODES, parents=[d['donor'] for d in archive]))
    warm = perf_counter()
    evaluate_parent(archive[0], 0)
    warm_s = perf_counter()-warm
    rows = []
    for i, donor in enumerate(archive):
        row = evaluate_parent(donor, i)
        core.write(output / f"{row['bank']}_{row['source']}_{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['bank'], row['source'], row['case'], row['seed'],
              {m: round(x['gain_U'], 4) for m, x in row['arms'].items()}, flush=True)
    stats = summarize(rows)
    eligible = [m for m in MODES[1:] if all(s in stats['terminal'] and
                stats['terminal'][s]['incremental_U'][m] >= 1. and stats['terminal'][s]['improved'][m] >= 2
                for s in ('GH', 'XTW'))]
    core.write(output / 'summary.json', dict(status='COMPLETE', parents=len(rows), endpoints=len(rows)*len(MODES),
               audits=sum(r['audits'] for r in rows), stats=stats, cpu=cpu, warm_s=warm_s,
               wall_s=perf_counter()-t, cpu_s=process_time()-t_cpu, gate=bool(eligible), eligible=eligible))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=7)
    parser.add_argument('--smoke', action='store_true')
    a = parser.parse_args()
    run(a.output, a.cpu, a.smoke)
