"""Run and independently audit the registered 60-second development ablations."""

from argparse import ArgumentParser
from collections import Counter
import importlib.util
from pathlib import Path
from statistics import fmean
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
spec = importlib.util.spec_from_file_location('round142_runner', HERE.parent / 'round142/runner.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
ARMS = ('v1', 'v2', 'v1_prefix', 'earlier_suffix', 'one_layer')
SEEDS = (72951, 72952, 72953)


def audit_arm(task, block, arm, row, common, u0):
    if arm == 'v1_prefix':
        prefix = row['prefix_v1']
        cutoff = 45.0 if block['seconds'] == 60 else 2.4
        if (prefix['method'] != 'ORDER_SPLIT' or prefix['forwards'] < 1 or row['graph'] is None or
                not 0 <= prefix['selected_s'] <= cutoff + core.EPS or
                abs(prefix['cutoff_s'] - cutoff) > core.EPS or
                any(e['elapsed_s'] > cutoff + core.EPS for e in row['history'] if e['origin'] == 'v1_prefix')):
            raise ValueError('Frozen native prefix or handoff clock differs')
        # The round142 native auditor checks full states without requiring ALNS walk events.
        return core.audit_arm(task, block, 'v1', dict(row, method=prefix['method'], forwards=prefix['forwards']), common, u0)
    if arm == 'earlier_suffix' and row['telemetry']['alns_cutoff_s'] != block['seconds']/2:
        raise ValueError('The fixed half-budget ALNS handoff differs')
    if arm == 'one_layer' and row['graph']['layers'] != 1:
        raise ValueError('The single-layer control did not execute its registered graph')
    return core.audit_arm(task, block, 'v1' if arm == 'v1' else 'v2', row, common, u0)


def contrasts(records):
    import numpy as np

    rng = np.random.default_rng(72955)
    days = sorted({r['case'] for r in records})
    by_day = {case: (next(r['country'] for r in records if r['case'] == case),
                     {arm: fmean(r['arms'][arm]['U'] for r in records if r['case'] == case) for arm in ARMS}) for case in days}
    comparisons = [(arm, 'v2') for arm in ARMS if arm != 'v2'] + [(arm, 'v1') for arm in ARMS[1:]]
    out = {}
    for candidate, reference in comparisons:
        deltas = {case: values[candidate]-values[reference] for case, (_, values) in by_day.items()}
        nation = {n: [deltas[c] for c, (country, _) in by_day.items() if country == n] for n in ('BE', 'NL')}
        draws = [rng.choice(v, size=(10000, len(v)), replace=True).mean(axis=1) for v in nation.values()]
        wins = Counter('win' if x > core.EPS else 'loss' if x < -core.EPS else 'tie' for x in deltas.values())
        out[f'{candidate}_minus_{reference}'] = dict(delta_U=fmean(map(fmean, nation.values())),
            interval_95_U=np.percentile((draws[0]+draws[1])/2, [2.5,97.5]).tolist(),
            country_delta_U={n:fmean(d) for n,d in nation.items()}, day_wins=wins['win'], day_ties=wins['tie'],
            day_losses=wins['loss'], by_day=deltas)
    return out


def audit(output, receipt):
    plan = core.read(output/'plan.json')
    task_type, entries = core.task_module()
    expected = 2 if plan['smoke'] else 30
    names = {path.stem for path in (output/'blocks').glob('*.json')}
    if len(plan['blocks']) != expected or names != {b['key'] for b in plan['blocks']}:
        raise ValueError('Expected the complete paired development panel')
    if not plan['smoke'] and {(b['case'], b['seed']) for b in plan['blocks']} != {(c,s) for c in entries for s in SEEDS}:
        raise ValueError('Original ten development days or fixed seeds differ')
    records = []
    for block in plan['blocks']:
        row = core.read(output/'blocks'/f"{block['key']}.json")
        task = task_type(block['case'])
        common = core.fleet(task.initial())
        u0 = task.evaluate(common, audit=True)['net_benefit_U']
        if any(row[k] != v for k, v in block.items()) or row['identity'] != task.identity() or \
                core.fleet(row['initial_routes']) != common or set(row['arms']) != set(ARMS):
            raise ValueError(f"Source or paired identity differs for {block['key']}")
        core.within(row['initial_U'], u0, 'Common initial objective differs')
        scored = {arm: audit_arm(task, block, arm, row['arms'][arm], common, u0) for arm in ARMS}
        records.append(dict(block, arms=scored))
        print(f'{len(records)}/{expected} blocks independently replayed', flush=True)
    items = [v for r in records for v in r['arms'].values()]
    core.write(receipt, dict(status='PASS', smoke=plan['smoke'], blocks=expected, endpoints=len(items),
                             strict_states=sum(a['strict_states'] for a in items),
                             strict_routes=sum(a['strict_routes'] for a in items),
                             max_error_U=max(a['max_error_U'] for a in items), records=records,
                             contrasts=None if plan['smoke'] else contrasts(records)))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    args = parser.parse_args()
    core.SEEDS = SEEDS
    core.ARMS = ARMS
    core.ARM_ORDER_SEED = 72954
    core.__file__ = __file__
    if args.worker is not None:
        # Set hardware affinity before importing any numeric solver backend.
        import os
        os.sched_setaffinity(0, {args.worker})
        core.task_module()
        import variants
        with patch.dict(sys.modules, {'v2_arms': variants}):
            core.work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        core.batch(args.output, args.cpus, args.smoke)


if __name__ == '__main__':
    main()
