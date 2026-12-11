"""Recompute paired terminal scores from the original GH and XTW projections."""

from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round153'))
from local_check import evidence
from runner import fleet, read, within, write
from size_panel import projections


def main():
    returned = HERE / 'return01'
    formal = returned / 'formal01'
    summary = read(formal / 'recovered_summary.json')
    if (summary['status'] != 'PASS' or summary['endpoints'] != 96
            or (returned / 'recovery_audit.exit').read_text().strip() != '0'):
        raise ValueError('The independent recovered audit is incomplete')
    sources = {r['case']: (r, t) for r, t in projections()}
    counts, error = 0, 0.
    records = {200: [], 500: []}
    for block in summary['records']:
        row, task = sources[block['case']]
        raw = read(formal / 'blocks' / f"{block['key']}.json")
        initial = row['initial_routes']
        if (raw['provenance'] != row['original'] or fleet(raw['initial_routes']) != initial
                or set(raw['arms']) != set(block['arms'])):
            raise ValueError('Original projection or the documented paired start differs')
        for arm, result in raw['arms'].items():
            if fleet(result['initial_routes']) != initial or result['cpu_affinity'] != [block['cpu']]:
                raise ValueError('Original paired solution or CPU differs')
            value = task.evaluate(result['routes'], audit=True)['net_benefit_U']
            within(value, result['U'], 'Original-order terminal objective differs')
            within(value, block['arms'][arm]['U'], 'The independently audited terminal objective differs')
            counts += 1
            error = max(error, abs(value-result['U']))
        records[block['N']].append(raw)
    if counts != summary['endpoints']:
        raise ValueError('An original-order terminal score was missed')

    sizes = evidence(summary)
    for n, blocks in records.items():
        by_arm = {}
        for a in ('v1', 'economic', 'economic_first'):
            endpoints = [r['arms'][a] for r in blocks]
            midpoints = [r['midpoint'] for r in endpoints if 'midpoint' in r]
            detail = dict(repair_skipped=sum(r['iterations'] == 0 for r in endpoints),
                          max_native_elapsed_s=max(r['elapsed_s'] for r in endpoints),
                          max_selected_s=max(r['selected_s'] for r in endpoints))
            if midpoints:
                detail.update(economic_retained=sum(bool(m['economic']) for m in midpoints),
                              graph_accepted=sum(m['graph_accepted'] for m in midpoints),
                              graph_timeout=sum(m['graph_status'] in ('timeout', 'no_time') for m in midpoints),
                              module_wall_s=median(m['resumed_s']-m['opened_s'] for m in midpoints),
                              max_module_wall_s=max(m['resumed_s']-m['opened_s'] for m in midpoints))
            by_arm[a] = detail
        sizes[n]['by_arm'] = by_arm
    write(HERE/'local01.json', dict(status='PASS', endpoints=counts, max_error_U=error, scale=sizes))
    print(f'{counts} original-order endpoints checked, maximum error {error:g} U')


if __name__ == '__main__':
    main()
