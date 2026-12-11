"""Compare the route-pool handoff to the three registered 60-second arms."""

from argparse import ArgumentParser
from collections import Counter
from functools import partial
from pathlib import Path
from statistics import fmean
import os
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
import runner as core

from recombine import ALLOWANCE, recombine, remember, warm

ARMS = ('v1', 'v2', 'alns60', 'pool')
SEEDS = (72967, 72968)


def execute(base_run, task, initial, seed, seconds, arm, prepared, *, started):
    import alns
    import v2_arms as base

    if arm != 'pool':
        return base_run(task, initial, seed, seconds, arm, prepared, started=started)
    phase_cutoff = base.stage_schedule(seconds)[0]
    samples = {}
    info = {}
    refine = base.core.staged.refine

    def capture(callback):
        def record(candidate, rng):
            callback(candidate, rng)
            elapsed = perf_counter() - started
            if elapsed <= phase_cutoff:
                remember(samples, elapsed, candidate.routes)
        return record

    class PoolALNS(alns.ALNS):
        def on_best(self, callback):
            super().on_best(capture(callback))

        def on_better(self, callback):
            super().on_better(capture(callback))

        def on_accept(self, callback):
            super().on_accept(capture(callback))

    def with_pool(current, parent, value, model, policy, origin, single_deadline):
        opened = perf_counter()
        cutoff = min(single_deadline, opened + (ALLOWANCE if seconds == 60 else .25))
        info.update(recombine(current, parent, value, samples, cutoff),
                    opened_s=opened-origin, cutoff_s=cutoff-origin)
        best = info.pop('selected')
        if best is None:
            info['selected_s'] = None
            return refine(current, parent, value, model, policy, origin, single_deadline)

        info['selected_s'] = best['checked'] - origin
        result = refine(current, best['routes'], best['U'], model, policy, origin, single_deadline)
        result['history'].insert(0, dict(routes=best['routes'], U=best['U'],
                                        global_elapsed_s=info['selected_s']))
        return result

    with patch.object(alns, 'ALNS', PoolALNS), patch.object(base.core.staged, 'refine', with_pool):
        result = base_run(task, initial, seed, seconds, 'v2', prepared, started=started)
    for event in result['history']:
        if event['origin'] == 'single' and event['elapsed_s'] == info['selected_s']:
            event['origin'] = 'pool'
    return dict(result, pool=info)


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    core.task_module()
    import v2_arms

    warm()
    with patch.object(v2_arms, 'run', partial(execute, v2_arms.run)):
        core.work(output, cpu)


def verify_pool(task, block, result):
    info = result['pool']
    prefix = [e for e in result['history'] if e['origin'] in ('initial', 'alns')]
    handoff = prefix[-1]
    core.within(info['parent_U'], handoff['U'], 'Pool did not start from the ALNS incumbent')
    allowance = ALLOWANCE if block['seconds'] == 60 else .25
    if (not 0 <= info['paid_s'] or info['cutoff_s'] > info['opened_s'] + allowance + core.EPS
            or info['cutoff_s'] > result['telemetry']['single_cutoff_s']
            or info['opened_s'] < handoff['elapsed_s']):
        raise ValueError('Pool exceeded its registered acceptance window')
    accepted = [e for e in result['history'] if e['origin'] == 'pool']
    if (len(accepted) != (info['selected_s'] is not None) or not 0 < info['columns'] <= info['routes_examined'] <= 512):
        raise ValueError('Pool receipt and execution trace differ')
    if accepted:
        event = accepted[0]
        pool = set(core.fleet(handoff['routes']))
        for state in result['accepted_current']:
            pool.update(core.fleet(state['routes']))
        if (event['elapsed_s'] != info['selected_s'] or event['elapsed_s'] > info['cutoff_s']
                or not set(core.fleet(event['routes'])) <= pool or event['U'] <= info['parent_U'] + core.EPS):
            raise ValueError('Pool accepted a late, unobserved or non-improving route combination')
        core.within(task.evaluate(event['routes'], audit=True)['net_benefit_U'], info['checked_U'],
                    'Pool solution differs from its strict objective')
    return info['checked_U'] - handoff['U'] if accepted else 0.


def contrasts(records):
    import numpy as np

    days = {row['case']: row['country'] for row in records}
    rng = np.random.default_rng(72970)
    output = {}
    for reference in ('v2', 'v1', 'alns60'):
        delta = {day: fmean(row['arms']['pool']['U']-row['arms'][reference]['U']
                           for row in records if row['case'] == day) for day in sorted(days)}
        by_country = {country: [d for day, d in delta.items() if days[day] == country] for country in ('BE', 'NL')}
        draws = [rng.choice(values, size=(10000, len(values)), replace=True).mean(axis=1)
                 for values in by_country.values()]
        signs = Counter('wins' if d > core.EPS else 'losses' if d < -core.EPS else 'ties' for d in delta.values())
        output[reference] = dict(delta_U=fmean(map(fmean, by_country.values())), by_day=delta,
                                 by_country={country: fmean(v) for country, v in by_country.items()},
                                 interval_U=np.percentile((draws[0]+draws[1])/2, [2.5, 97.5]).tolist(),
                                 **{key: signs[key] for key in ('wins', 'ties', 'losses')})
    return output


def audit(output, receipt):
    plan = core.read(output / 'plan.json')
    expected = core.tasks(plan['cpus'], plan['smoke'])
    if (plan != dict(expected, arms=list(ARMS)) or
            {path.stem for path in (output/'blocks').glob('*.json')} != {row['key'] for row in plan['blocks']}):
        raise ValueError('Expected the complete registered 60-second development panel')
    task_type, _ = core.task_module()
    records = []
    for block in plan['blocks']:
        row = core.read(output / 'blocks' / f"{block['key']}.json")
        task = task_type(block['case'])
        common = core.fleet(task.initial())
        u0 = task.evaluate(common, audit=True)['net_benefit_U']
        if (any(row[key] != value for key, value in block.items()) or row['identity'] != task.identity()
                or core.fleet(row['initial_routes']) != common or set(row['arms']) != set(ARMS)):
            raise ValueError(f"Source or paired identity differs in {block['key']}")
        core.within(row['initial_U'], u0, 'Paired initial value differs')
        arms = {arm: core.audit_arm(task, block, 'v2' if arm == 'pool' else arm, saved, common, u0)
                for arm, saved in row['arms'].items()}
        pool_gain = verify_pool(task, block, row['arms']['pool'])
        records.append(dict(block, arms=arms, pool_gain_U=pool_gain, pool=row['arms']['pool']['pool']))
        print(f"{len(records)}/{len(plan['blocks'])} blocks independently replayed", flush=True)

    items = [arm for row in records for arm in row['arms'].values()]
    delta = contrasts(records)
    base = delta['v2']
    gate = (not plan['smoke'] and base['delta_U'] >= 3 and base['wins'] >= 6
            and min(base['by_country'].values()) > 0)
    core.write(receipt, dict(status='PASS', smoke=plan['smoke'], blocks=len(records), endpoints=len(items),
                             strict_states=sum(a['strict_states'] for a in items),
                             strict_routes=sum(a['strict_routes'] for a in items),
                             max_error_U=max(a['max_error_U'] for a in items),
                             pool_accepted=sum(r['pool_gain_U']>core.EPS for r in records),
                             mean_pool_gain_U=fmean(r['pool_gain_U'] for r in records),
                             contrasts=delta, gate=gate, records=records))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    core.ARMS, core.SEEDS, core.ARM_ORDER_SEED = ARMS, SEEDS, 72969
    core.__file__ = __file__
    if args.worker is not None:
        work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        core.batch(args.output, args.cpus, args.smoke)
