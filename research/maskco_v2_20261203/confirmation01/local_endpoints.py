"""Recompute the confirmation endpoints on the original local order files."""

from argparse import ArgumentParser
from pathlib import Path

from runner import core, frozen, task_module


def audit(directory, receipt):
    audit = core.read(directory / 'formal01/summary.json')
    plan = core.read(directory / 'formal01/plan.json')
    locked = frozen()
    if ((audit['status'], audit['endpoints'], plan['confirmation_days_used'], len(plan['blocks']))
            != ('PASS', 162, 18, 54) or (directory / 'batch.exit').read_text().strip() != '0'):
        raise ValueError('Require the complete independent Linux confirmation')
    local_admission = core.read(Path(__file__).with_name('local_admission01.json'))['cases']
    linux_admission = core.read(directory / 'linux_admission.json')['cases']
    task_type, entries = task_module()
    error_max = 0.0
    rows = []
    for block in plan['blocks']:
        task = task_type(block['case'])
        common = core.fleet(task.initial())
        initial_u = task.evaluate(common, audit=True)['net_benefit_U']
        for admission in (local_admission, linux_admission):
            admitted = admission[block['case']]
            if task.identity() != admitted['case_identity'] or common != core.fleet(admitted['initial_routes']):
                raise ValueError('Original input admission or shared initializer differs')
            core.within(admitted['initial_audit']['net_benefit_U'], initial_u, 'Initial admitted objective differs')
        row = core.read(directory / 'formal01/blocks' / f"{block['key']}.json")
        if row['identity'] != task.identity() or core.fleet(row['initial_routes']) != common:
            raise ValueError(f'Block source or common ordered initial differs: {block["key"]}')
        values = {}
        for arm in core.ARMS:
            result = row['arms'][arm]
            if core.fleet(result['initial_routes']) != common:
                raise ValueError('Saved arm has a different initial fleet')
            terminal = task.evaluate(result['routes'], audit=True)
            core.within(result['U'], terminal['net_benefit_U'], 'Saved endpoint value differs')
            core.within(result['initial_U'], initial_u, 'Saved initial value differs')
            error_max = max(error_max, abs(result['U'] - terminal['net_benefit_U']))
            values[arm] = dict(U=terminal['net_benefit_U'], used_vehicles=terminal['used_vehicles'],
                               distance_km=terminal['distance_km'], quality_loss_value_U=terminal['quality_loss_value_U'],
                               refrigeration_cost_U=terminal['refrigeration_cost_U'])
        rows.append(dict(block, arms=values))
    if {(r['case'], r['seed']) for r in rows} != {(case, seed) for case in entries for seed in locked['seeds']}:
        raise ValueError('Confirmation scope or seeds differ from the lock')
    core.BOOTSTRAP_SEED = locked['bootstrap_seed']
    summary = core.contrasts(rows)
    for arm in ('v1', 'alns60'):
        core.within(summary[arm]['equal_country_delta_U'], audit['contrasts'][arm]['equal_country_delta_U'], 'Local paired mean differs')
    core.write(receipt, dict(status='PASS', endpoints=162, maximum_error_U=error_max, contrasts=summary, records=rows))
    print(f'162 independently recomputed endpoints, maximum error {error_max:.3g} U.')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    audit(args.input, args.receipt)
