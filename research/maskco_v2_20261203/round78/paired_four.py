"""Measure pair, triple and four-route continuations under one actual 1.2-second clock."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / folder) for folder in ('round67', 'round75')]
from paired_cycles import cycles, stage
from tail_four import EPS, SEEDS, arc_values, checked_rotations, core, new_exact, np, pack, proposals, read, read_parent, top_four, write

TTL = 1.2
MIDPOINT = .6
FIXED = ('pair', 'triple', 'quad')
STAGED = 'triple_quad'
ARMS = (*FIXED, STAGED)


def four_cycles(task, routes, method):
    args = pack(task, routes)
    route, cuts, edges = arc_values(*args)
    scores, indices, _ = top_four(route, edges)
    offsets = args[4]
    for score, vertices in zip(scores, indices):
        if not np.isfinite(score):
            break
        ids = [int(route[i]) for i in vertices]
        tail_at = [int(cuts[i] - offsets[r]) for i, r in zip(vertices, ids)]
        changed = list(routes)
        for i in range(4):
            following = (i+1) % 4
            changed[ids[i]] = routes[ids[i]][:tail_at[i]] + routes[ids[following]][tail_at[following]:]
        yield tuple(node for r in changed for node in r)


FRONTIERS = dict(pair=proposals, triple=cycles, quad=four_cycles)


def run_phase(task, current, exact, start, cutoff, method):
    opened = perf_counter() - start
    best, phase = stage(task, current, exact, start, cutoff, FRONTIERS[method])
    phase.update(method=method, opened_s=opened, cutoff_s=cutoff, wall_s=phase['finish_s']-opened,
                 exhausted=phase['finish_s'] < cutoff, gain_U=best['U']-current['U'])
    return best, phase


def run_arm(panel, case, routes, parent_U, mode):
    task, _, _ = panel.task(case, 500)
    initial = dict(routes=routes, U=parent_U, global_elapsed_s=0.)
    exact = new_exact()
    with core.operation_scope(task):
        started = perf_counter()
        if mode == STAGED:
            middle, first = run_phase(task, initial, exact, started, MIDPOINT, 'triple')
            best, second = run_phase(task, middle, exact, started, TTL, 'quad')
            phases = [first, second]
        else:
            best, first = run_phase(task, initial, exact, started, TTL, mode)
            phases = [first]
        wall_s = perf_counter() - started

    fresh, _, _ = panel.task(case, 500)
    evidence = [(initial, 0., TTL)]
    evidence.extend((row, phase['opened_s'], phase['cutoff_s']) for phase in phases for row in phase['history'])
    evidence.append((best, 0., TTL))
    previous_U, previous_t = parent_U, 0.
    maximum_error = 0.
    for row, opened, cutoff in evidence:
        t = row['global_elapsed_s']
        check = fresh.evaluate(row['routes'], audit=True)
        error = abs(check['net_benefit_U']-row['U'])
        if (not check['independently_audited'] or error > EPS
                or not max(opened, previous_t) <= t <= cutoff or row['U'] < previous_U - EPS):
            raise ValueError('Committed continuation violates the original strict audit or its phase clock')
        previous_U, previous_t = row['U'], t
        maximum_error = max(maximum_error, error)
    return dict(gain_U=best['U']-parent_U, best=best, wall_s=wall_s, phases=phases, strict_audits=len(evidence),
                max_audit_error_U=maximum_error)


def warm_up(task, routes):
    started = perf_counter()
    with core.operation_scope(task):
        for frontier in FRONTIERS.values():
            next(frontier(task, routes, 'tail_economic'), None)
        args = pack(task, routes)
        route, cuts, edges = arc_values(*args)
        scores, indices, _ = top_four(route, edges)
        checked = next(checked_rotations(task, routes, route, cuts, args[4], edges, scores, indices), None)
        if checked is not None and checked[0] != next(four_cycles(task, routes, 'tail_economic')):
            raise ValueError('Online four-route reconstruction differs from the audited proposal')
    return perf_counter() - started


def run(source, output):
    cpu = 3
    core.psutil.Process().cpu_affinity([cpu])
    if read(source / 'complete.json')['endpoints'] != 18:
        raise ValueError('Expected the completed matrix of origin')
    panel = core.ExposedP10()
    cases = sorted({case for case, size, _ in core.schedule() if size == 500})
    jobs = [(case, seed) for case in cases for seed in SEEDS]
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    task, routes, _ = read_parent(panel, source, *jobs[0])
    warm_s = warm_up(task, routes)
    write(output / 'plan.json', dict(pid=core.psutil.Process().pid, cpu=cpu, source=str(source), jobs=jobs, arms=ARMS,
                                     seed=72408, seconds=TTL, breakpoint_s=MIDPOINT, warm_s=warm_s))

    rows = []
    for index, (case, seed) in enumerate(jobs):
        task, routes, parent_U = read_parent(panel, source, case, seed)
        order = np.random.default_rng([72408, index]).permutation(ARMS).tolist()
        arms = {name: run_arm(panel, case, routes, parent_U, name) for name in order}
        contrasts = {fixed: arms[STAGED]['gain_U']-arms[fixed]['gain_U'] for fixed in FIXED}
        row = dict(case=case, seed=seed, order=order, parent_U=parent_U, arms=arms, staged_minus_U=contrasts)
        write(output / f'{case}_{seed}.json', row)
        rows.append(row)
        print(case, seed, contrasts, flush=True)

    mother = {}
    for case in cases:
        group = [r for r in rows if r['case'] == case]
        mother[case] = dict(
            arm_means_U={a: fmean(r['arms'][a]['gain_U'] for r in group) for a in ARMS},
            staged_minus_U={a: fmean(r['staged_minus_U'][a] for r in group) for a in FIXED})
    contrasts = {a: fmean(m['staged_minus_U'][a] for m in mother.values()) for a in FIXED}
    wins = {a: sum(r['staged_minus_U'][a] > EPS for r in rows) for a in FIXED}
    ties = {a: sum(abs(r['staged_minus_U'][a]) <= EPS for r in rows) for a in FIXED}
    positive_mothers = sum(all(value > EPS for value in m['staged_minus_U'].values()) for m in mother.values())
    gate = all(value > EPS for value in contrasts.values()) and positive_mothers >= 2
    arm_records = [a for r in rows for a in r['arms'].values()]
    arms = {a: fmean(m['arm_means_U'][a] for m in mother.values()) for a in ARMS}
    phase_stats = {}
    for a in ARMS:
        phase_stats[a] = []
        for group in zip(*(r['arms'][a]['phases'] for r in rows)):
            phase_stats[a].append(dict(
                method=group[0]['method'], total_calls=sum(p['calls'] for p in group),
                total_accepted=sum(len(p['history']) for p in group), total_late=sum(p['late'] for p in group),
                exhausted=sum(p['exhausted'] for p in group), median_open_s=median(p['opened_s'] for p in group),
                median_wall_s=median(p['wall_s'] for p in group)))
    summary = dict(status='COMPLETE', gate=gate, cpu=cpu, jobs=len(jobs), endpoints=len(arm_records),
                   wall_s=perf_counter()-started, warm_s=warm_s, budget_s=TTL, staged_positive_mothers=positive_mothers,
                   means_U=arms, staged_minus_U=contrasts, wins=wins, ties=ties, mother=mother, phases=phase_stats,
                   latest_return_s=max(a['wall_s'] for a in arm_records), latest_selected_s=max(a['best']['global_elapsed_s'] for a in arm_records),
                   strict_audits=sum(a['strict_audits'] for a in arm_records),
                   max_audit_error_U=max(a['max_audit_error_U'] for a in arm_records),
                   memory_peak_bytes=core.psutil.Process().memory_info().peak_wset)
    write(output / 'summary.json', summary)
    print(summary, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.output)
