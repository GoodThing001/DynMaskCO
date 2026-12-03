"""PyVRP 0.11.3 hybrid genetic search for the static cold-chain panel."""
from fractions import Fraction
from importlib import metadata
import math
from pathlib import Path
import sys
import time

import numpy as np


def prepare(method, root):
    if method != "PyVRP":
        raise ValueError(method)
    local = Path(__file__).resolve().parent / "or_packages" / "win312"
    if sys.platform == "win32" and sys.version_info[:2] == (3, 12) and local.is_dir():
        sys.path.insert(0, str(local))
    if metadata.version("pyvrp") != "0.11.3":
        raise RuntimeError("The benchmark uses the HGS implementation in PyVRP 0.11.3")
    import pyvrp
    from pyvrp.crossover import selective_route_exchange
    from pyvrp.diversity import broken_pairs_distance
    from pyvrp.search import LocalSearch, compute_neighbours
    from pyvrp.solve import SolveParams
    return (pyvrp, selective_route_exchange, broken_pairs_distance,
            LocalSearch, compute_neighbours, SolveParams())


def build_data(pyvrp, task):
    nodes = np.asarray(task.ins["nodes"], dtype=float)
    km = np.asarray(task.ins["distance"], dtype=float)
    cap = task.c["routing"]["capacity_kg"]
    # All published projections have integer source loads as fractions of capacity.
    ratios = [Fraction(float(w / cap)).limit_denominator(1000000) for w in nodes[:, 3]]
    denominator = math.lcm(*(v.denominator for v in ratios))
    native_capacity = denominator * max(1, math.ceil(cap / denominator))
    loads = [int(v * native_capacity) for v in ratios]
    if native_capacity > 2**52 or max(abs(w - n * cap / native_capacity)
                                       for w, n in zip(nodes[:, 3], loads)) > 1.e-6:
        raise ValueError("Cannot faithfully integerise this source's physical loads")

    money_scale = 10000.
    time_scale = money_scale * task.model.cold
    if time_scale <= 0:
        raise ValueError("Cold-chain time price must be positive")
    # Serving j consumes at least its incoming travel and service time.
    # This arc term is a lower bound on the complete mass-weighted age loss.
    travel = km / task.c["routing"]["speed_km_per_min"]
    age_lb = task.model.price * task.model.rate * nodes[None, :, 3] * (travel + nodes[None, :, 6])
    arc_cost = task.c["money"]["distance_U_per_km"] * km + age_lb
    # Native route duration ends at the last delivery. The return leg contributes
    # refrigeration to the arc objective and is enforced in the customer windows.
    arc_cost[:, 0] += task.model.cold * travel[:, 0]
    arcs = np.rint(money_scale * arc_cost).astype(np.int64)
    np.fill_diagonal(arcs, 0)
    durations = np.rint(travel * time_scale).astype(np.int64)
    durations[:, 0] = 0
    windows = np.rint(nodes[:, 4:7] * time_scale).astype(np.int64)
    latest = np.minimum(nodes[:, 5], nodes[0, 5] - nodes[:, 6] - travel[:, 0])
    windows[:, 1] = np.rint(latest * time_scale).astype(np.int64)
    depot = pyvrp.Depot(x=round(nodes[0, 1] * 1000), y=round(nodes[0, 2] * 1000),
                        tw_early=int(windows[0, 0]), tw_late=int(windows[0, 1]))
    clients = [pyvrp.Client(x=round(r[1]*1000), y=round(r[2]*1000), delivery=[loads[i]],
                            tw_early=int(windows[i, 0]), tw_late=int(windows[i, 1]),
                            service_duration=int(windows[i, 2])) for i, r in enumerate(nodes) if i]
    vehicle = pyvrp.VehicleType(num_available=len(clients), capacity=[native_capacity],
                                tw_early=int(windows[0, 0]), tw_late=int(windows[0, 1]),
                                max_duration=round(task.model.max_age * time_scale),
                                unit_distance_cost=1, unit_duration_cost=1)
    return pyvrp.ProblemData(clients, [depot], [vehicle], [arcs], [durations])


def search(prepared, task, clock, seed):
    pyvrp, crossover, diversity, LocalSearch, neighbours, params = prepared
    if not clock.events:
        clock.initialize()
    parent = clock.events[0]["routes"]
    data = build_data(pyvrp, task)
    rng = pyvrp.RandomNumberGenerator(seed=int(seed))
    ls = LocalSearch(data, rng, neighbours(data, params.neighbourhood))
    for operator in params.node_ops:
        ls.add_node_operator(operator(data))
    for operator in params.route_ops:
        ls.add_route_operator(operator(data))
    population = pyvrp.Population(diversity, params.population)
    penalties = pyvrp.PenaltyManager.init_from(data, params.penalty)
    initial = [pyvrp.Solution(data, parent)]
    initial.extend(pyvrp.Solution.make_random(data, rng)
                   for _ in range(params.population.min_pop_size - 1))
    counts = dict(offspring=0, native_feasible=0, strict_feasible=0, accepted=0)

    def search_and_score(solution, evaluator):
        candidate = ls(solution, evaluator)
        counts["offspring"] += 1
        if not candidate.is_feasible() or time.perf_counter() >= clock.deadline:
            return candidate
        counts["native_feasible"] += 1
        routes = tuple(tuple(int(i) for i in r.visits()) for r in candidate.routes())
        exact = [task.route(r) for r in routes]
        if all(r.feasible for r in exact):
            counts["strict_feasible"] += 1
            u = math.fsum(r.net_benefit for r in exact)
            if u > clock.events[-1]["score"]["net_benefit_U"] + 1.e-7:
                counts["accepted"] += int(clock.offer(routes, counts["offspring"]))
        return candidate

    algo = pyvrp.GeneticAlgorithm(data, penalties, rng, population, search_and_score,
                                  crossover, initial, params.genetic)
    result = algo.run(lambda cost: time.perf_counter() >= clock.deadline,
                      collect_stats=False, display=False)
    return dict(iterations=result.num_iterations, forwards=0, package_version="0.11.3", **counts)
