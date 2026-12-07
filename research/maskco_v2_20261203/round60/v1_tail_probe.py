"""Measure strict tail opportunities at the 30 frozen native v1 endpoints."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / folder) for folder in ('round55', 'round52')]
from tail_frontier import core, proposals, read, write
from collect_actions import new_exact
import online_tail

SECONDS = 2.
EPS = 1e-6


def audit(task, row):
    check = task.evaluate(row['routes'], audit=True)
    if not check['independently_audited'] or abs(check['net_benefit_U']-row['U']) > EPS:
        raise ValueError('Native parent or appended incumbent differs under original audit')


def group(rows):
    days = defaultdict(list)
    for row in rows:
        days[row['case']].append(row['gain_U'])
    means = {case:fmean(gains) for case, gains in days.items()}
    countries = {country:fmean(gain for case,gain in means.items() if f'_{country}_' in case)
                 for country in ('be','nl') if any(f'_{country}_' in case for case in means)}
    return dict(endpoints=len(rows), day_gain_U=means, country_gain_U=countries,
                day_mean_gain_U=fmean(means.values()), positive_days=sum(u>EPS for u in means.values()))


def run(archive, output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    paths = sorted(archive.glob('*/v1.json'))
    records = [read(path) for path in paths]
    by_case = defaultdict(set)
    for row in records:
        if (row['method'], row['role'], row['status'], row['matched_seconds']) != (
                'ORDER_SPLIT', 'development', 'AUDITED', 60.) or not 0. <= row['selected_s'] <= 60.:
            raise ValueError('Expected an audited, matched native v1 development endpoint')
        by_case[row['case']].add(row['seed'])
    if len(records) != 30 or len(by_case) != 10 or any(v != {72318, 72319, 72320} for v in by_case.values()):
        raise ValueError('Expected all native v1 development days and their three seeds')
    output.mkdir(parents=True, exist_ok=False)
    began = perf_counter()
    task = core.staged.FreightDevTask(records[0]['case'])
    warm_routes = tuple(map(tuple, records[0]['routes']))
    next(proposals(task, warm_routes, 'tail_economic'), None)
    warm_s = perf_counter()-began
    write(output/'plan.json', dict(cpu=cpu, parents=[str(p) for p in paths], seconds=SECONDS, warm_s=warm_s))
    results = []
    with patch.object(online_tail, 'proposals', proposals):
        for record in records:
            case, seed = record['case'], record['seed']
            task = core.staged.FreightDevTask(case)
            parent = dict(routes=tuple(map(tuple, record['routes'])), U=record['U'], global_elapsed_s=0.)
            audit(task, parent)
            task.route.cache_clear()
            exact = new_exact()
            started = perf_counter()
            best, history, calls, late = online_tail.tail(task, parent, 'tail_economic', exact, started, started+SECONDS)
            wall_s = perf_counter()-started
            independent = core.staged.FreightDevTask(case)
            for accepted in [*history, best]:
                audit(independent, accepted)
                if not 0 <= accepted['global_elapsed_s'] <= SECONDS:
                    raise ValueError('A late candidate entered the appended search')
            result = dict(case=case, seed=seed, archived_selected_s=record['selected_s'],
                          parent=parent, best=best, gain_U=best['U']-parent['U'], calls=calls,
                          late=late, wall_s=wall_s, history=history)
            write(output/f'{case}_{seed}.json', result)
            results.append(result)
    early = group([row for row in results if row['archived_selected_s'] <= 60.-SECONDS])
    late = group([row for row in results if row['archived_selected_s'] > 60.-SECONDS])
    gate = len(early['country_gain_U']) == 2 and early['day_mean_gain_U'] >= 1. and early['positive_days'] >= 5
    summary = dict(status='COMPLETE', gate=gate, seconds=SECONDS, cpu=cpu, wall_s=perf_counter()-began,
                   warm_s=warm_s, all=group(results), early=early, late=late,
                   strict_audits=sum(len(row['history'])+2 for row in results))
    write(output/'summary.json', summary)
    print(summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, required=True)
    args = parser.parse_args()
    run(args.archive, args.output, args.cpu)
