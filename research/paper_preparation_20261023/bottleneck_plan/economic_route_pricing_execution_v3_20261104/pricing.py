"""Bounded route pricing over an externally supplied exact route oracle.

No project instance, checkpoint, or evaluator is imported by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import fsum, isfinite
from time import perf_counter
from typing import Callable


@dataclass(frozen=True)
class RouteColumn:
    route: tuple[int, ...]
    quality_loss_U: float
    distance_cost_U: float
    refrigeration_cost_U: float

    @property
    def cost_U(self) -> float:
        return fsum((self.quality_loss_U, self.distance_cost_U,
                     self.refrigeration_cost_U))


def exact_cover(routes, customers: tuple[int, ...]) -> bool:
    return sorted(i for route in routes for i in route) == list(customers)


def reduced_cost(column: RouteColumn, dual: dict[int, float]) -> float:
    return column.cost_U - fsum(dual[i] for i in column.route)


def require_column(column: RouteColumn, customers: tuple[int, ...]) -> None:
    if not column.route or len(set(column.route)) != len(column.route):
        raise ValueError("route must be nonempty and simple")
    if any(i not in customers for i in column.route):
        raise ValueError("route contains unknown customer")
    if any(not isfinite(v) or v < 0 for v in
           (column.quality_loss_U, column.distance_cost_U,
            column.refrigeration_cost_U)):
        raise ValueError("exact route cost components required")


def candidate_graph(customers: tuple[int, ...], travel: dict[tuple[int, int], float],
                    neighbors: int = 12) -> dict[int, tuple[int, ...]]:
    """Fixed directed nearest-neighbor graph; this is a proposal graph only."""
    return {i: tuple(sorted((j for j in customers if j != i),
                            key=lambda j: (travel[i, j], j))[:neighbors])
            for i in customers}


def price_round(*, customers: tuple[int, ...], existing: set[tuple[int, ...]],
                dual: dict[int, float], travel: dict[tuple[int, int], float],
                depot_travel: dict[int, tuple[float, float]], distance_U_per_km: float,
                exact_route: Callable[[tuple[int, ...]], RouteColumn | None],
                use_dual_priority: bool, deadline: float,
                max_length: int = 5, beam_width: int = 32,
                max_expansions: int = 2000, max_scored: int = 96,
                max_new_columns: int = 24) -> tuple[list[RouteColumn], dict]:
    """Expand bounded prefixes; only complete oracle results enter the pool.

    Prefix scores rank work and are not lower bounds or dominance certificates.
    The oracle must apply the frozen canonical dispatch and all route constraints.
    """
    graph = candidate_graph(customers, travel)
    beam = [(i,) for i in customers]
    proposals = []
    expansions = 0
    for length in range(2, max_length + 1):
        next_beam = []
        for prefix in beam:
            for j in graph[prefix[-1]]:
                if perf_counter() >= deadline or expansions >= max_expansions:
                    break
                if j in prefix:
                    continue
                route = prefix + (j,)
                expansions += 1
                proxy = distance_U_per_km * fsum((depot_travel[route[0]][0],
                    *(travel[a, b] for a, b in zip(route, route[1:])),
                    depot_travel[route[-1]][1]))
                if use_dual_priority:
                    proxy -= fsum(dual[i] for i in route)
                next_beam.append((proxy, route))
            if perf_counter() >= deadline or expansions >= max_expansions:
                break
        next_beam.sort(key=lambda item: (item[0], item[1]))
        beam = [route for _, route in next_beam[:beam_width]]
        proposals.extend(beam[:max_scored // (max_length - 1)])
        if not beam or perf_counter() >= deadline or expansions >= max_expansions:
            break
    seen = set(existing)
    accepted = []
    scored = 0
    negative = 0
    late = 0
    for route in proposals:
        if perf_counter() >= deadline or scored >= max_scored:
            break
        if route in seen:
            continue
        seen.add(route)
        scored += 1
        column = exact_route(route)
        if perf_counter() >= deadline:
            late += 1
            break
        if column is None:
            continue
        require_column(column, customers)
        if column.route != route:
            raise ValueError("oracle route identity differs")
        rc = reduced_cost(column, dual)
        if rc < -1e-7:
            negative += 1
            accepted.append((rc, column))
    accepted.sort(key=lambda item: (item[0], item[1].route))
    return ([column for _, column in accepted[:max_new_columns]],
            dict(expansions=expansions, exact_requests=scored,
                 negative_columns=negative, admitted_columns=min(len(accepted), max_new_columns),
                 late_candidates=late))
