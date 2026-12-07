"""固定 XTW 验证面板的经济分割与品质参数转移实验。"""
import csv
import gzip
import json
import math
import sys
import time
from collections import defaultdict
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
C = HERE.parent / 'bottleneck_plan/gap_diagnosis_and_validation_plan_20261118/C'
EXT = HERE.parents[2] / 'C-VRP_Cold-chainVehicleRoutingProblem'
sys.path.insert(0, str(EXT / 'comparisons/static_coldchain/adapters'))
sys.path.insert(0, str(EXT / 'tools'))
from publication_model_v1_strict import PublicationModel, load_config
from preflight_publication_model_v1 import independent_audit, nearest_neighbour_witness

GEOS = (204, 209, 214, 219, 223, 228, 233, 237, 242, 247)
SEEDS = (23100, 23101, 23102)
ARMS = ('ALNS', 'REFERENCE', 'PREFILTER')
PROFILES = ('slow_Product3', 'main_Product1', 'fast_Product2')
THRESHOLDS = (0.80, 0.85)
TOL = 1e-7


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def same(x, y):
    if abs(x - y) > TOL or not all(map(math.isfinite, (x, y))):
        raise ValueError(f'Objective mismatch: {x}, {y}')


def partition(order, value):
    """Longest path over all feasible contiguous subsequences, with traceback."""
    n = len(order)
    best = [0.] + [-math.inf] * n
    pred = [-1] * (n + 1)
    for end in range(1, n + 1):
        for start in range(end):
            score = value(order[start:end])
            if score is not None and best[start] + score > best[end]:
                best[end] = best[start] + score
                pred[end] = start
    if pred[n] < 0:
        raise ValueError('No feasible partition')
    routes = []
    end = n
    while end:
        start = pred[end]
        routes.append(order[start:end])
        end = start
    return list(reversed(routes)), best[n]


def checked_partition(model, routes):
    order = tuple(i for route in routes for i in route)
    if sorted(order) != list(range(1, 101)):
        raise ValueError('Invalid input coverage')

    def value(segment):
        result = model.route(segment)
        return result.net_benefit if result.feasible else None

    cuts, score = partition(order, value)
    same(independent_audit(model, model.solution(cuts), True), score)
    return score, cuts


def write_csv(directory, filename, rows):
    with (directory / filename).open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def run(destination):
    destination.mkdir(parents=True, exist_ok=True)
    outputs = ('终态与分割.csv', '品质敏感性逐解.csv', '分割解与实验收据.json')
    if any((destination / filename).exists() for filename in outputs):
        raise FileExistsError('Choose a fresh output folder with --out')
    wall, cpu = time.perf_counter(), time.process_time()
    cfg = load_config()
    with (C / 'paired_blocks.csv').open(encoding='utf-8-sig') as f:
        pairs = {(r['geometry'], int(r['seed'])): r for r in csv.DictReader(f)}
    cells = read(C / 'plan.json')['cells']
    keys = {(c['geometry'], c['block_seed'], c['arm']) for c in cells}
    if len(cells) != 90 or keys != set(product([f'XTW-n{g}' for g in GEOS], SEEDS, ARMS)):
        raise ValueError('Incomplete registered panel')
    if len(pairs) != 30 or not __debug__:
        raise ValueError('Complete paired evidence and enabled independent assertions required')
    observations, scores, partitions = [], [], []
    cost = defaultdict(int)
    base = C / 'recovered/outputs'
    for g in GEOS:
        nodes = read(C / f'xtw_n{g}_p100.json')['nodes']
        instance = dict(nodes=nodes, distance=[[math.dist(a[1:3], b[1:3]) for b in nodes] for a in nodes])
        models = {(p, q): PublicationModel(instance, cfg, p, q) for p, q in product(PROFILES, THRESHOLDS)}
        primary = models['main_Product1', 0.8]
        baseline_start = time.perf_counter()
        init = nearest_neighbour_witness(primary, True)
        start_u = independent_audit(primary, init, True)
        initial_routes = [list(r.route) for r in init]
        split_u, split_routes = checked_partition(primary, initial_routes)
        baseline_wall = time.perf_counter() - baseline_start
        if split_u < start_u - TOL or baseline_wall > 60:
            raise ValueError('Construction baseline failed')
        partitions.append(dict(geometry=g, source='common_initial', seed=None, routes=split_routes, value_U=split_u, wall_s=baseline_wall))
        for cell in (x for x in cells if x['geometry'] == f'XTW-n{g}'):
            name, arm, seed = cell['id'], cell['arm'], cell['block_seed']
            directory = base / 'cells' / name
            if read(directory / 'receipt.json')['status'] != 'COMPLETE' or read(base / 'audit' / (name + '_receipt.json'))['status'] != 'COMPLETE':
                raise ValueError(f'Missing completed receipt for {name}')
            with gzip.open(directory / 'terminal.json.gz', 'rt', encoding='utf-8') as f:
                result = json.load(f)
            final = result['final']
            same(start_u, result['initial']['net_benefit_U'])
            if initial_routes != result['history'][0]['routes'] or not final['independently_audited'] or not result['selected_incumbent_in_budget']:
                raise ValueError(f'Unexpected common start or endpoint in {name}')
            actual = final['net_benefit_U']
            same(actual, float(pairs[cell['geometry'], seed][arm]))
            exact, cuts = checked_partition(primary, result['routes'])
            if exact < actual - TOL:
                raise ValueError('Original incumbent partition lost')
            partitions.append(dict(geometry=g, source=arm, seed=seed, routes=cuts, value_U=exact))
            record = dict(geometry=g, seed=seed, method=arm, net=actual, quality_loss=final['quality_loss_value_U'],
                          distance=final['distance_km'], cold=final['refrigeration_cost_U'], vehicles=final['used_vehicles'],
                          initial=start_u, initial_split=split_u, final_split=exact, residual=exact-actual)
            for t in (1, 10, 30, 60):
                event = result['anytime'][str(t)]['incumbent']
                if event is None:
                    record[f't{t}'] = None
                else:
                    if event['elapsed_s'] > t or not event['score']['independently_audited']:
                        raise ValueError('Invalid checkpoint incumbent')
                    record[f't{t}'] = event['score']['net_benefit_U']
            same(record['t60'], actual)
            observations.append(record)
            for (profile, threshold), model in models.items():
                evaluated = [model.route(r) for r in result['routes']]
                cost['sensitivity_route_evaluations'] += len(evaluated)
                bad = [r.reason for r in evaluated if not r.feasible]
                score = independent_audit(model, evaluated, True) if not bad else None
                if score is not None:
                    cost['sensitivity_audited_feasible_solutions'] += 1
                    cost['sensitivity_audited_routes'] += len(evaluated)
                if model is primary:
                    same(score, actual)
                scores.append(dict(geometry=g, seed=seed, method=arm, profile=profile,
                                   threshold=threshold, feasible=not bad, value=score, violations='|'.join(bad)))
    if len(scores) != 540 or len(observations) != 90 or len(partitions) != 100:
        raise ValueError('Incomplete supplement')
    write_csv(destination, outputs[0], observations)
    write_csv(destination, outputs[1], scores)
    summary = dict(panel='C archived XTW external validation', cost=dict(cost), partitions=partitions,
                   partition_calls=100, segments_per_call=5050, baseline_geometries=len(GEOS),
                   wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu)
    with (destination / outputs[2]).open('x', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, allow_nan=False, indent=1)
    print({k:v for k,v in summary.items() if k!='partitions'})


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        from itertools import combinations
        order = (1, 2, 3, 4, 5)
        values = {(i,): -float(i) for i in order}
        values.update({(1,2): 0., (2,3): 4., (3,4,5): 6., (4,5): 8.})
        candidates = []
        for k in range(len(order)):
            for cuts in combinations(range(1, len(order)), k):
                spans = list(zip((0,) + cuts, cuts + (len(order),)))
                reward = [values.get(order[i:j]) for i,j in spans]
                if None not in reward:
                    candidates.append(sum(reward))
        routes, value = partition(order, values.get)
        assert tuple(i for r in routes for i in r) == order and value == max(candidates) == 11
        print('PASS exhaustive partition fixture')
    elif len(sys.argv) == 3 and sys.argv[1] == '--out':
        run(Path(sys.argv[2]))
    elif not sys.argv[1:]:
        run(HERE)
    else:
        raise SystemExit('usage: supplement.py [--check | --out NEW_FOLDER]')
