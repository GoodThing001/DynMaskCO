"""Recompute the delivered Linux endpoints from the original local order files."""

import argparse
from pathlib import Path

from runner import ARMS, contrasts, fleet, read, task_module, within, write


def audit(directory, receipt):
    summary = read(directory / 'summary.json')
    plan = read(directory / 'plan.json')
    if (summary['status'], summary['endpoints'], plan['smoke'], len(plan['blocks'])) != ('PASS', 90, False, 30):
        raise ValueError('Require the original audited ninety-endpoint Linux matrix')
    task_type, _ = task_module()
    error_max = 0.0
    rows = []
    for block in plan['blocks']:
        row = read(directory / 'blocks' / f"{block['key']}.json")
        task = task_type(block['case'])
        initial = fleet(task.initial())
        initial_u = task.evaluate(initial, audit=True)['net_benefit_U']
        if task.identity() != row['identity'] or fleet(row['initial_routes']) != initial:
            raise ValueError(f'Source identity or original initial fleet differs: {block["key"]}')
        values = {}
        for arm in ARMS:
            result = row['arms'][arm]
            if fleet(result['initial_routes']) != initial:
                raise ValueError('Endpoint does not share the original ordered initial fleet')
            within(result['initial_U'], initial_u, 'Initial objective differs in local replay')
            terminal = task.evaluate(result['routes'], audit=True)
            value = terminal['net_benefit_U']
            within(result['U'], value, 'Endpoint objective differs in local replay')
            error_max = max(error_max, abs(value - result['U']))
            values[arm] = {'U': value, 'used_vehicles': terminal['used_vehicles'],
                           'distance_km': terminal['distance_km'], 'quality_loss_value_U': terminal['quality_loss_value_U'],
                           'refrigeration_cost_U': terminal['refrigeration_cost_U']}
        rows.append(dict(block, arms=values))
    observed = contrasts(rows)
    for reference, metrics in observed.items():
        within(metrics['equal_country_delta_U'], summary['contrasts'][reference]['equal_country_delta_U'],
               'Local paired comparison differs')
    result = dict(status='PASS', endpoints=len(rows)*len(ARMS), maximum_error_U=error_max,
                  contrasts=observed, records=rows)
    write(receipt, result)
    print(f'Local original-source endpoint audit passed: {result["endpoints"]}, max error {error_max:.3g} U')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    audit(args.input, args.receipt)
