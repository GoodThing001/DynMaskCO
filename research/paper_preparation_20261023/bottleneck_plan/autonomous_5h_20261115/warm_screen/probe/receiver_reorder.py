"""Bounded route-order relaxation followed by whole-route reinsertion."""
from math import fsum, isclose
from time import perf_counter

from ejection import EPS, SearchLimit
from reinsertion import CompleteSearch, donor_order


def local_orders(route):
    seen = {route}
    for source, customer in enumerate(route):
        residual = route[:source] + route[source + 1:]
        for position in range(len(residual) + 1):
            candidate = residual[:position] + (customer,) + residual[position:]
            if candidate not in seen:
                seen.add(candidate)
                yield candidate
    for first in range(len(route) - 1):
        for last in range(first + 2, len(route) + 1):
            candidate = route[:first] + tuple(reversed(route[first:last])) + route[last:]
            if candidate not in seen:
                seen.add(candidate)
                yield candidate


def polish(task, routes, value, *, start, deadline):
    routes = tuple(map(tuple, routes))
    search = CompleteSearch(task, deadline, perf_counter)
    search.receiver_limit = 12
    search.donor_deadline = deadline
    search.donor_requests = 0
    history, cuts = [], []
    reason, late = "NO_ECONOMIC_IMPROVEMENT", False

    def accept(candidate, estimate, source, phase, truncated):
        nonlocal routes, value, late, reason
        if estimate <= value + EPS or perf_counter() >= deadline:
            return False
        score = task.evaluate(candidate, audit=True)
        finished = perf_counter()
        if not score["independently_audited"] or not isclose(
                score["net_benefit_U"], estimate, rel_tol=0, abs_tol=EPS):
            raise ValueError("Receiver relaxation independent audit mismatch")
        if finished > deadline:
            late, reason = True, "LATE_AUDIT"
            return False
        history.append(dict(routes=candidate, score=score, elapsed_s=finished-start,
            gain_U=score["net_benefit_U"]-value, ejected_chains=[], source_route=source,
            phase=phase, retained_after_cut=truncated))
        routes, value = candidate, score["net_benefit_U"]
        reason = "ACCEPTED"
        return True

    reordered = list(routes)
    estimate = value
    local_cut = False
    try:
        available = max(0, search.deadline-perf_counter())
        search.donor_deadline = min(search.deadline, perf_counter()+min(.5, .2*available))
        scores = [search.route(route).net_benefit for route in routes]
        ranked = []
        for index, route in enumerate(routes):
            if 2 <= len(route) <= 20:
                nominal = task.model.price*fsum(search.nodes[c][3] for c in route)
                ranked.append((-(nominal-scores[index])/len(route), route, index))
        for _, route, index in sorted(ranked)[:12]:
            search.counts["local_routes_started"] += 1
            for candidate in local_orders(route):
                score = search.route(candidate)
                if score.feasible and score.net_benefit > scores[index]+EPS:
                    estimate += score.net_benefit-scores[index]
                    scores[index] = score.net_benefit
                    reordered[index] = candidate
                    search.counts["local_complete_improvements"] += 1
            search.counts["local_routes_finished"] += 1
    except SearchLimit as exc:
        local_cut = True
        search.counts[str(exc)] += 1
        cuts.append(dict(phase="ORDER", reason=str(exc)))
    accept(tuple(reordered), estimate, (), "ORDER", local_cut)
    if late:
        return dict(history=history, counts=dict(search.counts), cuts=cuts, exit=reason, late=late)

    best = None
    for _, source, donor in donor_order(routes, search.distance, True):
        search.counts["donors_started"] += 1
        candidates, detail = search.eliminate(routes, donor, 0, expanded=True)
        if detail is None:
            search.counts["donors_finished"] += 1
        else:
            search.counts[detail["reason"]] += 1
            cuts.append(dict(phase="ELIMINATION", source_route=source,
                             retained_candidates=len(candidates), **detail))
        search.counts["closed_solutions"] += len(candidates)
        for estimate, candidate, moves in candidates:
            if estimate > value+EPS and (best is None or estimate > best[0]+EPS):
                best = estimate, candidate, source, detail is not None
        if detail and detail["reason"] in ("TIME", "SOFT_REQUEST_LIMIT"):
            if not history:
                reason = detail["reason"]
            break
    if best is not None:
        estimate, candidate, source, truncated = best
        accept(candidate, estimate, source, "ELIMINATION", truncated)
    return dict(history=history, counts=dict(search.counts), cuts=cuts, exit=reason, late=late)
