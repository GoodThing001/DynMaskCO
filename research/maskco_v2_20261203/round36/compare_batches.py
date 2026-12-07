"""Compare the frozen native regret kernel under fixed work and fixed time."""

import argparse
import ctypes
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

for variable in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[variable] = '1'

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / 'round33'), str(V2 / 'data')]
from collect_native import F64, I32, I64, np, psutil, pack, unpack
from admission_dev import FreightDevTask

ARMS = ('native', 'distance_regret', 'economic_regret')
BUDGETS = ('work128', 'time004')
DLL = V2 / 'round35/pilot01/native/regret.dll'
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def run(output, cpu):
    process = psutil.Process()
    process.cpu_affinity([cpu])
    if output.exists():
        raise ValueError('Inspect existing output; no repeated submission')
    source = V2 / 'round33/collect_data01'
    manifest = read(source / 'manifest.json')['pools']
    if len(manifest) != 40 or read(source / 'summary.json')['status'] != 'COMPLETE':
        raise ValueError('Expected the 40 frozen audited pools')
    if read(V2 / 'round33/heat_bank01/metadata.json')['status'] != 'COMPLETE':
        raise ValueError('Expected original frozen model bank')
    output.mkdir()
    resources = dict(cpu=[cpu], available_ram_GiB=psutil.virtual_memory().available / 2**30,
                     cpu_load=psutil.cpu_percent(1, percpu=True), pid=process.pid,
                     running_python=[dict(pid=p.pid, name=p.info['name']) for p in psutil.process_iter(['name'])
                                     if 'python' in p.info['name'].lower()])
    write(output / 'launch.json', dict(resources=resources, dll=str(DLL), iterations=128,
        seconds=.04, pools=40, arms=ARMS, budgets=BUDGETS, related=0, regret=1))
    library = ctypes.CDLL(str(DLL))
    library.repair_batch.argtypes = [F64, F64, F64, F64, I32, ctypes.c_int, I32, I32,
        ctypes.c_uint, ctypes.c_double, ctypes.c_double, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, I64, ctypes.c_int, I64]
    library.repair_batch.restype = None
    arrays = {case: tuple(np.ascontiguousarray(row[key], dtype=np.float64)
                         for key in ('nodes', 'distance', 'params'))
              for case, row in read(source / 'inputs.json').items()}
    tasks = {case: FreightDevTask(case) for case in arrays}
    results = []
    started = perf_counter()
    with np.load(V2 / 'round33/heat_bank01/heatmaps.npz', allow_pickle=False) as bank:
        if set(bank.files) != set(manifest):
            raise ValueError('Heat bank differs from frozen pools')
        for index, (pool_id, row) in enumerate(sorted(manifest.items())):
            task, parent = tasks[row['case']], pack(row['parent_routes'])
            parent_U = task.evaluate(row['parent_routes'], audit=True)['net_benefit_U']
            if task.identity() != row['identity'] or abs(parent_U - row['parent_U']) > EPS:
                raise ValueError('Original source or parent differs')
            heat = np.ascontiguousarray(bank[pool_id], dtype=np.float64)
            group = np.asarray(row['customers'], dtype=np.int32)
            if heat.shape != (101, 101) or len(set(group.tolist())) != 40:
                raise ValueError('Frozen heat or eligibility group differs')
            rng = np.random.default_rng([72360, index])
            budget_order = rng.permutation(BUDGETS).tolist()
            for budget in budget_order:
                arm_order = rng.permutation(3).tolist()
                for policy in arm_order:
                    current, best = parent.copy(), parent.copy()
                    stats, telemetry = np.zeros(3, np.int64), np.zeros(2, np.int64)
                    seconds, cap = (3600., 128) if budget == 'work128' else (.04, 0)
                    tolerance = 2.5 * max(.10, 1 - row['cutoff_s'] / 60)
                    before = perf_counter()
                    library.repair_batch(*arrays[row['case']], heat, group, len(group), current, best,
                        row['repair_seed'], seconds, tolerance, 0, 1, cap, stats, policy, telemetry)
                    elapsed = perf_counter() - before
                    if budget == 'work128' and stats[0] != 128:
                        raise ValueError('Fixed-work batch did not complete all128 iterations')
                    if not stats[0]:
                        raise ValueError('No native reconstruction completed')
                    current_routes, best_routes = unpack(current), unpack(best)
                    current_U = task.evaluate(current_routes, audit=True)['net_benefit_U']
                    best_U = task.evaluate(best_routes, audit=True)['net_benefit_U']
                    if best_U < max(parent_U, current_U) - EPS:
                        raise ValueError('Best native state lost a feasible incumbent')
                    result = dict(pool_id=pool_id, case=row['case'], cutoff_s=row['cutoff_s'],
                        pool_index=row['pool_index'], repair_seed=row['repair_seed'], related=0,
                        regret=1, tolerance=tolerance, budget=budget, arm=ARMS[policy],
                        budget_order=budget_order, arm_order=[ARMS[p] for p in arm_order],
                        parent_U=parent_U, current_U=current_U, best_U=best_U,
                        current_routes=current_routes, best_routes=best_routes,
                        elapsed_s=elapsed, iterations=int(stats[0]), improvements=int(stats[1]),
                        route_calls=int(stats[2]), accepted=int(telemetry[0]), priority_s=int(telemetry[1])/1e9)
                    results.append(result)
                    with (output / 'batches.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(result, allow_nan=False) + '\n')
            print(pool_id, 'COMPLETE', flush=True)
    write(output / 'complete.json', dict(status='COMPLETE', batches=len(results), pools=40,
                                        wall_s=perf_counter()-started, cpu=[cpu]))


def audit(output):
    complete = read(output / 'complete.json')
    if complete['status'] != 'COMPLETE' or complete['batches'] != 240:
        raise ValueError('Expected the completed single240-batch matrix')
    rows = [json.loads(line) for line in (output / 'batches.jsonl').read_text().splitlines()]
    manifest = read(V2 / 'round33/collect_data01/manifest.json')['pools']
    tasks = {case: FreightDevTask(case) for case in {r['case'] for r in rows}}
    expected = {(p, b, a) for p in manifest for b in BUDGETS for a in ARMS}
    if len(rows) != 240 or {(r['pool_id'], r['budget'], r['arm']) for r in rows} != expected:
        raise ValueError('Batch completeness differs')
    maximum = 0.
    for row in rows:
        pool = manifest[row['pool_id']]
        task = tasks[row['case']]
        parent_U = task.evaluate(pool['parent_routes'], audit=True)['net_benefit_U']
        if task.identity() != pool['identity'] or row['repair_seed'] != pool['repair_seed']:
            raise ValueError('Source or seed differs')
        for state in ('current', 'best'):
            U = task.evaluate(row[state+'_routes'], audit=True)['net_benefit_U']
            maximum = max(maximum, abs(U - row[state+'_U']))
        maximum = max(maximum, abs(parent_U-row['parent_U']))
        if maximum > EPS or row['best_U'] < max(row['current_U'], parent_U)-EPS:
            raise ValueError('Independent strict result audit failed')
    def aggregate(subset):
        days = sorted({r['case'] for r in subset})
        increments = {a: {d: fmean(r['best_U']-r['parent_U'] for r in subset
                                     if r['case'] == d and r['arm'] == a) for d in days} for a in ARMS}
        contrasts = {}
        for baseline in ARMS[:2]:
            delta = {d: increments[ARMS[2]][d] - increments[baseline][d] for d in days}
            contrasts[baseline] = dict(mean_U=fmean(delta.values()), by_day=delta,
                wins=sum(v > EPS for v in delta.values()), losses=sum(v < -EPS for v in delta.values()))
        costs = {a: {k: fmean(r[k] for r in subset if r['arm'] == a)
                       for k in ('elapsed_s', 'iterations', 'route_calls', 'accepted', 'priority_s')}
                 for a in ARMS}
        return dict(increment_by_day=increments, mean_increment_U={a:fmean(v.values()) for a,v in increments.items()},
                    economic_minus=contrasts, mean_costs=costs)
    report = dict(status='PASS', batches=240, endpoint_audits=480, parent_audits=240,
        max_error_U=maximum, budgets={b:aggregate([r for r in rows if r['budget'] == b]) for b in BUDGETS},
        by_stage={f'{b}_{phase}':aggregate([r for r in rows if r['budget'] == b and r['cutoff_s'] == phase])
                  for b in BUDGETS for phase in (10,45)},
        time_max_elapsed_s=max(r['elapsed_s'] for r in rows if r['budget']=='time004'),
        complete=complete)
    write(output / 'summary.json', report)
    print(json.dumps({b:report['budgets'][b]['economic_minus'] for b in BUDGETS}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('run', 'audit'))
    parser.add_argument('--output', type=Path, default=HERE / 'batches01')
    parser.add_argument('--cpu', type=int, default=7)
    args = parser.parse_args()
    if args.mode == 'run':
        run(args.output, args.cpu)
    else:
        psutil.Process().cpu_affinity([args.cpu])
        audit(args.output)
