"""Charge exact orientation variants against the shared strict continuation clock."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round109', 'round107')]
from oriented_matching import fixed_order, joint_order
from paid_switch import donor_rows, panel_for
from match_continue import (BUDGET, EPS, audit, call_tail, core, direct_candidate, new_exact,
                            np, pack, proposals, registered_states)

ARMS = ('fixed', 'joint')


def endpoint(task, state, mode):
    original = state['routes']
    task.route.cache_clear()
    exact = new_exact()
    with core.operation_scope(task):
        started = perf_counter()
        deadline = started + BUDGET
        args = pack(task, original)
        if mode == 'fixed':
            order, bound, _, pairs = fixed_order(args)
            blocks = original
        else:
            order, bound, _, _, _, pairs = joint_order(args, len(original))
            blocks = original + tuple(r[::-1] for r in original)
        graph_s = perf_counter() - started
        candidate = direct_candidate(task, blocks, order, bound, exact, state['U'])
        elapsed = perf_counter() - started
        candidate.update(elapsed_s=elapsed, timely=elapsed <= BUDGET)
        initial = state
        h = []
        if candidate['timely'] and candidate['strict_U'] > state['U'] + EPS:
            initial = dict(U=candidate['strict_U'], routes=candidate['routes'], global_elapsed_s=elapsed)
            h.append(initial)
        last, trace, calls, late = call_tail(task, initial, exact, started, deadline, proposals)
        end = perf_counter() - started
    return dict(gain_U=last['U'] - state['U'], graph_gain_U=initial['U'] - state['U'], graph_s=graph_s,
                graph_pairs=pairs, graph_candidate=candidate, history=h + trace, best=last,
                calls=calls, late=late + (not candidate['timely']), wall_s=end)


def summary(rows, modes=ARMS):
    control, candidate = modes
    output = {}
    for panel in ('switch', 'terminal'):
        output[panel] = {}
        for source in ('GH', 'XTW', 'VRPPDL'):
            group = [r for r in rows if r['panel'] == panel and r['source'] == source]
            if not group:
                continue
            cases = {}
            for case in sorted({r['case'] for r in group}):
                mothers = [r for r in group if r['case'] == case]
                cases[case] = {m: fmean(r['arms'][m]['gain_U'] for r in mothers) for m in modes}
            diff = {k: v[candidate] - v[control] for k, v in cases.items()}
            means = {m: fmean(x[m] for x in cases.values()) for m in modes}
            output[panel][source] = dict(states=len(group), mothers=cases, means=means,
                gain_U=fmean(diff.values()), wins=sum(x > EPS for x in diff.values()),
                losses=sum(x < -EPS for x in diff.values()),
                graph_ms={m: 1e3 * fmean(r['arms'][m]['graph_s'] for r in group) for m in modes},
                graph_gain_U={m: fmean(r['arms'][m]['graph_gain_U'] for r in group) for m in modes},
                late_graph={m: sum(not r['arms'][m]['graph_candidate']['timely'] for r in group) for m in modes},
                extra_calls=fmean(r['arms'][candidate]['calls'] - r['arms'][control]['calls'] for r in group))
    return output


def run(output, cpu, smoke, evaluator=endpoint, modes=ARMS):
    core.psutil.Process().cpu_affinity([cpu])
    t, cpu_t = perf_counter(), process_time()
    switch = list(donor_rows(ROOT / 'round102/actual01'))
    archive = [(dict(d, panel_label='switch', size=500, panel=panel_for(d['source']))) for d in switch]
    archive.extend(dict(d, panel_label='terminal', donor=d['history_file']) for d in registered_states())
    if smoke:
        archive = [next(d for d in archive if d['source'] == s) for s in ('GH', 'XTW', 'VRPPDL')]
    output.mkdir(parents=True, exist_ok=False)
    warm_t = perf_counter()
    d = archive[0]
    task, _, _ = d['panel'].task(d['case'], d['size'])
    for arm in modes:
        evaluator(task, d['state'], arm)
    warm_s = perf_counter() - warm_t
    core.write(output / 'plan.json', dict(cpu=cpu, smoke=smoke, seconds=BUDGET, arms=modes,
                                          parents=[d['donor'] for d in archive], warm_s=warm_s))
    rows = []
    for index, d in enumerate(archive):
        task, _, _ = d['panel'].task(d['case'], d['size'])
        verifier, _, _ = d['panel'].task(d['case'], d['size'])
        if task.identity() != d['identity'] or verifier.identity() != d['identity']:
            raise ValueError('Different instance identity at a registered parent')
        state = dict(d['state'], global_elapsed_s=0.)
        state['routes'] = tuple(map(tuple, state['routes']))
        order = np.random.default_rng([72513, index]).permutation(modes).tolist()
        arms = {}
        for m in order:
            result = evaluator(task, state, m)
            with core.operation_scope(verifier):
                result['audits'] = audit(verifier, state, result)
            arms[m] = result
        row = dict(case=d['case'], source=d['source'], seed=d['seed'], panel=d['panel_label'],
                   donor=d['donor'], order=order, arms=arms)
        core.write(output / f"{row['panel']}_{row['source']}_{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['panel'], row['source'], row['case'], row['seed'],
              {m: round(x['gain_U'], 6) for m, x in arms.items()}, flush=True)
    stats = summary(rows, modes)
    gate = all(stats['switch'][s]['gain_U'] > EPS and stats['switch'][s]['wins'] >= 2 for s in ('GH', 'XTW'))
    out = dict(status='COMPLETE', endpoints=len(rows) * len(modes), gate=gate, panels=stats,
               audits=sum(a['audits'] for r in rows for a in r['arms'].values()), cpu=cpu,
               warm_s=warm_s, wall_s=perf_counter() - t, cpu_s=process_time() - cpu_t)
    core.write(output / 'summary.json', out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    run(args.output, args.cpu, args.smoke)
