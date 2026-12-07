"""Measure equivalent tail frontiers from common actual ALNS-refined parents."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / folder) for folder in ('round55', 'round52')]
from tail_frontier import core, np, proposals as fast_proposals, read, write
from collect_actions import new_exact
import online_tail

ARMS = {'old4': (online_tail.proposals, 4.), 'fast4': (fast_proposals, 4.), 'fast2': (fast_proposals, 2.)}


def branch(panel, case, size, parent, frontier, seconds):
    task, _, _ = panel.task(case, size)
    routes = tuple(map(tuple, parent['routes']))
    audit = task.evaluate(routes, audit=True)
    value = audit['net_benefit_U']
    if not audit['independently_audited'] or abs(value-parent['U']) > 1e-6:
        raise ValueError('Saved actual parent differs under independent evaluation')
    exact = new_exact()
    task.route.cache_clear()
    start = dict(U=value, routes=routes, global_elapsed_s=0., origin='shared_parent')
    with core.operation_scope(task), patch.object(online_tail, 'proposals', frontier):
        began = perf_counter()
        best, history, calls, late = online_tail.tail(task, start, 'tail_economic', exact, began, began+seconds)
        wall_s = perf_counter() - began
    audited, _, _ = panel.task(case, size)
    prev_t, prev_U = 0., value
    for row in [*history, best]:
        own = audited.evaluate(row['routes'], audit=True)
        t, U = row['global_elapsed_s'], row['U']
        if not own['independently_audited'] or abs(own['net_benefit_U']-U) > 1e-6 or (
                not prev_t <= t <= seconds or U < prev_U - 1e-6):
            raise ValueError('Tail endpoint failed independent clock or strict audit')
        prev_t, prev_U = t, U
    return dict(seconds=seconds, strict_gain_U=best['U']-value, wall_s=wall_s,
                search_calls=calls, late=late, best=best, history=history)


def run(actual, output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    if read(actual/'complete.json')['endpoints'] != 18:
        raise ValueError('Expected a completed actual 60-second matrix')
    panel = core.ExposedP10()
    jobs = core.schedule()
    output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    case, size, _ = jobs[0]
    path = actual/core.key(case, size)/'alns45_bound_tail.json'
    task, _, _ = panel.task(case, size)
    routes = tuple(map(tuple, read(path)['single_terminal']['routes']))
    with core.operation_scope(task):
        for frontier in (online_tail.proposals, fast_proposals):
            next(frontier(task, routes, 'tail_economic'), None)
    warm_s = perf_counter()-start
    write(output/'plan.json', dict(cpu=cpu, jobs=jobs, arms={n:v[1] for n,v in ARMS.items()}, warm_s=warm_s))
    rows = []
    for index, (case, size, _) in enumerate(jobs):
        path = actual/core.key(case, size)/'alns45_bound_tail.json'
        donor = read(path)
        if donor['N'] != size or donor['case'] != case or not donor['actual_alns_rerun']:
            raise ValueError('Wrong actual saved parent')
        parent = donor['single_terminal']
        order = np.random.default_rng([72389, index]).permutation(list(ARMS)).tolist()
        arms = {name:branch(panel, case, size, parent, *ARMS[name]) for name in order}
        row = dict(case=case, size=size, parent_path=str(path), parent=parent, order=order, arms=arms)
        write(output/f'{core.key(case,size)}.json', row)
        rows.append(row)
    contrasts = {}
    for size in (200, 500):
        group = [r['arms'] for r in rows if r['size'] == size]
        contrasts[size] = {arm:dict(
            gain_U=fmean(r[arm]['strict_gain_U'] for r in group),
            over_old4_U=fmean(r[arm]['strict_gain_U']-r['old4']['strict_gain_U'] for r in group),
            calls=fmean(r[arm]['search_calls'] for r in group),
            at_least_old4=sum(r[arm]['strict_gain_U']+1e-6>=r['old4']['strict_gain_U'] for r in group))
            for arm in ARMS}
    summary = dict(status='COMPLETE', cpu=cpu, endpoints=len(rows)*len(ARMS),
                   wall_s=perf_counter()-start, warm_s=warm_s, contrasts=contrasts,
                   independent_audits=sum(len(arm['history'])+2 for r in rows for arm in r['arms'].values()))
    write(output/'summary.json', summary)
    print(contrasts, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actual', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, required=True)
    args = parser.parse_args()
    run(args.actual, args.output, args.cpu)
