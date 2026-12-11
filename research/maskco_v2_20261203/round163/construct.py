"""Construct cold-chain fleets from an instance, using no input fleet."""
from functools import lru_cache
from time import perf_counter

import numpy as np

from native_size import inputs, specialize
from profit_core import nearest_neighbour_witness, route_edges


@lru_cache(maxsize=3)
def nearest_constructor(n):
    return specialize(nearest_neighbour_witness, [("range(1, 101)", f"range(1, {n+1})")],
                      nearest_neighbour_witness.__globals__.copy())


def nearest(task):
    return tuple(s.route for s in nearest_constructor(task.row["N"])(task.model, True))


class LocalPrior:
    """Refresh frozen MASKCO logits on a local block of visible and pending customers."""
    def __init__(self, task, model, width=50, visible_quota=0):
        self.width = width
        self.visible_quota = visible_quota
        self.model = model
        self.seconds = 0.0
        self.calls = 0
        self.covered = 0
        self.visible_total = 0
        started = perf_counter()
        n = task.row["N"]
        # The singleton cover supplies per-instance features to the frozen input API.
        # Every customer is marked pending, so none of its edges enter inference.
        cover = tuple((i,) for i in range(1, n + 1))
        self.features = inputs(n)(task).build(cover, range(1, n + 1))["features"][0]
        self.coordinates = np.zeros(n + 1, dtype=np.intp)
        self.seconds += perf_counter() - started

    def refresh(self, distance, focal, routes, visible):
        from profit_neural import predict

        started = perf_counter()
        # Each focal customer has equal access to the local block. Pick the closest
        # remaining customers to the block after the focal members are reserved.
        proximity = distance[focal].min(axis=0)
        proximity[0] = np.inf
        proximity[focal] = np.inf
        ranked = np.argsort(proximity, kind="stable")
        free = self.width - len(focal)
        existing = ranked[visible[ranked] & np.isfinite(proximity[ranked])][:self.visible_quota]
        context = list(dict.fromkeys([*existing, *ranked[:free]]))[:free]
        ids = np.concatenate(([0], focal, np.asarray(context, dtype=np.intp)))
        lookup = self.coordinates
        lookup.fill(-1)
        lookup[ids] = np.arange(ids.size)
        adj = np.zeros((ids.size, ids.size), dtype=np.float32)
        for u, v in route_edges(routes):
            a, b = lookup[u], lookup[v]
            if a >= 0 and b >= 0 and visible[u] and visible[v]:
                adj[a, b] += 1
                adj[b, a] += 1
        features = self.features[ids].copy()
        features[:, 10] = visible[ids]
        batch = dict(features=features[None], adjacency=adj[None],
                     timestep=np.array([adj[1:].sum() / (2 * self.width)], dtype=np.float32))
        logits = predict(self.model, batch)
        self.edge = logits + logits.T
        self.calls += 1
        self.visible_total += int(np.count_nonzero(visible[ids[1:]]))
        self.seconds += perf_counter() - started

    def learned_gaps(self, node, before, after, limit):
        lookup = self.coordinates
        anchor = lookup[node]
        a, b = lookup[before], lookup[after]
        # The same depot is adjacent to many unrelated routes. Prioritize links
        # with a local customer; the strict evaluator still prices both arcs.
        a = np.where(before != 0, a, -1)
        b = np.where(after != 0, b, -1)
        candidates = np.flatnonzero((a >= 0) | (b >= 0))
        if candidates.size:
            self.covered += 1
        pred = np.where(a >= 0, self.edge[anchor, a], -np.inf)
        succ = np.where(b >= 0, self.edge[anchor, b], -np.inf)
        return candidates[np.argsort(-np.maximum(pred, succ)[candidates], kind="stable")[:limit]]


def continuation_peers(task, distance, routes, geometric, model, deadline):
    """Add frozen local heatmap neighbors to a strictly constructed parent fleet."""
    prior = LocalPrior(task, model)
    remaining = set(range(1, task.row["N"] + 1))
    result = geometric.copy()
    assignments = 0
    width = geometric.shape[1]
    while remaining and perf_counter() < deadline:
        pivot = min(remaining)
        order = np.argsort(distance[pivot], kind="stable")
        focal = np.asarray([int(i) for i in order if i in remaining][:prior.width], dtype=np.intp)
        visible = np.ones(task.row["N"] + 1, dtype=bool)
        visible[focal[::4]] = False
        prior.refresh(distance, focal, routes, visible)
        ids = np.flatnonzero(prior.coordinates >= 0)
        for i in focal:
            base = list(map(int, geometric[i, :width // 2]))
            scores = prior.edge[prior.coordinates[i], prior.coordinates[ids]]
            ranked = ids[np.argsort(-scores, kind="stable")]
            added = [int(j) for j in ranked if j not in base and j != 0 and j != i]
            peers = list(dict.fromkeys([*base, *added[:width // 2], *geometric[i]]))[:width]
            result[i] = peers
            assignments += len(set(peers).difference(geometric[i]))
        remaining.difference_update(focal)
    return result, dict(heatmap_calls=prior.calls, heatmap_s=prior.seconds,
                        heatmap_customers=task.row["N"] - len(remaining), new_neighbors=assignments)


def route_bounds(route, nodes, distance, speed):
    """Store capacity and the earliest/latest timeline bounds at every gap."""
    earliest = [nodes[0, 4]]
    previous = 0
    for current in route:
        arrival = earliest[-1] + distance[previous, current] / speed
        earliest.append(max(arrival, nodes[current, 4]) + nodes[current, 6])
        previous = current
    latest = [nodes[0, 5]]
    successor = 0
    for current in reversed(route):
        bound = latest[-1] - distance[current, successor] / speed - nodes[current, 6]
        latest.append(min(bound, nodes[current, 5]))
        successor = current
    return float(nodes[list(route), 3].sum()), earliest, latest[::-1]


def price_slots(task, customer, routes, values, slots, picks, singleton):
    best_gain = singleton.net_benefit
    best_route, best_result, best_slot = None, singleton, None
    feasible = 0
    for slot in picks:
        route_id, position, _, _ = slots[slot]
        route = routes[route_id]
        result = task.route(route[:position] + (customer,) + route[position:])
        if result.feasible:
            feasible += 1
            gain = result.net_benefit - values[route_id]
            if gain > best_gain + 1e-9:
                best_gain, best_route, best_result, best_slot = gain, route_id, result, slot
    return best_gain, best_route, best_result, best_slot, feasible


def economic(task, distance, model=None, width=50, group=16, priced=12, protected=6, *,
             screened=False, visible_quota=0, time_band=0, probe=False):
    """Price equal numbers of insertions under the strict objective in both arms."""
    n = task.row["N"]
    nodes = np.asarray(task.ins["nodes"])
    speed = task.c["routing"]["speed_km_per_min"]
    capacity = task.c["routing"]["capacity_kg"]
    arrival = nodes[1:, 5] - distance[0, 1:] / speed
    if time_band:
        dx, dy = (nodes[1:, 1:3] - nodes[0, 1:3]).T
        bearing = np.arctan2(dy, dx)
        urgency = np.floor(arrival / time_band)
        order = np.lexsort((nodes[1:, 0], -distance[0, 1:], arrival, bearing, urgency)) + 1
    else:
        order = np.lexsort((nodes[1:, 0], -distance[0, 1:], arrival)) + 1
    prior = LocalPrior(task, model, width, visible_quota) if model is not None else None
    routes, values, bounds = [], [], []
    visible = np.zeros(n + 1, dtype=bool)
    visible[0] = True
    evaluated = feasible = learned_slots = learned_wins = necessary_slots = 0
    prefix_effects = []
    for step, id_ in enumerate(order):
        i = int(id_)
        if prior is not None and step % group == 0:
            prior.refresh(distance, order[step:step + group], routes, visible)
        singleton = task.route((i,))
        if not singleton.feasible:
            raise ValueError(f"Customer {i} lacks a strictly feasible singleton")
        best_route, best_result = None, singleton
        evaluated += 1
        feasible += 1
        slots = [(r, j, u, v) for r, route in enumerate(routes)
                 for j, (u, v) in enumerate(zip((0,) + route, route + (0,)))]
        from_model = set()
        if slots:
            route_ids, _, before, after = np.asarray(slots).T
            delta = distance[before, i] + distance[i, after] - distance[before, after]
            ranked = np.argsort(delta, kind="stable")
            limit = min(priced, step)
            if screened:
                masses, prefix, suffix = zip(*bounds)
                masses = np.asarray(masses)[route_ids]
                lower, upper = np.concatenate(prefix), np.concatenate(suffix)
                earliest = np.maximum(nodes[i, 4], lower + distance[before, i] / speed)
                latest = np.minimum(nodes[i, 5], upper - distance[i, after] / speed - nodes[i, 6])
                eligible = (masses + nodes[i, 3] <= capacity + 1e-7) & (earliest <= latest + 1e-7)
                necessary_slots += int(np.count_nonzero(eligible))
                available = ranked[eligible[ranked]]
                ranked = np.r_[available, ranked[~eligible[ranked]]]
                model_pool = available[protected:4 * priced]
            else:
                model_pool = ranked[protected:4 * priced]
            geometric = list(ranked[:limit])
            pick = geometric
            if prior is not None and limit > protected:
                model_choice = prior.learned_gaps(i, before[model_pool], after[model_pool], limit - protected)
                chosen = [*ranked[:protected], *model_pool[model_choice]]
                pick = list(dict.fromkeys([*chosen, *geometric]))[:limit]
                from_model = set(pick).difference(geometric)
                learned_slots += len(from_model)
            learned_gain, best_route, best_result, best_slot, valid = price_slots(
                task, i, routes, values, slots, pick, singleton)
            evaluated += len(pick)
            feasible += valid
            learned_wins += int(best_slot in from_model)
            if probe:
                distance_gain, best_route, best_result, _, _ = price_slots(
                    task, i, routes, values, slots, geometric, singleton)
                prefix_effects.append(learned_gain - distance_gain)
        elif probe:
            prefix_effects.append(0.0)
        if best_route is None:
            routes.append(best_result.route)
            values.append(best_result.net_benefit)
            if screened:
                bounds.append(route_bounds(best_result.route, nodes, distance, speed))
        else:
            routes[best_route] = best_result.route
            values[best_route] = best_result.net_benefit
            if screened:
                bounds[best_route] = route_bounds(best_result.route, nodes, distance, speed)
        visible[i] = True
    return tuple(routes), dict(candidates=evaluated, feasible=feasible, learned_slots=learned_slots,
                               learned_wins=learned_wins, heatmap_s=prior.seconds if prior else 0.0,
                               heatmap_calls=prior.calls if prior else 0,
                               heatmap_width=width if prior else 0,
                               heatmap_covered=prior.covered if prior else 0,
                               heatmap_visible_fraction=prior.visible_total / (width * prior.calls) if prior else 0.0,
                               necessary_slots=necessary_slots if screened else None,
                               prefix_effects=prefix_effects if probe else None)
