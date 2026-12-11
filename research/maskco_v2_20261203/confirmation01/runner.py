"""Apply the unchanged round142 workers and trajectory auditor to the frozen confirmation manifest."""

from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
import importlib.util

spec = importlib.util.spec_from_file_location('round142_runner', HERE.parent / 'round142/runner.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
original_tasks = core.task_module


def frozen():
    return core.read(HERE / 'LOCK.json')


@lru_cache(maxsize=1)
def entries():
    manifest = core.read(HERE.parent / 'data/vrppdl_manifest.json')
    data = {r['case']: r for r in manifest['cases'] if r['role'] == 'confirmation'}
    if data != frozen()['confirmation_entries'] or Counter(r['country'] for r in data.values()) != {'BE': 9, 'NL': 9}:
        raise ValueError('Confirmation entries differ from the frozen register')
    return data


def task_module():
    task_type, _ = original_tasks()
    import admission_dev

    class FreightConfirmationTask(task_type):
        def __init__(self, case):
            with patch.object(admission_dev, 'development_entries', entries):
                super().__init__(case)
            self.role = 'confirmation'

    return FreightConfirmationTask, entries()


def admission(receipt):
    task_type, daily = task_module()
    from admission_dev import admit

    results = {case: admit(task_type(case)) for case in sorted(daily)}
    status = 'PASS' if all(result['status'] == 'PASS' for result in results.values()) else 'FAIL'
    core.write(receipt, dict(status=status, cases=results, singleton_checks=100 * len(results)))
    if status != 'PASS':
        raise ValueError('At least one registered confirmation input failed admission')


def audit(output, receipt):
    plan = core.read(output / 'plan.json')
    if plan['smoke']:
        return core.audit_run(output, receipt)
    locked = frozen()
    task_type, daily = task_module()
    canonical = core.tasks(plan['cpus'], False)
    if plan != {**canonical, 'arms': list(core.ARMS), 'confirmation_days_used': 18}:
        raise ValueError('Saved confirmation plan differs from the frozen 54 blocks')
    expected = {f'{case}_{seed}' for case in daily for seed in locked['seeds']}
    if {p.stem for p in (output / 'blocks').glob('*.json')} != expected:
        raise ValueError('Expected all 54 blocks once')
    records = []
    for block in plan['blocks']:
        row = core.read(output / 'blocks' / f"{block['key']}.json")
        task = task_type(block['case'])
        common = core.fleet(task.initial())
        u0 = task.evaluate(common, audit=True)['net_benefit_U']
        if any(row[key] != value for key, value in block.items()) or row['identity'] != task.identity() \
                or core.fleet(row['initial_routes']) != common or set(row['arms']) != set(core.ARMS):
            raise ValueError(f'Source, initial, or pairing differs for {block["key"]}')
        core.within(row['initial_U'], u0, 'Common initial objective differs')
        arms = {arm: core.audit_arm(task, block, arm, row['arms'][arm], common, u0) for arm in core.ARMS}
        records.append(dict(block, arms=arms))
        print(f'{len(records)}/54 blocks independently replayed', flush=True)
    items = [a for r in records for a in r['arms'].values()]
    contrasts = core.contrasts(records)
    core.write(receipt, dict(status='PASS', smoke=False, blocks=len(records), endpoints=len(items),
                             strict_states=sum(x['strict_states'] for x in items),
                             strict_routes=sum(x['strict_routes'] for x in items),
                             max_error_U=max(x['max_error_U'] for x in items), records=records,
                             contrasts=contrasts, dual_advantage=all(r['interval_95_U'][0] > 0 for r in contrasts.values())))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--admit', type=Path)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    args = parser.parse_args()
    locked = frozen()
    if args.admit is not None:
        admission(args.admit)
        return
    child = args.worker is not None or args.audit is not None
    smoke = core.read(args.output / 'plan.json')['smoke'] if child else args.smoke
    if not smoke:
        core.task_module = task_module
        core.SEEDS = locked['seeds']
        core.ARM_ORDER_SEED = locked['arm_order_seed']
        core.BOOTSTRAP_SEED = locked['bootstrap_seed']
    original_plan = core.tasks

    if args.worker is not None:
        core.work(args.output, args.worker)
    elif args.audit is not None:
        audit(args.output, args.audit)
    else:
        if not smoke and core.read(HERE / 'linux_admission.json')['status'] != 'PASS':
            raise ValueError('Frozen confirmation input admission did not pass')

        def plan(cpus, short):
            value = original_plan(cpus, short)
            value['confirmation_days_used'] = 0 if short else 18
            return value

        core.tasks = plan
        core.__file__ = __file__
        core.batch(args.output, args.cpus, smoke)


if __name__ == '__main__':
    main()
