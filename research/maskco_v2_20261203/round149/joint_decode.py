"""Compare local proposals with a shared strict economic split."""

from argparse import ArgumentParser
from collections import defaultdict
from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from itertools import chain, combinations, groupby
from pathlib import Path
from random import Random
from statistics import fmean, median
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'round142'))
from runner import EPS, fleet, read, task_module, within, write

CAP = .95
N = 24
WIDTH = 32
ARMS = ('v1_proposals', 'economic', 'heat')


def local_problem(task, routes, mask):
    distance = task.ins['distance']
    alternatives = [(-len(mask.intersection(a + b)), min(distance[i][j] for i in a for j in b), k, l)
                    for (k, a), (l, b) in combinations(enumerate(routes), 2)
                    if len(a) + len(b) <= 24 and min(len(mask.intersection(a)), len(mask.intersection(b))) >= 3]
    if not alternatives:
        return None
    _, _, a, b = min(alternatives)
    units = []
    sequences = []
    for route in (routes[a], routes[b]):
        ids = []
        for hidden, customers in groupby(route, key=mask.__contains__):
            group = tuple(customers)
            pieces = tuple((i,) for i in group) if hidden else (group,)
            for piece in pieces:
                ids.append(len(units))
                units.append(piece)
        sequences.append(tuple(ids))
    return (a, b), tuple(units), tuple(sequences)


def min_loss(task, units, order, deadline):
    """Exact unrestricted route count using only boundaries between atomic units."""
    routes = [None] * (len(order) + 1)
    scores = [float('-inf')] * len(routes)
    scores[0], routes[0] = 0., ()
    for start in range(len(order)):
        if perf_counter() >= deadline:
            return None
        if routes[start] is None:
            continue
        segment = ()
        for stop in range(start+1, len(routes)):
            segment += units[order[stop-1]]
            result = task.route(segment)
            if result.feasible and scores[start] + result.net_benefit > scores[stop] + EPS:
                routes[stop] = (*routes[start], segment)
                scores[stop] = scores[start] + result.net_benefit
    if routes[-1] is None:
        raise ValueError('The directed shards have no feasible exact split')
    return scores[-1], routes[-1]


def beam_orders(task, units, sequences, bonus, deadline):
    """Retain promising paths at each grid cell indexed by consumed units."""
    left, right = sequences
    grid = {(0, 0): {(): (0., 0., 0., ())}}
    nominal = [task.model.price * sum(task.ins['nodes'][n][3] for n in unit) for unit in units]
    for depth in range(len(units)):
        layer = defaultdict(dict)
        for (a, b), states in grid.items():
            for order, (cost, credit, route_loss, tail) in states.items():
                for axis, used, sequence in ((0, a, left), (1, b, right)):
                    if used == len(sequence):
                        continue
                    if perf_counter() >= deadline:
                        return ()
                    k = sequence[used]
                    target = layer[(a + (axis==0), b + (axis==1))]
                    extended = (*order, k)
                    # Close the active route, or append this unit to it.
                    restart = task.route(units[k])
                    if restart.feasible:
                        loss = nominal[k] - restart.net_benefit
                        target[extended] = (cost+loss, credit, loss, units[k])
                    if tail:
                        joined = (*tail, *units[k])
                        checked = task.route(joined)
                        if checked.feasible:
                            gross = task.model.price * sum(task.ins['nodes'][n][3] for n in joined)
                            loss = gross - checked.net_benefit
                            gain = credit + bonus[tail[-1], units[k][0]]
                            combined = (cost-route_loss+loss, gain, loss, joined)
                            other = target.get(extended)
                            if other is None or combined[0]-gain < other[0]-other[1]:
                                target[extended] = combined
        grid = {cell: dict(sorted(values.items(), key=lambda item: (item[1][0]-item[1][1], item[0]))[:WIDTH])
                for cell, values in layer.items()}
    return grid.get((len(left), len(right)), {})


def proposal_stream(task, units, sequences, heat, arm, seed, deadline, frozen):
    original, calibration = frozen
    if arm == 'v1_proposals':
        reduced = heat[np.ix_([u[-1] for u in units], [u[0] for u in units])]
        return original.proposals(sequences, reduced, seed, 2048)
    bonus = np.zeros_like(heat)
    if arm == 'heat':
        d = np.asarray(task.ins['distance'])
        _, residual = calibration.residual_edges(d, heat)
        scale = max(1e-6, float(np.median(np.partition(d, 8, axis=1)[:, 8])))
        bonus = .25 * task.c['money']['distance_U_per_km'] * scale * residual
    return beam_orders(task, units, sequences, bonus, deadline)


def pay(task, spec, parent, parent_u, heat, arm, seed, frozen):
    indexes, units, sequences = spec
    fixed = [route for k, route in enumerate(parent) if k not in indexes]
    fixed_u = sum(task.route(route).net_benefit for route in fixed)
    task.route.cache_clear()
    start = perf_counter()
    deadline = start + CAP
    seen, records = set(), []
    best, best_u = parent, parent_u
    stream = proposal_stream(task, units, sequences, heat, arm, seed, deadline, frozen)
    for order in chain((sum(sequences, ()), sum(sequences[::-1], ())), stream):
        if perf_counter() >= deadline:
            break
        order = tuple(order)
        if order in seen:
            continue
        seen.add(order)
        if set(order) != set(range(len(units))) or len(order) != len(units):
            raise ValueError('A proposal disconnected or repeated an atomic segment')
        solved = min_loss(task, units, order, deadline)
        if solved is None:
            break
        value, split = solved
        candidate = tuple(fixed) + split
        strict = task.evaluate(candidate, audit=True)
        within(strict['net_benefit_U'], fixed_u + value, 'Split and strict original task differ')
        if perf_counter() > deadline:
            break
        records.append(dict(order=order, U=strict['net_benefit_U']))
        if strict['net_benefit_U'] > best_u + EPS:
            best, best_u = candidate, strict['net_benefit_U']
        if len(records) == N:
            break
    return dict(U=best_u, routes=best, tested=len(records), candidates=records, paid_s=perf_counter()-start)


@lru_cache(maxsize=1)
def frozen_sources():
    source = ROOT/'round142/deployment01/bundle/research/maskco_v2_20261203/round142/v1'
    if not source.is_dir():
        source = ROOT/'round142/v1'
    frozen = []
    for name in ('block_split', 'calibration'):
        spec = spec_from_file_location(name, source/f'{name}.py')
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        frozen.append(module)
    return tuple(frozen)


def evaluate(context):
    frozen = frozen_sources()
    key, saved, heat, index = context
    task_type, _ = task_module()
    task = task_type(saved['case'])
    parent, mask = fleet(saved['parent_routes']), set(saved['customers'])
    if saved['identity'] != task.identity():
        raise ValueError('Archived MASKCO heatmap task identity differs')
    value = task.evaluate(parent, audit=True)['net_benefit_U']
    within(value, saved['parent_U'], 'Archived MASKCO parent differs')
    problem = local_problem(task, parent, mask)
    row = dict(case=saved['case'],country=saved['country'],key=key,parent_U=value)
    if problem is None:
        return dict(row,eligible=False)
    order = Random(72975 + index).sample(ARMS, len(ARMS))
    arms = {arm:pay(task, problem, parent, value, heat, arm, int(saved['repair_seed']), frozen) for arm in order}
    return dict(row, eligible=True, pair=problem[0], units=problem[1], arms=arms)


def summary(rows):
    eligible = [r for r in rows if r['eligible']]
    matched = [r for r in eligible if all(a['tested']==N for a in r['arms'].values())]
    if not matched:
        return dict(eligible=len(eligible),matched=0,gate=False,heat_gate=False)
    cases = {r['case']:r['country'] for r in matched}
    out = {}
    for candidate, reference in [('economic','v1_proposals'),('heat','v1_proposals'),('heat','economic')]:
        day = {c:fmean(r['arms'][candidate]['U']-r['arms'][reference]['U'] for r in matched if r['case']==c)
               for c in cases}
        country = {n:fmean(day[c] for c in cases if cases[c]==n) for n in sorted(set(cases.values()))}
        out[f'{candidate}_minus_{reference}'] = dict(mean_U=fmean(day.values()),by_day=day,by_country=country,
                                                     wins=sum(d>EPS for d in day.values()))
    economic = out['economic_minus_v1_proposals']
    guided = out['heat_minus_v1_proposals']
    increment = out['heat_minus_economic']
    complete = len(matched)==len(eligible) and len(cases)==10
    return dict(eligible=len(eligible),matched=len(matched),days=len(cases),contrasts=out,
                gate=complete and any(x['mean_U']>=2 and x['wins']>=5 for x in (economic,guided)),
                heat_gate=complete and increment['mean_U']>=1 and min(increment['by_country'].values())>0,
                average_gains_U={arm:fmean(r['arms'][arm]['U']-r['parent_U'] for r in matched) for arm in ARMS},
                median_s={arm:median(r['arms'][arm]['paid_s'] for r in matched) for arm in ARMS})


def main():
    import psutil

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([args.cpu])
    donor = ROOT/'round33'
    manifest = read(donor/'collect_data01/manifest.json')['pools']
    with np.load(donor/'heat_bank01/heatmaps.npz', allow_pickle=False) as heats:
        rows = [evaluate((key, saved, heats[key], index)) for index,(key,saved) in enumerate(manifest.items())]
    out = summary(rows)
    write(args.output,dict(out,cpu=args.cpu,records=rows))
    print(out)


if __name__ == '__main__':
    main()
