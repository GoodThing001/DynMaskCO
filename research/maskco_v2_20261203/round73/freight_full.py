"""Run matched actual 60-second freight comparisons from the registered initial solutions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / folder) for folder in ('round53', 'round63', 'round70')]
from actual_online import ARMS, EPS, audit_record, core, load_pinned_alns, np, run_arm
from feasible_frontier import proposals
from freight200 import SIZE, create, development_entries
import online_tail

SEED = 72319
SLOTS = (5, 7)


class FreightPanel:
    def __init__(self, registration):
        self.registration = registration
        receipt = core.read(registration / 'summary.json')
        if (receipt['status'], receipt['admitted'], receipt['size'], receipt['confirmation_days_used']) != ('COMPLETE', 10, SIZE, 0):
            raise ValueError('Expected the admitted ten-day freight development panel')

    def task(self, case, size):
        task, _ = create(case, size)
        row = core.read(self.registration / f'{task.ins["name"]}.json')
        if row['status'] != 'ADMITTED' or row['identity'] != task.identity():
            raise ValueError('Original freight registration differs')
        initial = tuple(map(tuple, row['initial']))
        check = task.evaluate(initial, audit=True)
        if not check['independently_audited'] or abs(check['net_benefit_U'] - row['initial_audit']['net_benefit_U']) > EPS:
            raise ValueError('The registered common initialization differs under strict audit')
        return task, initial, check


def schedule(smoke):
    cases = sorted(development_entries())
    return [(case, SLOTS[i % len(SLOTS)]) for i, case in enumerate(cases)][:1 if smoke else len(cases)]


def block(registration, case, cpu, output, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.SEED = core.staged.SEED = SEED
    panel = FreightPanel(registration)
    task, initial, check = panel.task(case, SIZE)
    warm = perf_counter()
    load_pinned_alns()
    kernel = core.JitOptions(task)
    with core.operation_scope(task):
        kernel(task, ((2,),), 1)
        core.local_split_value(kernel.nodes, kernel.distances, kernel.params, np.array([1, 2], dtype=np.int32))
        next(proposals(task, initial, 'tail_economic'), None)
    warm_s = perf_counter() - warm
    seconds, first, cut = (4., 2., 3.) if smoke else (60., 45., 56.)
    order = np.random.default_rng([72403, sorted(development_entries()).index(case)]).permutation(ARMS).tolist()
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(case=case, size=SIZE, seed=SEED, cpu=cpu, order=order, seconds=seconds,
                                          first=first, cut=cut, warm_s=warm_s, pid=os.getpid()))
    with patch.object(online_tail, 'proposals', proposals):
        for method in order:
            row = run_arm(panel, (case, SIZE, cpu), method, initial, check['net_benefit_U'], seconds, first, cut)
            core.write(output / f'{method}.json', row)
            print(case, method, row['U'], row['tail_gain_U'], flush=True)
    core.write(output / 'complete.json', dict(status='COMPLETE', endpoints=len(ARMS)))


def worker(registration, output, job, smoke):
    case, cpu = job
    command = [sys.executable, '-B', '-X', 'utf8', __file__, '--registration', str(registration),
               '--block', case, str(cpu), '--output', str(output / case)]
    if smoke:
        command.append('--smoke')
    with (output / f'{case}.log').open('x', encoding='utf-8') as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    (output / f'{case}.exit').write_text(f'{code}\n', encoding='utf-8')
    if code:
        raise RuntimeError(f'{case} exited {code}')


def summarize(registration, output, jobs, smoke):
    panel = FreightPanel(registration)
    seconds = 4. if smoke else 60.
    rows, audit_count = [], 0
    for case, cpu in jobs:
        folder = output / case
        if core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=len(ARMS)):
            raise ValueError('A paired day is incomplete')
        arms = {name: core.read(folder / f'{name}.json') for name in ARMS}
        for name, row in arms.items():
            if (row['case'], row['seed'], row['logical_cpus'], row['arm'], row['seconds']) != (case, SEED, [cpu], name, seconds):
                raise ValueError('A full endpoint differs from the matched day plan')
            audit_count += audit_record(panel, row)['accepted_states'] + 3
        alns, single, tail = (arms[name] for name in ARMS)
        rows.append(dict(case=case, country=development_entries()[case]['country'],
                         U={name: r['U'] for name, r in arms.items()}, tail_vs_alns_U=tail['U']-alns['U'],
                         tail_vs_single_U=tail['U']-single['U'], single_vs_alns_U=single['U']-alns['U'],
                         handoff_vs_single_U=tail['handoff']['U']-single['handoff']['U'],
                         tail_gain_U=tail['tail_gain_U'], tail_calls=tail['tail_calls'],
                         latest_selected_s=max(row['selected_s'] for row in arms.values()),
                         latest_return_s=max(row['search_finished_s'] for row in arms.values())))
    metrics = ('tail_vs_alns_U', 'tail_vs_single_U', 'single_vs_alns_U', 'handoff_vs_single_U', 'tail_gain_U')
    groups = {'ALL': rows, **{c: [r for r in rows if r['country'] == c] for c in sorted({r['country'] for r in rows})}}
    means = {c: {m: fmean(r[m] for r in group) for m in metrics} for c, group in groups.items()}
    wins = {m: sum(r[m] > EPS for r in rows) for m in metrics[:2]}
    gate = not smoke and all(means['ALL'][m] > EPS and wins[m] >= 6 and all(means[c][m] >= -EPS for c in ('BE', 'NL')) for m in metrics[:2])
    report = dict(status='PASS', gate=gate, endpoints=len(rows)*len(ARMS), audits=audit_count, means=means, wins=wins, rows=rows)
    core.write(output / 'summary.json', report)
    return report


def batch(args):
    jobs = schedule(args.smoke)
    snapshot = core.resources(args.output)
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    core.write(args.output / 'plan.json', dict(jobs=jobs, arms=ARMS, smoke=args.smoke, resources=snapshot,
                                              pid=os.getpid(), seed=SEED, registration=str(args.registration)))

    def lane(cpu):
        for job in jobs:
            if job[1] == cpu:
                worker(args.registration, args.output, job, args.smoke)

    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(lane, sorted({job[1] for job in jobs})))
    summary = summarize(args.registration, args.output, jobs, args.smoke)
    core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=summary['endpoints'],
                                                   wall_s=perf_counter()-started))
    print(summary['gate'], summary['means'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registration', type=Path, default=V2 / 'round70/admission01')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--block', nargs=2)
    args = parser.parse_args()
    if args.block:
        block(args.registration, args.block[0], int(args.block[1]), args.output, args.smoke)
    else:
        batch(args)
