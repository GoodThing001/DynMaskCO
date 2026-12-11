"""Recombine strict routes sampled from an online ALNS walk."""

from math import floor
from time import perf_counter
import warnings

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

EPS = 1e-6
MAX_ROUTES = 512
ALLOWANCE = 0.75


def remember(samples, elapsed, routes):
    samples[floor(2 * elapsed)] = tuple(map(tuple, routes))


def columns(task, parent, samples, deadline):
    options = {}
    seen = set()
    fleets = [parent, *(samples[k] for k in sorted(samples, reverse=True))]
    for fleet in fleets:
        for route in fleet:
            if route in seen:
                continue
            if perf_counter() >= deadline or len(seen) >= MAX_ROUTES:
                return options, len(seen)
            seen.add(route)
            result = task.route(route)
            if not result.feasible:
                raise ValueError('Accepted walk contained an infeasible route')
            coverage = tuple(sorted(route))
            previous = options.get(coverage)
            if previous is None or result.net_benefit > previous[1] + EPS:
                options[coverage] = (route, result.net_benefit)
    return options, len(seen)


def solve(cost, coverage, limit):
    # scipy forwards this HiGHS-specific option. All search work uses the paired core.
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='Unrecognized options detected.*threads', category=RuntimeWarning)
        return milp(cost, integrality=np.ones(len(cost)), bounds=Bounds(0, 1),
                    constraints=LinearConstraint(coverage, 1, 1),
                    options={'threads': 1, 'time_limit': limit, 'mip_rel_gap': 0})


def warm():
    result = solve([0.], csc_matrix([[1.]]), .25)
    if result.x is None or result.x[0] != 1:
        raise ValueError('Single-core set partitioning warmup failed')


def recombine(task, parent, parent_u, samples, deadline):
    opened = perf_counter()
    options, examined = columns(task, parent, samples, deadline)
    receipt = dict(parent_U=parent_u, windows=len(samples), routes_examined=examined,
                   columns=len(options), solver_status=None, checked_U=None, selected=None)
    if len(options) > len(parent):
        coverages = list(options)
        nodes = task.ins['nodes']
        cost = [task.model.price * sum(nodes[n][3] for n in coverage) - options[coverage][1]
                for coverage in coverages]
        indices = [n - 1 for coverage in coverages for n in coverage]
        col = np.repeat(np.arange(len(cost)), [len(coverage) for coverage in coverages])
        matrix = csc_matrix((np.ones(len(indices)), (indices, col)), shape=(len(nodes)-1, len(cost)))
        left = deadline - perf_counter()
        if left > .01:
            result = solve(cost, matrix, left - .005)
            receipt['solver_status'] = int(result.status)
            if result.x is not None and perf_counter() < deadline:
                selected = np.flatnonzero(result.x > .5)
                if np.all(matrix[:, selected].sum(axis=1) == 1):
                    routes = tuple(options[coverages[i]][0] for i in selected)
                    value = task.evaluate(routes, audit=True)['net_benefit_U']
                    checked = perf_counter()
                    receipt['checked_U'] = value
                    if checked <= deadline and value > parent_u + EPS:
                        receipt['selected'] = dict(routes=routes, U=value, checked=checked)
    receipt['paid_s'] = perf_counter() - opened
    return receipt
