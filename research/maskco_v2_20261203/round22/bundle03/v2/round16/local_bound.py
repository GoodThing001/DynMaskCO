"""Rank relocations by a feasible economic partition of affected route blocks."""

from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round03"))
from jit_alns import _route_value, njit, np, JitOptions


@njit
def local_split_value(nodes, distances, params, order):
    n = len(order)
    value = np.full(n + 1, -np.inf)
    value[0] = 0.0
    for start in range(n):
        for stop in range(start + 1, n + 1):
            segment = order[start:stop]
            price = _route_value(nodes, distances, params, segment, stop - start)
            candidate = value[start] + price
            if candidate > value[stop] + 1e-7:
                value[stop] = candidate
    return value[n]


def score_moves(task, routes, moves):
    """Return full-candidate value lower bounds with all original cuts retained."""
    started = perf_counter()
    engine = JitOptions(task)
    routes = tuple(map(tuple, routes))
    owner = {customer: rid for rid, route in enumerate(routes) for customer in route}
    original = np.asarray([task.route(route).net_benefit for route in routes])
    total = float(original.sum())
    cache = {}

    def price(order):
        if order not in cache:
            cache[order] = float(local_split_value(engine.nodes, engine.distances, engine.params,
                                                  np.asarray(order, dtype=np.int32)))
        return cache[order]

    removed = {customer: tuple(node for node in routes[owner[customer]] if node != customer)
               for customer in owner}
    removal_price = {customer: price(order) for customer, order in removed.items()}
    bounds = []
    for customer, after in moves:
        customer, after = int(customer), int(after)
        source = owner[customer]
        modified = removed[customer]
        # The route after removal can vanish, making the first surviving block
        # or the block following an old boundary the destination.
        live = [rid for rid, route in enumerate(routes) if rid != source or modified]
        if after == 0:
            options = [(live[0], 0)]
        else:
            target = owner[after]
            before_insert = modified if target == source else routes[target]
            gap = before_insert.index(after) + 1
            options = [(target, gap)]
            if gap == len(before_insert):
                index = live.index(target)
                if index + 1 < len(live):
                    options.append((live[index + 1], 0))
        best = -np.inf
        for target, gap in options:
            old = modified if target == source else routes[target]
            inserted = old[:gap] + (customer,) + old[gap:]
            candidate = total - original[source] + removal_price[customer]
            candidate -= removal_price[customer] if target == source else original[target]
            candidate += price(inserted)
            best = max(best, candidate)
        bounds.append(best)
    return np.asarray(bounds), dict(elapsed_s=perf_counter() - started,
                                    cached_route_orders=len(cache), moves=len(bounds))
