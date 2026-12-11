"""Run paired development comparisons at two online limits."""

from argparse import ArgumentParser
from collections import Counter
import importlib.util
import os
from pathlib import Path
from random import Random
from statistics import fmean
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
SPEC = importlib.util.spec_from_file_location('round142_runner', HERE.parent / 'round142/runner.py')
core = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(core)
SEEDS = (72964, 72965)


def plan_tasks(cpus, smoke):
    _, entries = core.task_module()
    count = 1 if smoke else 2
    days = [case for country in ('BE', 'NL')
            for case in sorted(c for c in entries if entries[c]['country'] == country)[:count]]
    caps = (4, 8) if smoke else (60, 120)
    pairs = [(day, seed) for day in days for seed in (SEEDS[:1] if smoke else SEEDS)]
    blocks = []
    for index, (case, seed) in enumerate(pairs):
        rng = Random(72966 + index)
        for seconds in rng.sample(caps, len(caps)):
            blocks.append(dict(case=case, seed=seed, cpu=cpus[index % len(cpus)],
                               country=entries[case]['country'], seconds=seconds,
                               arm_order=rng.sample(core.ARMS, len(core.ARMS)),
                               key=f'{case}_{seed}_{seconds}s'))
    return dict(blocks=blocks, cpus=cpus, smoke=smoke, arms=list(core.ARMS),
                confirmation_days_used=0, budgets_s=list(caps),
                clock='warm runtime; arm-specific setup, search and strict acceptance charged')


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    core.task_module()
    import v2_arms

    run = v2_arms.run
    stage_schedule = v2_arms.stage_schedule
    graph_step = v2_arms.graph_step

    def run_arm(task, initial, seed, seconds, arm, prepared, *, started):
        if arm != 'v2' or seconds not in (8, 120):
            return run(task, initial, seed, seconds, arm, prepared, started=started)

        short = seconds / 2
        alns, single, pair, graph_span = stage_schedule(short)

        def capped_graph(task, parent, exact, started, deadline):
            return graph_step(task, parent, exact, started, min(deadline, started + short))

        with (patch.object(v2_arms, 'stage_schedule',
                           lambda _: (alns, single, pair, short + graph_span)),
              patch.object(v2_arms, 'graph_step', capped_graph)):
            return run(task, initial, seed, seconds, arm, prepared, started=started)

    with patch.object(v2_arms, 'run', run_arm):
        core.work(output, cpu)


def contrast(rows, reference):
    days = sorted({row['case'] for row in rows})
    by_day = {day: fmean(row['arms']['v2']['U'] - row['arms'][reference]['U']
                         for row in rows if row['case'] == day) for day in days}
    signs = Counter('wins' if value > core.EPS else 'losses' if value < -core.EPS else 'ties'
                    for value in by_day.values())
    return dict(delta_U=fmean(by_day.values()), by_day=by_day,
                **{key: signs[key] for key in ('wins', 'ties', 'losses')})


def audit(output, receipt):
    plan = core.read(output / 'plan.json')
    expected = plan_tasks(plan['cpus'], plan['smoke'])
    names = {path.stem for path in (output / 'blocks').glob('*.json')}
    if plan != expected or names != {row['key'] for row in plan['blocks']}:
        raise ValueError('Expected both budgets on each registered development day and seed')
    short, long = plan['budgets_s']
    task_type, _ = core.task_module()
    records = []
    for block in plan['blocks']:
        row = core.read(output / 'blocks' / f"{block['key']}.json")
        task = task_type(block['case'])
        initial = core.fleet(task.initial())
        u0 = task.evaluate(initial, audit=True)['net_benefit_U']
        if (any(row[key] != value for key, value in block.items()) or row['identity'] != task.identity()
                or core.fleet(row['initial_routes']) != initial or set(row['arms']) != set(core.ARMS)):
            raise ValueError(f"Paired initial or method identity differs in {block['key']}")
        core.within(row['initial_U'], u0, 'Common initial objective differs')
        scored = {}
        for arm, result in row['arms'].items():
            item = core.audit_arm(task, block, arm, result, initial, u0)
            if arm == 'v2':
                cutoffs = (45, 56, 58, 59.2) if short == 60 else (2.4, 2.9, 3.2, 3.65)
                for phase, cutoff in zip(('alns', 'single', 'pair', 'triple'), cutoffs):
                    core.within(result['telemetry'][phase + '_cutoff_s'], cutoff, 'V2 stage cutoff differs')
                if any(event['elapsed_s'] > short for event in result['history'] if event['origin'] == 'two_layer'):
                    raise ValueError('The two-layer search accepted beyond its unchanged cutoff')
            item['U_at_short'] = next(event['U'] for event in reversed(result['history'])
                                      if event['elapsed_s'] <= short)
            item['managed_wall_s'] = result['managed_wall_s']
            scored[arm] = item
        records.append(dict(block, arms=scored))
        print(f"{len(records)}/{len(plan['blocks'])} blocks independently replayed", flush=True)

    items = [item for row in records for item in row['arms'].values()]
    by_budget = {cap: {reference: contrast([row for row in records if row['seconds'] == cap], reference)
                       for reference in ('v1', 'alns60')} for cap in (short, long)}
    long_rows = [row for row in records if row['seconds'] == long]
    gains = {}
    for arm in core.ARMS:
        values = [row['arms'][arm] for row in long_rows]
        deltas = [value['U'] - value['U_at_short'] for value in values]
        gains[arm] = dict(delta_U=fmean(deltas), improved_runs=sum(d > core.EPS for d in deltas),
                          runs=len(deltas), mean_wall_s=fmean(value['managed_wall_s'] for value in values),
                          max_wall_s=max(value['managed_wall_s'] for value in values))
    core.write(receipt, dict(status='PASS', smoke=plan['smoke'], blocks=len(records), endpoints=len(items),
                             strict_states=sum(item['strict_states'] for item in items),
                             strict_routes=sum(item['strict_routes'] for item in items),
                             max_error_U=max(item['max_error_U'] for item in items),
                             by_budget=by_budget, within_long_runs=gains, records=records))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    args = parser.parse_args()
    core.__file__ = __file__
    core.tasks = plan_tasks
    if args.worker is not None:
        work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        core.batch(args.output, args.cpus, args.smoke)
