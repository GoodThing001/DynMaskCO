"""Test actual timed rebuilding of the strict route-block graph after acceptance."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'round110'))
from timed_orientation import (BUDGET, EPS, audit, call_tail, core, direct_candidate, donor_rows,
                               joint_order, new_exact, np, pack, panel_for, proposals,
                               registered_states)

PASSES = dict(single=1, rebuild=3)


def endpoint(task, state, mode):
    task.route.cache_clear()
    exact = new_exact()
    with core.operation_scope(task):
        t = perf_counter()
        deadline = t + BUDGET
        incumbent = state
        history = []
        attempts = []
        for _ in range(PASSES[mode]):
            if perf_counter() >= deadline:
                break
            routes = incumbent['routes']
            graph_t = perf_counter()
            order, bound, _, _, active, matching_size = joint_order(pack(task, routes), len(routes))
            graph_s = perf_counter() - graph_t
            blocks = routes + tuple(r[::-1] for r in routes)
            proposed = direct_candidate(task, blocks, order, bound, exact, incumbent['U'])
            elapsed = perf_counter() - t
            timely = elapsed <= BUDGET
            accepted = timely and proposed['strict_U'] > incumbent['U'] + EPS
            attempts.append(dict(**proposed, graph_s=graph_s, elapsed_s=elapsed, timely=timely,
                                 accepted=accepted, route_count=len(routes), positive_edges=active,
                                 pairs=matching_size))
            if not accepted:
                break
            new_routes = tuple(map(tuple, proposed['routes']))
            attempts[-1]['new_blocks'] = len(set(new_routes) - set(routes))
            incumbent = dict(U=proposed['strict_U'], routes=new_routes, global_elapsed_s=elapsed)
            history.append(incumbent)
        last, tail, calls, late = call_tail(task, incumbent, exact, t, deadline, proposals)
        wall_s = perf_counter() - t
    return dict(attempts=attempts, graph_gain_U=incumbent['U'] - state['U'],
                gain_U=last['U'] - state['U'], tail_calls=calls,
                late=late + sum(not a['timely'] for a in attempts), history=history + tail,
                best=last, wall_s=wall_s)


def summarize(rows):
    stats = {}
    for bank in ('switch', 'terminal'):
        stats[bank] = {}
        for source in ('GH', 'XTW', 'VRPPDL'):
            panel = [r for r in rows if r['bank'] == bank and r['source'] == source]
            if not panel:
                continue
            cases = {}
            for case in sorted({r['case'] for r in panel}):
                members = [r for r in panel if r['case'] == case]
                cases[case] = {m: fmean(r['arms'][m]['gain_U'] for r in members) for m in PASSES}
            deltas = [u['rebuild'] - u['single'] for u in cases.values()]
            added = [a for r in panel for a in r['arms']['rebuild']['attempts'][1:]]
            stats[bank][source] = dict(
                states=len(panel), cases=cases, mean_U=fmean(deltas), wins=sum(x > EPS for x in deltas),
                losses=sum(x < -EPS for x in deltas), accepted_extra=sum(a['accepted'] for a in added),
                attempted_extra=len(added), extra_graph_ms=1e3 * fmean(
                    sum(a['graph_s'] for a in r['arms']['rebuild']['attempts'][1:]) for r in panel),
                extra_labels=[dict(gain_U=a['strict_gain_U'], new_blocks=a.get('new_blocks'),
                                   route_count=a['route_count']) for a in added])
    return stats


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, t_cpu = perf_counter(), process_time()
    archive = [dict(d, bank='switch', panel=panel_for(d['source']), size=500)
               for d in donor_rows(ROOT / 'round102/actual01')]
    archive.extend(dict(d, bank='terminal', donor=d['history_file']) for d in registered_states())
    if smoke:
        archive = [next(d for d in archive if d['source'] == s) for s in ('GH', 'XTW', 'VRPPDL')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(cpu=cpu, seconds=BUDGET, passes=PASSES, smoke=smoke,
                                          donors=[d['donor'] for d in archive]))
    first = archive[0]
    task, _, _ = first['panel'].task(first['case'], first['size'])
    warm = perf_counter()
    endpoint(task, first['state'], 'rebuild')
    warm_s = perf_counter() - warm
    rows = []
    for index, d in enumerate(archive):
        task, _, _ = d['panel'].task(d['case'], d['size'])
        verifier, _, _ = d['panel'].task(d['case'], d['size'])
        if task.identity() != d['identity'] or verifier.identity() != d['identity']:
            raise ValueError('Original instance differs from archived identity')
        state = dict(d['state'], global_elapsed_s=0.)
        state['routes'] = tuple(map(tuple, state['routes']))
        order = np.random.default_rng([72519, index]).permutation(list(PASSES)).tolist()
        arms = {}
        for mode in order:
            result = endpoint(task, state, mode)
            with core.operation_scope(verifier):
                result['audits'] = audit(verifier, state, result)
            arms[mode] = result
        row = dict(case=d['case'], source=d['source'], seed=d['seed'], bank=d['bank'],
                   donor=d['donor'], order=order, arms=arms)
        core.write(output / f"{row['bank']}_{row['source']}_{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['bank'], row['source'], row['case'], row['seed'],
              {m: round(x['gain_U'], 6) for m, x in arms.items()}, flush=True)
    stats = summarize(rows)
    outcome = dict(status='COMPLETE', endpoints=len(rows) * 2, cpu=cpu, warm_s=warm_s,
                   wall_s=perf_counter() - t, cpu_s=process_time() - t_cpu, stats=stats,
                   audits=sum(a['audits'] for r in rows for a in r['arms'].values()),
                   gate=all(stats['switch'][s]['mean_U'] > EPS and stats['switch'][s]['wins'] >= 2
                            for s in ('GH', 'XTW')))
    core.write(output / 'summary.json', outcome)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    run(args.output, args.cpu, args.smoke)
