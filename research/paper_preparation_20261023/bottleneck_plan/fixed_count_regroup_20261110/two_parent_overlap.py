"""Exact selection from the union of two complete route partitions."""
from collections import defaultdict
import math


def overlap_components(first, second):
    first, second = tuple(map(tuple, first)), tuple(map(tuple, second))
    customers = [c for route in first for c in route]
    other = [c for route in second for c in route]
    if len(set(customers)) != len(customers) or sorted(customers) != sorted(other):
        raise ValueError('parents must be partitions of the same customers')
    parent = {c: c for c in customers}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for route in first + second:
        for c in route[1:]:
            parent[root(c)] = root(route[0])
    groups = defaultdict(lambda: [[], []])
    for side, routes in enumerate((first, second)):
        for route in routes:
            groups[root(route[0])][side].append(route)
    return tuple((tuple(a), tuple(b)) for _, (a, b) in sorted(groups.items()))


def best_route_mix(first, second, benefit):
    """Return best full cover using only the two parents' exact directed routes."""
    routes, values, evidence = [], [], []
    for a, b in overlap_components(first, second):
        scores = tuple(math.fsum(benefit(r) for r in part) for part in (a, b))
        chosen = int(scores[1] > scores[0])
        routes.extend((a, b)[chosen])
        values.append(scores[chosen])
        evidence.append(dict(customers=sum(map(len, a)), first_U=scores[0], second_U=scores[1],
                             source=chosen, first_routes=a, second_routes=b))
    return tuple(sorted(routes)), math.fsum(values), evidence
