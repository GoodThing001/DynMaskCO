"""Independently check the returned endpoints using original GH and XTW inputs."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import fmean, median

from size_panel import projections
from runner import fleet, read, within, write


def evidence(model):
    result = {}
    for size_text, record in model['scale'].items():
        size = int(size_text)
        filtered = [b for b in model['records'] if b['N'] == size]
        deltas = {}
        durations = []
        for block in filtered:
            x, y = (block['arms'][a]['midpoint'] for a in ('economic_first', 'economic'))
            phases = dict(parent=x['parent_U']-y['parent_U'],
                          module=x['module_gain_U']-y['module_gain_U'],
                          continuation=x['continued_gain_U']-y['continued_gain_U'])
            deltas.setdefault(block['source'], []).append(phases)
            durations.append(x['resumed_s']-x['opened_s'])
        phases = {name: fmean(fmean(d[name] for d in group) for group in deltas.values())
                  for name in ('parent', 'module', 'continuation')}
        within(sum(phases.values()), record['contrasts']['economic']['delta_U'],
               'Cross-scale phase differences do not recover the paired comparison')
        gate = {ref: (r['interval_U'][0] > 0 and min(r['by_source'].values()) > 0
                      and min(r['by_seed'].values()) > 0 and r.get('wins', 0) >= 5)
                for ref, r in record['contrasts'].items()}
        result[size] = dict(phase_delta_U=phases, median_intervention_wall_s=median(durations),
                            gate=gate, passes_both=all(gate.values()))
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('returned', type=Path)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    returned, receipt = args.returned, args.receipt
    model = read(returned / 'formal01/summary.json')
    if (model['status'] != 'PASS' or model['endpoints'] != 96
            or (returned / 'batch.exit').read_text().strip() != '0'):
        raise ValueError('Scale result or exit status is incomplete')

    cases = {row['case']: (row, task) for row, task in projections()}
    checks, error = 0, 0.
    for block in model['records']:
        row, task = cases[block['case']]
        raw = read(returned / 'formal01/blocks' / f"{block['key']}.json")
        if raw['provenance'] != row['original'] or fleet(raw['initial_routes']) != row['initial_routes']:
            raise ValueError('Projection provenance or common initial differs from the original data')
        within(raw['initial_U'], row['initial_U'], 'Initial objective differs on original data')
        for arm in raw['arms'].values():
            actual = task.evaluate(arm['routes'], audit=True)['net_benefit_U']
            within(actual, arm['U'], 'Terminal objective differs on original data')
            checks += 1
            error = max(error, abs(actual - arm['U']))
    if checks != model['endpoints']:
        raise ValueError('Scale endpoint check is incomplete')
    write(receipt, dict(status='PASS', endpoints=checks, max_error_U=error, scale=evidence(model)))
    print(f'{checks} independent original-data endpoints, maximum error {error:g} U')


if __name__ == '__main__':
    main()
