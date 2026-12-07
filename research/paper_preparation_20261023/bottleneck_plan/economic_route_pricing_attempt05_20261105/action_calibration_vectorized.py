"""Prepared NumPy position features for the pending calibration revision."""
from dataclasses import dataclass

import numpy as np

import action_calibration_search as legacy


@dataclass(frozen=True)
class PreparedRanker:
    target_case: str
    arm: str
    training_cases: tuple
    coefficients: np.ndarray
    scales: np.ndarray


def prepare_models(parameters):
    """Prepare the twelve inherited arrays once when parameters are loaded."""
    models = legacy.models_by_target(parameters)
    prepared = {}
    for identity, model in models.items():
        coefficients = np.array(model['coefficients'], dtype=np.float64, copy=True)
        scales = np.array(model['scales'], dtype=np.float64, copy=True)
        coefficients.setflags(write=False)
        scales.setflags(write=False)
        prepared[identity] = PreparedRanker(model['target_case'], model['arm'],
            tuple(model['training_cases']), coefficients, scales)
    return prepared


@dataclass(frozen=True)
class ProblemArrays:
    demand: np.ndarray
    service: np.ndarray
    earliest: np.ndarray
    latest: np.ndarray
    distance: np.ndarray
    speed: float
    distance_cost: float
    price: float
    rate: float


def prepare_problem(task):
    rows = np.asarray(task.ins['nodes'], dtype=np.float64)
    return ProblemArrays(rows[:, 3], rows[:, 6], rows[:, 4], rows[:, 5],
        np.asarray(task.ins['distance'], dtype=np.float64),
        task.c['routing']['speed_km_per_min'], task.c['money']['distance_U_per_km'],
        task.model.price, task.model.rate)


def pack_summaries(summary):
    """Preserve the original sequential prefix/suffix arithmetic, indexed in bulk."""
    width = max((len(prefix) for prefix, _ in summary), default=0)
    prefix = np.zeros((len(summary), width), dtype=np.float64)
    suffix = np.zeros_like(prefix)
    for rid, (before, after) in enumerate(summary):
        prefix[rid, :len(before)] = before
        suffix[rid, :len(after)] = after
    return prefix, suffix


def features(problem, customer, edges, heat, summary):
    """Five original features; no loop over candidate insertion positions."""
    if not len(edges):
        return np.empty((0, 5), dtype=np.float64)
    rid, pos, a, b, _ = edges.T
    prefix, suffix = summary
    d, speed = problem.distance, problem.speed
    demand, service, earliest = problem.demand[customer], problem.service[customer], problem.earliest[customer]
    delta = d[a, customer] + d[customer, b] - d[a, b]
    age = prefix[rid, pos] + d[a, customer] / speed + service
    # Compute H with its original heatmap dtype before collecting float64 columns.
    h = heat[a, customer] + heat[customer, b] - heat[a, b]
    return np.column_stack((h, -problem.distance_cost * delta,
        -problem.price * problem.rate * demand * age,
        -problem.price * problem.rate * suffix[rid, pos] * (delta / speed + service),
        -np.maximum(0.0, earliest + service + d[customer, b] / speed - problem.latest[b])))


def scores(model, x):
    # Division and matrix product retain their original order; no pre-divided weights.
    return (x / model.scales) @ model.coefficients


def order(edges, priority):
    rid, pos = edges[:, 0], edges[:, 1]
    return np.lexsort((pos, rid, -priority))


def index_class(original, arm, model, meter):
    if arm == 'B':
        return legacy.index_class(original, arm, None, meter)
    if not isinstance(model, PreparedRanker) or model.arm != arm:
        raise ValueError('load the matching inherited ranker before constructing the cell')
    problem = None

    class RankedIndex(original):
        def __init__(self, *args, **kwargs):
            nonlocal problem
            with meter.timing('feature_summary_score_sort_s'):
                super().__init__(*args, **kwargs)
                if self.task.ins['name'].lower() != model.target_case:
                    raise ValueError('ranker belongs to another held-out target instance')
                if problem is None:
                    problem = prepare_problem(self.task)
                self.summary = pack_summaries(legacy.summaries(self.task, self.routes))

        def options(self, customer):
            from profit_search import check_time
            task, routes, heatmap = self.task, self.routes, self.heatmap
            with meter.timing('feature_summary_score_sort_s'):
                demand = task.ins['nodes'][customer][3]
                edges = self.edges[self.edges[:, 4] + demand <= 20000]
                if len(edges):
                    x = features(problem, customer, edges, heatmap, self.summary)
                    priority = scores(model, x)
                    edges = edges[order(edges, priority)]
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
