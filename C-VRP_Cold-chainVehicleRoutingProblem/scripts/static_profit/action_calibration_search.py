"""Fixed leave-one-instance position ranking within the unchanged MASKCO search."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import math
import time

import numpy as np

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('B', 'C', 'N', 'A')
EPS = 1e-7


def matrix():
    cells = []
    for block, (case, seed) in enumerate((c, s) for c in CASES for s in (1002, 1003)):
        regimes = ('fixed32', 'wall60') if block % 2 == 0 else ('wall60', 'fixed32')
        for regime in regimes:
            shift = (len(cells) // 4) % 4
            for arm in ARMS[shift:] + ARMS[:shift]:
                cells.append(dict(id=f'{case}_{seed}_{regime}_{arm}', case=case,
                                  seed=seed, regime=regime, arm=arm, block=block,
                                  seconds=180 if regime == 'fixed32' else 60,
                                  iterations=32 if regime == 'fixed32' else 1000000))
    return cells


def models_by_target(parameters):
    result = {}
    for model in parameters['models']:
        case, arm = model['target_case'], model['arm']
        if case not in CASES or arm not in ARMS[1:] or (case, arm) in result:
            raise ValueError('undeclared or repeated fitted identity')
        if set(model['training_cases']) != set(CASES) - {case}:
            raise ValueError('leave-one-instance mapping changed')
        w, scale = np.asarray(model['coefficients']), np.asarray(model['scales'])
        if w.shape != (5,) or scale.shape != (5,) or np.any(scale <= 0) or not np.all(np.isfinite(w / scale)):
            raise ValueError('invalid inherited five-feature parameters')
        if arm == 'A' and w[0] != 0:
            raise ValueError('no-H arm contains H')
        result[case, arm] = model
    if len(result) != 12 or parameters['deployable_full_data_ranker'] is not False:
        raise ValueError('exactly twelve held-out models required')
    return result


class Meter:
    def __init__(self, now=time.perf_counter):
        self.now = now
        self.count = Counter()
        self.seconds = defaultdict(float)

    @contextmanager
    def timing(self, name):
        start = self.now()
        try:
            yield
        finally:
            self.seconds[name] += self.now() - start


class Quota:
    def __init__(self):
        self.online = 0
        self.total = 0
        self.cell_requests = 0
        self.forwards = 0
        self.cell_active = False
        self.post = False

    def route(self, n=1):
        if self.total + n > 32000000 or (not self.post and self.online + n > 31200000):
            raise RuntimeError('global route-request protection reached')
        if self.cell_active and self.cell_requests + n > 1200000:
            raise RuntimeError('cell route-request protection reached')
        self.total += n
        if not self.post:
            self.online += n
        if self.cell_active:
            self.cell_requests += n

    def forward(self):
        if self.forwards >= 60000:
            raise RuntimeError('warmup plus search forward limit reached')
        self.forwards += 1


def summaries(task, routes):
    rows, distances, speed = task.ins['nodes'], task.ins['distance'], task.c['routing']['speed_km_per_min']
    result = []
    for route in routes:
        prefix, previous, elapsed = [0.0], 0, 0.0
        for node in route:
            elapsed += distances[previous][node] / speed + rows[node][6]
            prefix.append(elapsed)
            previous = node
        suffix = [0.0] * (len(route) + 1)
        for j in range(len(route) - 1, -1, -1):
            suffix[j] = suffix[j + 1] + rows[route[j]][3]
        result.append((prefix, suffix))
    return result


def features(task, routes, customer, edges, heat, summary):
    rows, m = task.ins['nodes'], task.model
    d, speed = task.ins['distance'], task.c['routing']['speed_km_per_min']
    cd = task.c['money']['distance_U_per_km']
    demand, service, earliest = rows[customer][3], rows[customer][6], rows[customer][4]
    result = []
    for rid, pos, a, b, _ in edges:
        delta = d[a][customer] + d[customer][b] - d[a][b]
        prefix, suffix = summary[rid]
        age = prefix[pos] + d[a][customer] / speed + service
        result.append((heat[a, customer] + heat[customer, b] - heat[a, b],
                       -cd * delta, -m.price * m.rate * demand * age,
                       -m.price * m.rate * suffix[pos] * (delta / speed + service),
                       -max(0.0, earliest + service + d[customer][b] / speed - rows[b][5])))
    return np.asarray(result, np.float64).reshape((-1, 5))


def index_class(original, arm, model, meter):
    class RankedIndex(original):
        def __init__(self, *args, **kwargs):
            with meter.timing('feature_summary_score_sort_s'):
                super().__init__(*args, **kwargs)
                self.summary = summaries(self.task, self.routes) if arm != 'B' else None

        def options(self, customer):
            from profit_search import check_time
            task, routes, heatmap = self.task, self.routes, self.heatmap
            with meter.timing('feature_summary_score_sort_s'):
                demand = task.ins['nodes'][customer][3]
                edges = self.edges[self.edges[:, 4] + demand <= 20000]
                if len(edges):
                    rid, pos, a, b, _ = edges.T
                    if arm == 'B':
                        priority = heatmap[a, customer] + heatmap[customer, b] - heatmap[a, b]
                    else:
                        x = features(task, routes, customer, edges, heatmap, self.summary)
                        priority = (x / np.asarray(model['scales'])) @ np.asarray(model['coefficients'])
                    edges = edges[np.lexsort((pos, rid, -priority))]
            choices = []
            if self.stats is not None:
                self.stats['ranked_positions'] = self.stats.get('ranked_positions', 0) + len(edges)

            def inspect(entries):
                for rid, pos, _, _, _ in entries:
                    check_time(self.deadline)
                    if self.stats is not None:
                        self.stats['exact_positions'] = self.stats.get('exact_positions', 0) + 1
                    rid, pos = int(rid), int(pos)
                    old = routes[rid]
                    new = old[:pos] + (customer,) + old[pos:]
                    score = task.route(new)
                    if score.feasible:
                        choices.append((score.net_benefit - task.route(old).net_benefit, rid, pos, new))
            inspect(edges[:self.topk])
            if not choices and self.fallback:
                if self.stats is not None:
                    self.stats['fallback_scans'] = self.stats.get('fallback_scans', 0) + 1
                inspect(edges[self.topk:])
            single = task.route((customer,))
            if single.feasible and len(routes) < 100:
                choices.append((single.net_benefit, len(routes), 0, (customer,)))
            choices.sort(key=lambda v: (-v[0], v[1], v[2]))
            return choices
    return RankedIndex


def audited_offer(clock, routes, iteration, emit):
    score = clock.task.evaluate(routes, audit=True)
    if iteration == 0:
        clock.initial_score = score
    # The output completes before its state is eligible for any timed endpoint.
    emit(dict(kind='initial' if iteration == 0 else 'audited_offer', iteration=iteration,
              routes=[list(r) for r in routes], score=score))
    elapsed = clock.elapsed()
    if elapsed > clock.seconds:
        clock.rejected_late += 1
        return False
    if clock.events and score['net_benefit_U'] <= clock.events[-1]['score']['net_benefit_U'] + EPS:
        return False
    import datetime
    clock.events.append(dict(elapsed_s=elapsed,
        completed_at_utc=(clock.utc + datetime.timedelta(seconds=elapsed)).isoformat(),
        iteration=iteration, routes=[list(r) for r in routes], score=score))
    return True


def required_states(results, candidate_rows):
    states = {}
    def add(case, routes, score, source):
        key = (case, tuple(tuple(r) for r in routes))
        if key in states:
            if abs(states[key]['score']['net_benefit_U'] - score['net_benefit_U']) > EPS:
                raise ValueError('same complete state has inconsistent business value')
            states[key]['sources'].append(source)
        else:
            if len(states) >= 8000:
                raise RuntimeError('required independent state set exceeds 8000')
            states[key] = dict(case=case, routes=routes, score=score, sources=[source])
    for result in results:
        for event in result['history']:
            add(result['case'], event['routes'], event['score'], result['id'] + ':incumbent')
        if result['routes'] is not None:
            add(result['case'], result['routes'], result['final'], result['id'] + ':final')
    for row in candidate_rows:
        if row['kind'] == 'initial' or (row['kind'] == 'candidate' and row['regime'] == 'fixed32'):
            add(row['case'], row['routes'], row['score'], row['id'] + ':' + row['kind'])
    return list(states.values())


def summary(results, audit_ok, resource_ok):
    complete = len(results) == 64 and {r['id'] for r in results} == {c['id'] for c in matrix()}
    per = {}
    for regime in ('fixed32', 'wall60'):
        per[regime] = {}
        for case in CASES:
            per[regime][case] = {}
            for arm in ARMS:
                rows = [r for r in results if (r['regime'], r['case'], r['arm']) == (regime, case, arm)]
                per[regime][case][arm] = None if len(rows) != 2 else dict(
                    U=float(np.mean([r['final']['net_benefit_U'] for r in rows])),
                    completed=float(np.mean([r['completed_reconstructions_in_budget'] for r in rows])),
                    ranking_mean_s=float(np.mean([r['phase_seconds'].get('feature_summary_score_sort_s', 0) for r in rows])))
    if not complete:
        return dict(status='NOT_COMPLETE', decision='NOT_COMPLETE', completed_cells=len(results), per_case=per)
    aggregate = {}
    for regime in per:
        aggregate[regime] = {a: float(np.mean([per[regime][c][a]['U'] for c in CASES])) for a in ARMS}
    throughput = {a: float(np.mean([per['wall60'][c][a]['completed'] for c in CASES])) for a in ARMS}
    # Common boundary: summary construction and position scoring/sorting, per cell.
    ranking = {a: float(np.mean([per['wall60'][c][a]['ranking_mean_s'] for c in CASES])) for a in ARMS}
    fixed, wall = aggregate['fixed32'], aggregate['wall60']
    improved = sum(per['wall60'][c]['C']['U'] > per['wall60'][c]['B']['U'] for c in CASES)
    gates = dict(complete_64=complete, independent_audit=audit_ok, resources=resource_ok,
        fixed_C_B=fixed['C'] - fixed['B'] >= 0, fixed_C_N=fixed['C'] - fixed['N'] > 0,
        fixed_C_A=fixed['C'] - fixed['A'] > 0, wall_C_B=wall['C'] - wall['B'] > 1,
        wall_improved_cases=improved >= 3, wall_C_N=wall['C'] - wall['N'] > 0,
        wall_C_A=wall['C'] - wall['A'] >= 0,
        throughput_ratio=throughput['C'] >= .90 * throughput['B'],
        ranking_cost=ranking['C'] <= 1.25 * ranking['B'])
    return dict(status='COMPLETE', completed_cells=64, per_case=per, aggregate=aggregate,
        throughput=throughput, throughput_C_B=throughput['C'] / throughput['B'],
        ranking_seconds_per_cell=ranking, ranking_C_B=ranking['C'] / ranking['B'],
        improved_cases=improved, gates=gates,
        decision='PASS_TRAIN_MECHANISM_ONLY' if all(gates.values()) else 'STOP_ACTION_CALIBRATION_T3_RULE')
