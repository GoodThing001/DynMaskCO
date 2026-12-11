"""Compare the frozen economic-first candidate at 200 and 500 customers."""

from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
from random import Random
from statistics import fmean, median
import sys
from time import perf_counter, process_time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'round142'),
               str(HERE.parents[2] / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
import runner as core

ARMS = ('v1', 'economic', 'economic_first')
SEEDS = (72993, 72994)
SIZES = (200, 500)
SOURCES = ('GH', 'XTW')


def panel():
    return {r['case']: r for r in core.read(HERE / 'panel.json')}


def tasks(cpus, smoke):
    rows = list(panel().values())
    if smoke:
        names = {'xtw_n716_p200', 'gh_r1_6_1_p500'}
        rows = [r for r in rows if r['case'] in names]
    blocks = []
    for i, (row, seed) in enumerate((r, s) for s in (SEEDS[:1] if smoke else SEEDS) for r in rows):
        case = row['case']
        blocks.append(dict(case=case, N=row['N'], source=row['source'], seed=seed,
                           key=f'{case}_{seed}', cpu=cpus[i % len(cpus)], seconds=12 if smoke else 60,
                           arm_order=Random(72995 + i).sample(ARMS, len(ARMS))))
    return dict(blocks=blocks, cpus=cpus, smoke=smoke, arms=list(ARMS), confirmation_days_used=0,
                clock='Warm inference; all native search, pricing and strict acceptance on one online clock')


def common(start, task):
    initial = task.initial()
    utility = task.evaluate(initial, audit=True)['net_benefit_U']
    core.within(utility, start['initial_U'], 'Frozen projected common-start value differs')
    return initial, utility


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    import midpoint
    from native_size import ProjectionTask, SizedProvider, prepare
    import v1_native
    import v2_arms

    plan = core.read(output / 'plan.json')
    rows = panel()
    for block in plan['blocks']:
        if block['cpu'] != cpu:
            continue
        row = rows[block['case']]
        task = ProjectionTask(row)
        initial, u0 = common(row, task)
        native_dir = output.with_name(output.name + '_native') / f"n{block['N']}"
        started = perf_counter()
        prepared = prepare(task, native_dir, plan['smoke'])
        split = v2_arms.prepare(task, initial)
        saved = dict(block, initial_routes=initial, initial_U=u0, provenance=row['original'],
                     preparation_s=perf_counter()-started, arms={})
        with (patch.object(v1_native, 'prepare', return_value=prepared),
              patch.object(v1_native, 'RepairProvider', SizedProvider)):
            for arm in block['arm_order']:
                task.route.cache_clear()
                tick, cpu_tick = perf_counter(), process_time()
                if arm == 'v1':
                    result = v1_native.run(task, initial, block['seed'], block['seconds'], prepared)
                else:
                    result = midpoint.run(task, initial, block['seed'], block['seconds'], arm, split)
                result.update(managed_wall_s=perf_counter()-tick, cpu_s=process_time()-cpu_tick,
                              cpu_affinity=sorted(os.sched_getaffinity(0)), budget_s=block['seconds'])
                saved['arms'][arm] = result
        core.write(output / 'blocks' / f"{block['key']}.json", saved)
        print(block['key'], {a: round(r['U'], 4) for a, r in saved['arms'].items()}, flush=True)


def summarize(records):
    import numpy as np

    result = {}
    rng = np.random.default_rng(72997)
    for n in SIZES:
        subset = [r for r in records if r['N'] == n]
        keys = {r['case']: r['source'] for r in subset}
        counts = {}
        for ref in ARMS[:2]:
            def delta(r):
                return r['arms']['economic_first']['U'] - r['arms'][ref]['U']

            by_case = {c: fmean(delta(r) for r in subset if r['case'] == c) for c in sorted(keys)}
            by_source = {s: [v for c, v in by_case.items() if keys[c] == s] for s in SOURCES}
            draws = [rng.choice(v, size=(10000, len(v)), replace=True).mean(axis=1) for v in by_source.values()]
            counts[ref] = dict(
                delta_U=fmean(map(fmean, by_source.values())),
                by_source={s: fmean(v) for s, v in by_source.items()},
                by_seed={s: fmean(fmean(delta(r) for r in subset if r['seed'] == s and r['source'] == source)
                                  for source in SOURCES) for s in SEEDS},
                by_case=by_case, interval_U=np.percentile(np.mean(draws, axis=0), [2.5, 97.5]).tolist(),
                **Counter('wins' if v > core.EPS else 'losses' if v < -core.EPS else 'ties'
                          for v in by_case.values()))
        candidate = [r['arms']['economic_first']['midpoint'] for r in subset]
        result[n] = dict(contrasts=counts, blocks=len(subset),
                         graph_timely=sum(m['timely'] for m in candidate),
                         graph_positive=sum(m['timely'] and m['candidate_gain_U'] > core.EPS for m in candidate),
                         intervention_committed=sum(m['committed'] for m in candidate),
                         opening_s=median(m['opened_s'] for m in candidate),
                         min_forwards_after=min(m['forwards_after'] for m in candidate),
                         mean_forwards={a: fmean(r['arms'][a]['forwards'] for r in subset) for a in ARMS})
    return result


def audit(output, receipt):
    from experiment import audit_phase
    from native_size import ProjectionTask

    plan = core.read(output / 'plan.json')
    input_rows = panel()
    if plan != tasks(plan['cpus'], plan['smoke']):
        raise ValueError('Registered scale matrix changed')
    if {p.stem for p in (output / 'blocks').glob('*.json')} != {b['key'] for b in plan['blocks']}:
        raise ValueError('Scale matrix is incomplete')
    records = []
    for block in plan['blocks']:
        source = input_rows[block['case']]
        task = ProjectionTask(source)
        initial, u0 = common(source, task)
        saved = core.read(output / 'blocks' / f"{block['key']}.json")
        if (any(saved[k] != v for k, v in block.items()) or set(saved['arms']) != set(ARMS)
                or saved['provenance'] != source['original'] or core.fleet(saved['initial_routes']) != initial):
            raise ValueError('Paired source, projection or initial solution differs')
        core.within(saved['initial_U'], u0, 'Saved common-start value differs')
        arms = {}
        for a, r in saved['arms'].items():
            item = core.audit_arm(task, block, 'v1', r, initial, u0)
            if r['setup']['native_customers'] != block['N'] or r['iterations'] < 1:
                raise ValueError('Size-specialized native reconstruction did not run')
            item['forwards'] = r['forwards']
            if a != 'v1':
                mid = audit_phase(task, a, r, block, u0)
                item['midpoint'] = mid
                item['strict_states'] += mid['strict_states']
                item['strict_routes'] += mid['strict_routes']
            arms[a] = item
        records.append(dict(block, arms=arms))
        print(f'{len(records)}/{len(plan["blocks"])} independent blocks audited', flush=True)
    items = [a for r in records for a in r['arms'].values()]
    core.write(receipt, dict(status='PASS', smoke=plan['smoke'], blocks=len(records), endpoints=len(items),
                            strict_states=sum(a['strict_states'] for a in items),
                            strict_routes=sum(a['strict_routes'] for a in items),
                            max_error_U=max(a['max_error_U'] for a in items),
                            scale={} if plan['smoke'] else summarize(records), records=records))


def main():
    from native_size import stage

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    if args.worker is not None:
        work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        core.__file__, core.tasks = sys.argv[0], tasks
        stage(args.output.with_name(args.output.name + '_native'), SIZES)
        core.batch(args.output, args.cpus, args.smoke)


if __name__ == '__main__':
    main()
