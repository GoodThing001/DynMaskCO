"""Run and verify paid comparisons for equivalent native kernel acceleration in V1."""

from argparse import ArgumentParser
from collections import Counter
from copy import copy
from functools import partial
from pathlib import Path
from statistics import fmean
import os
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
import runner as core

import kernel
from qualify import qualify

ARMS = ('v1', 'cached', 'v2', 'alns60')
SEEDS = (72971, 72972)


def execute(base, library, task, initial, seed, seconds, arm, prepared, *, started):
    if arm != 'cached':
        return base(task, initial, seed, seconds, arm, prepared, started=started)
    import v1_native

    original = v1_native.prepare(task, initial)
    variant = copy(original)
    variant.library = library
    result = v1_native.run(task, initial, seed, seconds, variant)
    return dict(result, native_acceleration=True)


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    core.task_module()
    import v2_arms

    directory = output.parent / 'cache_build'
    if core.read(output / 'plan.json')['smoke']:
        frozen = HERE.parent/'round142/v1/masked_repair.cpp'
        original, cached = kernel.build(frozen, directory)
        receipt = output/'native_qualification.json'
        qualify(original, cached, HERE/'heat_cases.json', HERE/'heatmaps.npz', receipt)
        if not core.read(receipt)['gate']:
            raise ValueError('Fixed-work kernel did not meet the registered speed thresholds')
    library = kernel.load(directory/'cached.so')
    with patch.object(v2_arms, 'run', partial(execute, v2_arms.run, library)):
        core.work(output, cpu)


def contrasts(rows):
    import numpy as np

    days = {row['case']: row['country'] for row in rows}
    rng = np.random.default_rng(72974)
    results = {}
    for reference in ('v1', 'v2', 'alns60'):
        delta = {day: fmean(row['arms']['cached']['U']-row['arms'][reference]['U']
                           for row in rows if row['case'] == day) for day in sorted(days)}
        by_country = {country: [value for day, value in delta.items() if days[day] == country]
                      for country in ('BE', 'NL')}
        draws = [rng.choice(values, size=(10000,len(values)), replace=True).mean(axis=1)
                 for values in by_country.values()]
        counts = Counter('wins' if x>core.EPS else 'losses' if x<-core.EPS else 'ties' for x in delta.values())
        results[reference] = dict(delta_U=fmean(map(fmean, by_country.values())), by_day=delta,
                                  by_country={country:fmean(values) for country, values in by_country.items()},
                                  interval_U=np.percentile((draws[0]+draws[1])/2,[2.5,97.5]).tolist(),
                                  **{name:counts[name] for name in ('wins','ties','losses')})
    return results


def audit(output, receipt):
    plan = core.read(output/'plan.json')
    if (plan != dict(core.tasks(plan['cpus'],plan['smoke']), arms=list(ARMS)) or
            {q.stem for q in (output/'blocks').glob('*.json')} != {r['key'] for r in plan['blocks']}):
        raise ValueError('Expected the complete paired development panel')
    task_type, _ = core.task_module()
    records = []
    for block in plan['blocks']:
        row = core.read(output/'blocks'/f"{block['key']}.json")
        task = task_type(block['case'])
        initial = core.fleet(task.initial())
        u0 = task.evaluate(initial,audit=True)['net_benefit_U']
        if (any(row[k]!=v for k,v in block.items()) or row['identity']!=task.identity()
                or core.fleet(row['initial_routes'])!=initial or set(row['arms'])!=set(ARMS)
                or not row['arms']['cached']['native_acceleration']):
            raise ValueError('Different paired start, method or source identity')
        core.within(row['initial_U'], u0, 'Different paired initial objective')
        arms = {}
        for name, result in row['arms'].items():
            native = name in ('v1','cached')
            arms[name] = core.audit_arm(task, block, 'v1' if native else name, result, initial, u0)
            if native:
                arms[name].update({key:result[key] for key in ('forwards','iterations','native_route_requests')})
        records.append(dict(block,arms=arms))
        print(f"{len(records)}/{len(plan['blocks'])} blocks independently replayed",flush=True)
    stats = contrasts(records)
    primary = stats['v1']
    items = [arm for row in records for arm in row['arms'].values()]
    qualification = core.read(output.parent/'smoke01/native_qualification.json')
    core.write(receipt, dict(status='PASS',smoke=plan['smoke'],blocks=len(records),endpoints=len(items),
                             strict_states=sum(arm['strict_states'] for arm in items),
                             strict_routes=sum(arm['strict_routes'] for arm in items),
                             max_error_U=max(arm['max_error_U'] for arm in items),
                             native_qualification={k:v for k,v in qualification.items() if k!='records'},
                             contrasts=stats,gate=not plan['smoke'] and primary['delta_U']>=3 and
                             primary['wins']>=6 and min(primary['by_country'].values())>0,
                             records=records))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--cpus',type=int,nargs='+')
    parser.add_argument('--worker',type=int)
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    core.__file__=__file__
    core.ARMS,core.SEEDS,core.ARM_ORDER_SEED=ARMS,SEEDS,72973
    if args.worker is not None:
        work(args.output,args.worker)
    elif args.audit is not None:
        audit(args.output,args.audit)
    else:
        core.batch(args.output,args.cpus,args.smoke)
