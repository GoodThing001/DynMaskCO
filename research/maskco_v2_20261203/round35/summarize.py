"""Independently audit and summarize the fixed 12-endpoint online matrix."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'data'))
from admission_dev import FreightDevTask

ARMS = ('native', 'distance_regret', 'economic_regret')
DAYS = ('be_fr', 'be_mo', 'nl_fr', 'nl_mo')
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def summarize(folder):
    completion = read(folder / 'complete.json')
    if completion != dict(status='COMPLETE', endpoints=12, smoke=False):
        raise ValueError('Expected the completed 12-endpoint matrix')
    cases, total, maximum = {}, 0, 0.0
    for day in DAYS:
        case = f'vrppdl_{day}_2_f_p100'
        task = FreightDevTask(case)
        initial = task.initial()
        cases[day] = {}
        for arm in ARMS:
            endpoint = read(folder / f'{case}_{arm}.json')
            history = endpoint['history']
            if not history or tuple(map(tuple, history[0]['routes'])) != initial or endpoint['selected_s'] > 60:
                raise ValueError(f'Initial solution or selected clock differs: {day} {arm}')
            for event in history:
                fresh = task.evaluate(event['routes'], audit=True)['net_benefit_U']
                maximum = max(maximum, abs(fresh - event['score']['net_benefit_U']))
                if maximum > EPS or not 0 <= event['elapsed_s'] <= 60:
                    raise ValueError(f'Failed independent accept audit: {day} {arm}')
                total += 1
            if endpoint['routes'] != history[-1]['routes'] or abs(endpoint['U'] - history[-1]['score']['net_benefit_U']) > EPS:
                raise ValueError(f'Selected incumbent differs: {day} {arm}')
            greedy, regret = endpoint['repair_counts']
            cases[day][arm] = dict(U=endpoint['U'], first_improvement_s=history[1]['elapsed_s'] if len(history) > 1 else None,
                forward_s=endpoint['forward_s'], forwards=endpoint['forwards'], split_orders=endpoint['split_orders'],
                greedy_iterations=greedy[0], regret_iterations=regret[0], regret_priority_s=regret[2]/1e9,
                accepted_reconstructions=greedy[1]+regret[1], total_reconstructions=greedy[0]+regret[0])
    contrasts = {}
    for arm in ARMS[:2]:
        values = {day: rows['economic_regret']['U'] - rows[arm]['U'] for day, rows in cases.items()}
        contrasts[arm] = dict(mean_U=fmean(values.values()), by_day=values,
                             wins=sum(v > EPS for v in values.values()), losses=sum(v < -EPS for v in values.values()))
    report = dict(status='PASS', endpoints=12, accepted_history_audits=total, max_error_U=maximum,
                  seconds=60, cases=cases, economic_minus=contrasts)
    with (folder / 'independent_summary.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(json.dumps(contrasts))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    summarize(parser.parse_args().folder)
