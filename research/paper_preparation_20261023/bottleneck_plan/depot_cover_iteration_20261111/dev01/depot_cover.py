"""Economic cover of one short route by insertions into preserved route sequences."""
from collections import Counter
from itertools import combinations
import math
import time


EPS = 1e-7
CELL_CALLS = 12_000
DONOR_CALLS = 3_000
MAX_DONORS = 8
MAX_SWEEPS = 2


def interleavings(base, insert):
    """Generate each merge of two disjoint ordered customer lists once."""
    for positions in combinations(range(len(base) + len(insert)), len(insert)):
        selected = set(positions)
        kept, added = iter(base), iter(insert)
        yield tuple(next(added if i in selected else kept)
                    for i in range(len(base) + len(insert)))


def cover(tables, full, *, joint):
    """Each receiver supplies one column; selected masks partition the donor."""
    states = {0: (0.0, ())}
    for index, table in tables:
        next_states = {}
        for covered, (gain, picked) in states.items():
            for mask, (delta, route) in table.items():
                if covered & mask or (not joint and mask not in (0, full)):
                    continue
                combined = covered | mask
                candidate = (gain + delta, picked + ((index, route),))
                if combined not in next_states or candidate[0] > next_states[combined][0]:
                    next_states[combined] = candidate
        states = next_states
    return states.get(full)


def donor_move(task, routes, donor, receivers, *, joint, counts, cutoff, now):
    source = routes[donor]
    full = (1 << len(source)) - 1
    requests = len(receivers) + 1 + sum(
        math.comb(len(routes[i]) + mask.bit_count(), mask.bit_count())
        for i in receivers for mask in range(1, full + 1)
    )
    if requests > DONOR_CALLS:
        counts["donor_domain_too_large"] += 1
        return None
    if requests > CELL_CALLS - counts["route_requests"]:
        counts["cell_domain_remaining_insufficient"] += 1
        return None

    def evaluate(route):
        counts["route_requests"] += 1
        return task.route(route)

    original = evaluate(source).net_benefit
    tables = []
    for index in receivers:
        base = routes[index]
        old = evaluate(base).net_benefit
        table = {0: (0.0, base)}
        for mask in range(1, full + 1):
            inserted = tuple(customer for bit, customer in enumerate(source) if mask & (1 << bit))
            for route in interleavings(base, inserted):
                if now() >= cutoff:
                    counts["donor_time_cut"] += 1
                    return None
                row = evaluate(route)
                if row.feasible:
                    delta = row.net_benefit - old
                    if mask not in table or delta > table[mask][0]:
                        table[mask] = (delta, route)
        tables.append((index, table))
    counts["donor_complete"] += 1
    solution = cover(tables, full, joint=joint)
    if solution is None:
        counts["donor_no_feasible_cover"] += 1
        return None
    delta, picked = solution
    counts["donor_feasible_cover"] += 1
    return delta - original, picked


def polish(task, routes, value, *, neighbors, joint, start, deadline, now=time.perf_counter):
    """Accept complete strictly improving covers within the original 60 s clock."""
    counts = Counter()
    history = []
    distance = task.ins["distance"]
    cutoff = deadline - .10
    for _ in range(MAX_SWEEPS):
        if now() >= cutoff:
            reason = "TIME"
            break
        donors = sorted((i for i, r in enumerate(routes) if len(r) <= 3),
                        key=lambda i: (-(distance[0][routes[i][0]] + distance[routes[i][-1]][0]), routes[i]))
        best = None
        for donor in donors[:MAX_DONORS]:
            if now() >= cutoff:
                break
            source = routes[donor]
            ordered = sorted((i for i in range(len(routes)) if i != donor),
                             key=lambda i: (min(distance[a][b] for a in source for b in routes[i]), routes[i]))
            receivers = ordered[:neighbors]
            if not receivers:
                continue
            completed = counts["donor_complete"]
            result = donor_move(task, routes, donor, receivers, joint=joint, counts=counts,
                                cutoff=cutoff, now=now)
            if len(ordered) > neighbors and counts["donor_complete"] > completed:
                counts["complete_with_unvisited_receivers"] += 1
            if result is not None and result[0] > EPS and (best is None or result[0] > best[0]):
                best = result[0], donor, result[1]
        if best is None:
            reason = "TIME" if now() >= cutoff else "NO_IMPROVING_COMPLETED_COVER"
            break
        if now() >= deadline - .03:
            reason = "AUDIT_RESERVE"
            break
        gain, donor, picked = best
        updates = dict(picked)
        proposal = tuple(updates.get(i, route) for i, route in enumerate(routes) if i != donor)
        score = task.evaluate(proposal, audit=True)
        accepted_at = now()
        if not score["independently_audited"] or abs(score["net_benefit_U"] - (value + gain)) > EPS:
            raise ValueError("Depot cover and strict whole-solution audit disagree")
        if accepted_at > deadline:
            counts["late"] += 1
            reason = "LATE_AUDIT"
            break
        if score["net_benefit_U"] <= value + EPS:
            reason = "NO_STRICT_IMPROVEMENT"
            break
        recipients = sum(routes[i] != route for i, route in picked)
        removed_size = len(routes[donor])
        routes, value = proposal, score["net_benefit_U"]
        counts["multi_receiver_accepts"] += recipients > 1
        history.append(dict(score=score, routes=routes, elapsed_s=accepted_at - start,
                            selected=1, changed_receivers=recipients, removed_route_size=removed_size,
                            gain_U=gain))
    else:
        reason = "SWEEP_LIMIT"
    return dict(history=history, counts=dict(counts), exit=reason)
