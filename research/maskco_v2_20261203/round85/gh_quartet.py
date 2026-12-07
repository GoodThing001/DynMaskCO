"""Transfer the round78 measured continuations to the admitted GH500 terminals."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / folder) for folder in ('round78', 'round81')]
from paired_four import ARMS, EPS, FIXED, MIDPOINT, STAGED, TTL, core, np, read, run_arm, warm_up, write
from gh_full import GHPanel, SEED, enrollment

CPU = 3
CONTROLS = ('pair', 'triple')


def admit_source(source):
    plan = read(source / 'plan.json')
    complete = read(source / 'complete.json')
    audit = read(source / 'summary.json')
    if (complete['status'], complete['endpoints'], plan['seed'], plan['smoke'], audit['status'], audit['endpoints']) != (
            'COMPLETE', 15, SEED, False, 'PASS', 15):
        raise ValueError('The completed original 60-second GH matrix is required')
    jobs = [tuple(job) for job in plan['jobs']]
    if [case for case, _ in jobs] != enrollment():
        raise ValueError('Source mother registry differs from the admitted GH panel')
    for cpu in {cpu for _, cpu in jobs}:
        if int((source / f'cpu{cpu}.exit').read_text()) != 0:
            raise ValueError('An original GH matrix lane did not exit successfully')
    try:
        active = core.psutil.Process(plan['pid']).cmdline()
    except core.psutil.NoSuchProcess:
        active = []
    if any(Path(arg).name == 'gh_full.py' for arg in active):
        raise RuntimeError('The original GH matrix process still runs')
    return jobs


def resource_snapshot():
    psutil = core.psutil
    usage = psutil.cpu_percent(.75, percpu=True)
    memory = psutil.virtual_memory().available
    if CPU not in psutil.Process().cpu_affinity() or usage[CPU] >= 85. or memory < 700 * 2**20:
        raise RuntimeError('Current CPU3 or memory availability cannot admit the bounded quartet')
    return dict(cpu=CPU, load_percent=usage[CPU], available_memory_bytes=memory)


def original_parent(panel, source, case, old_cpu):
    row = read(source / case / 'cycle.json')
    if (row['case'], row['N'], row['seed'], row['mode'], row['seconds'], row['logical_cpus']) != (
            case, 500, SEED, 'cycle', 60., [old_cpu]):
        raise ValueError('Stored incumbent is not an original matched GH500 terminal')
    task, initial, check = panel.task(case, 500)
    if (row['identity'] != task.identity() or task.role != 'exposed_development'
            or tuple(map(tuple, row['initial_routes'])) != initial or abs(row['initial_U'] - check['net_benefit_U']) > EPS
            or not row['actual_alns_rerun'] or not 0. <= row['selected_s'] <= 60.):
        raise ValueError('Original source role, identity, initializer or selection clock differs')
    routes = tuple(map(tuple, row['routes']))
    strict = task.evaluate(routes, audit=True)
    error = abs(strict['net_benefit_U'] - row['U'])
    if not strict['independently_audited'] or error > EPS:
        raise ValueError('The original GH terminal differs under independent evaluation')
    return task, routes, row['U'], error


def summarize(rows, output, warm_s, wall_s):
    gains = {name: fmean(r['arms'][name]['gain_U'] for r in rows) for name in ARMS}
    contrast = ('quad_minus_strongest_fixed_U', 'staged_minus_strongest_fixed_U')
    contrasts = {key: fmean(r[key] for r in rows) for key in contrast}
    wins = {key: sum(r[key] > EPS for r in rows) for key in contrast}
    ties = {key: sum(abs(r[key]) <= EPS for r in rows) for key in contrast}
    phase_stats = {}
    for arm in ARMS:
        phase_stats[arm] = []
        for group in zip(*(r['arms'][arm]['phases'] for r in rows)):
            phase_stats[arm].append(dict(
                method=group[0]['method'], calls=sum(p['calls'] for p in group),
                late=sum(p['late'] for p in group), accepts=sum(len(p['history']) for p in group),
                exhausted=sum(p['exhausted'] for p in group), median_open_s=median(p['opened_s'] for p in group),
                median_wall_s=median(p['wall_s'] for p in group)))
    arms = [arm for row in rows for arm in row['arms'].values()]
    report = dict(status='COMPLETE', cpu=CPU, endpoints=len(arms), mothers=len(rows), seconds=TTL, seed=SEED,
        gate=contrasts[contrast[0]] > EPS and wins[contrast[0]] >= 3, gains_U=gains, contrasts_U=contrasts,
        wins=wins, ties=ties, phases=phase_stats, warm_s=warm_s, wall_s=wall_s,
        strict_audits=len(rows)+sum(a['strict_audits'] for a in arms),
        max_audit_error_U=max(max(r['source_error_U'] for r in rows), max(a['max_audit_error_U'] for a in arms)),
        latest_selected_s=max(a['best']['global_elapsed_s'] for a in arms),
        latest_return_s=max(a['wall_s'] for a in arms),
        peak_memory_bytes=core.psutil.Process().memory_info().peak_wset,
        rows=[dict(case=r['case'], gain_U={a: r['arms'][a]['gain_U'] for a in ARMS},
                   quad_minus_strongest_fixed_U=r[contrast[0]], staged_minus_strongest_fixed_U=r[contrast[1]],
                   staged_minus_U=r['staged_minus_U']) for r in rows])
    write(output / 'summary.json', report)
    print(report, flush=True)


def run(source, registration, output):
    jobs = admit_source(source)
    resources = resource_snapshot()
    core.psutil.Process().cpu_affinity([CPU])
    panel = GHPanel(registration)
    output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    task, routes, _, _ = original_parent(panel, source, *jobs[0])
    warm_s = warm_up(task, routes)
    write(output / 'plan.json', dict(pid=core.psutil.Process().pid, origin=str(source), registration=str(registration),
        jobs=jobs, seed=SEED, arm_seed=72408, seconds=TTL, split_s=MIDPOINT, arms=ARMS, warm_s=warm_s, resources=resources))

    rows = []
    for index, (case, old_cpu) in enumerate(jobs):
        task, routes, parent_U, source_error = original_parent(panel, source, case, old_cpu)
        order = np.random.default_rng([72408, index]).permutation(ARMS).tolist()
        arms = {name: run_arm(panel, case, routes, parent_U, name) for name in order}
        quad_delta = arms['quad']['gain_U'] - max(arms[a]['gain_U'] for a in CONTROLS)
        staged = {a: arms[STAGED]['gain_U']-arms[a]['gain_U'] for a in FIXED}
        row = dict(case=case, identity=task.identity(), seed=SEED, parent_U=parent_U, source_error_U=source_error,
                   parent_routes=routes, order=order, arms=arms, quad_minus_strongest_fixed_U=quad_delta,
                   staged_minus_U=staged, staged_minus_strongest_fixed_U=min(staged.values()))
        write(output / f'{case}.json', row)
        rows.append(row)
        print(case, round(quad_delta, 6), staged, flush=True)
    summarize(rows, output, warm_s, perf_counter()-start)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=V2 / 'round81/actual01')
    parser.add_argument('--registration', type=Path, default=V2 / 'round79/admission01')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.registration, args.output)
