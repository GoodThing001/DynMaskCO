"""Check whether a priced late pool can improve an archived 60-second incumbent."""

from pathlib import Path
from statistics import fmean
from time import perf_counter
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
from runner import EPS, fleet, read, task_module, within, write

from recombine import recombine, remember, warm

CAP, SWITCH = 60., 59.5


def main():
    formal = HERE.parent / 'round142/formal_return01/formal01'
    plan = read(formal / 'plan.json')
    summary = read(formal / 'summary.json')
    if summary['status'] != 'PASS' or summary['endpoints'] != 90 or len(plan['blocks']) != 30:
        raise ValueError('Expected the original development-only trajectories')
    task_type, _ = task_module()
    warm()
    records = []
    for block in plan['blocks']:
        task = task_type(block['case'])
        row = read(formal / 'blocks' / f"{block['key']}.json")
        arm = row['arms']['v2']
        if row['identity'] != task.identity() or arm['online_budget_s'] != CAP:
            raise ValueError('Different archived case or clock')
        available = [event for event in arm['history'] if event['elapsed_s'] <= SWITCH]
        parent = fleet(available[-1]['routes'])
        value = available[-1]['U']
        within(task.evaluate(parent, audit=True)['net_benefit_U'], value, 'Different late incumbent')
        within(task.evaluate(arm['routes'], audit=True)['net_benefit_U'], arm['U'], 'Different terminal incumbent')
        samples = {}
        for event in (*arm['accepted_current'], *available):
            if event['origin'] not in ('initial', 'alns'):
                remember(samples, event['elapsed_s'], event['routes'])
        pool = recombine(task, parent, value, samples, perf_counter() + CAP - SWITCH)
        selected = pool['selected']
        if selected is not None:
            selected.pop('checked')
        outer = (selected['U'] if selected else value) - arm['U']
        records.append(dict(block, **pool, terminal_U=arm['U'], delta_U=outer))
    by_day = {case: fmean(row['delta_U'] for row in records if row['case'] == case)
              for case in sorted({row['case'] for row in records})}
    by_country = {country:fmean(row['delta_U'] for row in records if row['country'] == country)
                  for country in ('BE', 'NL')}
    delta = fmean(by_day.values())
    improved = sum(value > EPS for value in by_day.values())
    out = dict(pairs=len(records), delta_U=delta, by_day=by_day, by_country=by_country,
               days_improved=improved, accepted=sum(row['selected'] is not None for row in records),
               gate=delta >= 3 and improved >= 5 and min(by_country.values()) > 0, records=records)
    write(HERE/'late_replay01.json',out)
    print({key:value for key,value in out.items() if key!='records'})


if __name__ == '__main__':
    main()
