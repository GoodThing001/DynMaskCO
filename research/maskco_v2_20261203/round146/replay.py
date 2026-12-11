"""Test the route pool on the archived development ALNS walk before testing it online."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
from runner import fleet, read, task_module, within, write

from recombine import ALLOWANCE, EPS, recombine, remember, warm


def replay(output):
    formal = HERE.parent / 'round142/formal_return01/formal01'
    plan = read(formal / 'plan.json')
    audit = read(formal / 'summary.json')
    if audit['status'] != 'PASS' or audit['endpoints'] != 90 or len(plan['blocks']) != 30:
        raise ValueError('Expected the audited original 30 development trajectories')
    task_type, _ = task_module()
    warm()
    results = []
    for block in plan['blocks']:
        task = task_type(block['case'])
        row = read(formal / 'blocks' / f"{block['key']}.json")
        arm = row['arms']['v2']
        if row['identity'] != task.identity() or arm['telemetry']['alns_cutoff_s'] != 45:
            raise ValueError('Expected the fixed, strictly evaluated first 45 seconds')
        base = [event for event in arm['history'] if event['origin'] in ('initial', 'alns')][-1]
        parent = fleet(base['routes'])
        within(task.evaluate(parent, audit=True)['net_benefit_U'], base['U'], 'Parent value differs')
        samples = {}
        for event in arm['accepted_current']:
            remember(samples, event['elapsed_s'], event['routes'])
        receipt = recombine(task, parent, base['U'], samples, perf_counter() + ALLOWANCE)
        selected = receipt['selected']
        if selected is not None:
            selected.pop('checked')
        results.append(dict(block, **receipt, gain_U=selected['U']-base['U'] if selected else 0.))
    days = {case: fmean(row['gain_U'] for row in results if row['case'] == case)
            for case in sorted({row['case'] for row in results})}
    hits = sum(gain > EPS for gain in days.values())
    mean = fmean(days.values())
    summary = dict(pairs=len(results), mean_gain_U=mean, improved_days=hits, by_day=days,
                   improved_parents=sum(row['gain_U'] > EPS for row in results),
                   median_paid_s=median(row['paid_s'] for row in results),
                   gate=mean >= 3 and hits >= 5, records=results)
    write(output, summary)
    print({key: value for key, value in summary.items() if key != 'records'})


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    replay(parser.parse_args().output)
