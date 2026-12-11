"""Recompute each saved development endpoint from the original Windows order files."""

from argparse import ArgumentParser
from pathlib import Path

from ablation_runner import ARMS, contrasts, core, SEEDS


def audit(directory, receipt):
    summary = core.read(directory/'formal01/summary.json')
    plan = core.read(directory/'formal01/plan.json')
    if ((summary['status'], summary['endpoints'], plan['confirmation_days_used']) != ('PASS', 150, 0)
            or (directory/'batch.exit').read_text().strip() != '0'):
        raise ValueError('Expected the complete audited development-only ablation')
    task_type, entries = core.task_module()
    rows = []
    maximum = 0.0
    for block in plan['blocks']:
        task = task_type(block['case'])
        common = core.fleet(task.initial())
        u0 = task.evaluate(common, audit=True)['net_benefit_U']
        row = core.read(directory/'formal01/blocks'/f"{block['key']}.json")
        if task.identity() != row['identity'] or core.fleet(row['initial_routes']) != common:
            raise ValueError(f"Local input or common fleet differs for {block['key']}")
        scored = {}
        for arm in ARMS:
            saved = row['arms'][arm]
            if core.fleet(saved['initial_routes']) != common or saved['cpu_affinity'] != [block['cpu']]:
                raise ValueError('Saved paired initial fleet or physical lane differs')
            core.within(saved['initial_U'], u0, 'Initial objective differs')
            value = task.evaluate(saved['routes'], audit=True)['net_benefit_U']
            core.within(saved['U'], value, 'Terminal objective differs')
            maximum = max(maximum, abs(saved['U']-value))
            scored[arm] = dict(U=value)
        rows.append(dict(block, arms=scored))
    if {(r['case'],r['seed']) for r in rows} != {(c,s) for c in entries for s in SEEDS}:
        raise ValueError('Unexpected cases or seeds in the returned development matrix')
    delta = contrasts(rows)
    for key,row in delta.items():
        core.within(row['delta_U'], summary['contrasts'][key]['delta_U'], 'Paired mean differs')
    core.write(receipt, dict(status='PASS', endpoints=150, max_error_U=maximum, contrasts=delta, records=rows))
    print(f'150 local development endpoints audited; maximum error {maximum:.3g} U.')


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--input', required=True, type=Path)
    p.add_argument('--receipt', required=True, type=Path)
    args = p.parse_args()
    audit(args.input, args.receipt)
