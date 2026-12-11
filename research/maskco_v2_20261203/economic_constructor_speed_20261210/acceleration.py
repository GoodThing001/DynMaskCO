"""Reduce the work of the frozen geometric economic constructor."""
from math import dist

import numpy as np


def symmetric_distances(points):
    distance = [[0.0] * len(points) for _ in points]
    for i, point in enumerate(points):
        upper = distance[i]
        for j in range(i + 1, len(points)):
            value = dist(point, points[j])
            upper[j] = value
            distance[j][i] = value
    return distance


def first_gaps(delta, limit):
    """Return the prefix of a stable sort, including ties at the boundary."""
    if delta.size <= limit:
        return np.argsort(delta, kind="stable")
    boundary = np.partition(delta, limit - 1)[limit - 1]
    earlier = np.flatnonzero(delta < boundary)
    ties = np.flatnonzero(delta == boundary)[:limit - earlier.size]
    selected = np.concatenate((earlier, ties))
    return selected[np.argsort(delta[selected], kind="stable")]


def economic(task, distance, model, *, screened, guard, price_slots):
    """Use frozen customer order and exact slot pricing for the economic arm."""
    if model is not None or screened:
        raise ValueError("The accelerated constructor supports the geometric economic arm")
    n = task.row["N"]
    nodes = np.asarray(task.ins["nodes"])
    arrival = nodes[1:, 5] - distance[0, 1:] / task.c["routing"]["speed_km_per_min"]
    order = np.lexsort((nodes[1:, 0], -distance[0, 1:], arrival)) + 1
    routes, values = [], []
    # A gap is (route id, position, predecessor, successor). Rows stay in the
    # frozen order of route id and position when an insertion splits one gap.
    gaps = np.empty((2 * n, 4), dtype=np.intp)
    ends = np.empty(n, dtype=np.intp)
    size = priced = feasible = 0
    for step, customer in enumerate(order):
        guard(task)
        customer = int(customer)
        singleton = task.route((customer,))
        if not singleton.feasible:
            raise ValueError(f"Customer {customer} lacks a strictly feasible singleton")
        priced += 1
        feasible += 1
        best_route, best_result = None, singleton
        if size:
            before, after = gaps[:size, 2:].T
            delta = distance[before, customer] + distance[customer, after] - distance[before, after]
            picks = first_gaps(delta, min(12, step))
            _, best_route, best_result, best_slot, valid = price_slots(
                task, customer, routes, values, gaps, picks, singleton)
            priced += len(picks)
            feasible += valid
        if best_route is None:
            route_id = len(routes)
            gaps[size] = route_id, 0, 0, customer
            gaps[size + 1] = route_id, 1, customer, 0
            size += 2
            ends[route_id] = size
            routes.append(best_result.route)
            values.append(best_result.net_benefit)
        else:
            route_id, position, before, after = gaps[best_slot]
            gaps[best_slot + 2:size + 1] = gaps[best_slot + 1:size]
            gaps[best_slot] = route_id, position, before, customer
            gaps[best_slot + 1] = route_id, position + 1, customer, after
            gaps[best_slot + 2:ends[route_id] + 1, 1] += 1
            ends[route_id:len(routes)] += 1
            size += 1
            routes[route_id] = best_result.route
            values[route_id] = best_result.net_benefit
    return tuple(routes), dict(candidates=priced, feasible=feasible, learned_slots=0, learned_wins=0,
                               heatmap_s=0.0, heatmap_calls=0, heatmap_width=0, heatmap_covered=0,
                               heatmap_visible_fraction=0.0, necessary_slots=None, prefix_effects=None)
