"""Bounded customer-fragment relocation across routes with strict economic columns.

FRAGMENT_RELOC_20261112. This is the reference implementation of the proposed
mechanism. It contains NO experiment-server access, NO weight loading, and NO
real route evaluation. It only defines the bounded-fragment relocation move,
the receiver column domain, the joint subset-partition DP, and the budgeted
acceptance loop against the frozen strict evaluator interface (``task.route`` /
``task.evaluate``), which the no-data acceptance tests stub out.

The direct ablation ``whole_only=True`` restricts the source to a whole route
of at most ``MAX_FRAGMENT`` customers, which recovers the historical short-route
cover donor rule and therefore isolates the "bounded fragment from an
arbitrary-length route" contribution.
"""
from collections import Counter
from itertools import combinations
import time

EPS = 1e-7
CELL_CALLS = 60_000          # per-cell fragment column request stop-loss
DONOR_CALLS = 6_000          # per-source column request stop-loss
MAX_SOURCES = 4              # top source routes per sweep
MAX_RECEIVERS = 4            # receiver routes per source
MAX_FRAGMENT = 3             # bounded fragment size k
MAX_FRAGMENTS_PER_SOURCE = 8  # per-source segment cap (size-3 first)
MAX_SWEEPS = 2


def interleavings(base, insert):
    """Generate each order-preserving merge of two disjoint ordered lists once."""
    for positions in combinations(range(len(base) + len(insert)), len(insert)):
        selected = set(positions)
        kept, added = iter(base), iter(insert)
        yield tuple(next(added if i in selected else kept)
                    for i in range(len(base) + len(insert)))


def segments(route, k, whole_only):
    """Yield ``(residual, fragment)`` pairs.

    ``whole_only=True`` reproduces the historical short-route donor rule: the
    only emitted pair is ``((), route)`` and only when ``0 < len(route) <= k``.
    ``whole_only=False`` emits every contiguous fragment of size ``1..k``, with
    the residual route equal to the route with that fragment spliced out.
    """
    if whole_only:
        if 0 < len(route) <= k:
            yield (), route
        return
    n = len(route)
    # Emit size-3 fragments first, then size-2, then size-1, so a per-source cap
    # favours the largest useful redistribution and still reaches every size.
    for size in range(min(k, n), 0, -1):
        for i in range(n - size + 1):
            j = i + size
            yield route[:i] + route[j:], route[i:j]


def cover(tables, full, *, joint):
    """Each receiver supplies one column; selected masks partition the fragment."""
    states = {0: (0.0, ())}
    for index, table in tables:
        next_states = {}
        for covered, (gain, picked) in states.items():
            for mask, (delta, route) in table.items():
                if covered & mask or (not joint and mask not in (0, full)):
                    continue
                combined = covered | mask
                added = () if mask == 0 else ((index, route),)
                candidate = (gain + delta, picked + added)
                if combined not in next_states or candidate[0] > next_states[combined][0]:
                    next_states[combined] = candidate
        states = next_states
    return states.get(full)


def relocate(task, routes, source_idx, receivers, *, whole_only, counts, cutoff, now):
    """Fragment relocation of one source route into a receiver pool.

    Returns ``(gain, residual, picked)`` for the best strictly improving move in
    the enumerated domain, or ``None``. ``picked`` maps receiver index to its
    chosen column route. ``residual`` is the source route with the fragment
    spliced out (``()`` when the whole route is the fragment).
    """
    source = routes[source_idx]
    if not source:
        return None
    if counts["route_requests"] >= CELL_CALLS:
        counts["cell_domain_remaining_insufficient"] += 1
        return None

    def evaluate(route):
        counts["route_requests"] += 1
        return task.route(route)

    original = evaluate(source).net_benefit
    best = None
    emitted = 0
    for residual, fragment in segments(source, MAX_FRAGMENT, whole_only):
        if now() >= cutoff or emitted >= MAX_FRAGMENTS_PER_SOURCE:
            break
        if counts["route_requests"] > CELL_CALLS:
            counts["cell_domain_remaining_insufficient"] += 1
            return None
        emitted += 1
        f = len(fragment)
        full = (1 << f) - 1
        residual_value = 0.0
        if residual:
            row = evaluate(residual)
            if not row.feasible:
                counts["residual_infeasible"] += 1
                continue
            residual_value = row.net_benefit
        tables = []
        feasible_cover = False
        for index in receivers:
            base = routes[index]
            old = evaluate(base).net_benefit
            table = {0: (0.0, base)}
            for mask in range(1, full + 1):
                inserted = tuple(c for bit, c in enumerate(fragment) if mask & (1 << bit))
                for route in interleavings(base, inserted):
                    if now() >= cutoff:
                        counts["fragment_time_cut"] += 1
                        return None
                    row = evaluate(route)
                    if row.feasible:
                        delta = row.net_benefit - old
                        if mask not in table or delta > table[mask][0]:
                            table[mask] = (delta, route)
            tables.append((index, table))
        solution = cover(tables, full, joint=True)
        if solution is not None:
            feasible_cover = True
            delta, picked = solution
            gain = residual_value - original + delta
            if gain > EPS and (best is None or gain > best[0]):
                best = (gain, residual, picked)
        if feasible_cover:
            counts["donor_feasible_cover"] += 1
        else:
            counts["donor_no_feasible_cover"] += 1
        if counts["route_requests"] > DONOR_CALLS:
            counts["donor_domain_too_large"] += 1
            break
    if best is not None:
        counts["donor_complete"] += 1
    return best


def build_proposal(routes, source_idx, residual, picked):
    """Assemble the candidate solution after one accepted fragment relocation."""
    updates = dict(picked)
    out = []
    for i, route in enumerate(routes):
        if i == source_idx:
            if residual:
                out.append(residual)
            continue
        out.append(updates.get(i, route))
    return tuple(out)


def polish(task, routes, value, *, neighbors, joint, whole_only, start, deadline, now=time.perf_counter):
    """Accept complete strictly improving fragment relocations within the clock."""
    counts = Counter()
    history = []
    distance = task.ins["distance"]
    cutoff = deadline - 0.10
    for _ in range(MAX_SWEEPS):
        if now() >= cutoff:
            reason = "TIME"
            break
        # Source routes sorted by round-trip-to-depot arc length (deadhead), the
        # transport-structure signal that the frozen recipe uses to rank donors.
        sources = sorted((i for i, r in enumerate(routes) if r),
                         key=lambda i: (-(distance[0][routes[i][0]] + distance[routes[i][-1]][0]), routes[i]))
        best = None
        for source_idx in sources[:MAX_SOURCES]:
            if now() >= cutoff:
                break
            source = routes[source_idx]
            ordered = sorted((i for i in range(len(routes)) if i != source_idx),
                             key=lambda i: (min(distance[a][b] for a in source for b in routes[i]), routes[i]))
            receivers = ordered[:neighbors]
            if not receivers:
                continue
            result = relocate(task, routes, source_idx, receivers, whole_only=whole_only,
                              counts=counts, cutoff=cutoff, now=now)
            if result is not None and result[0] > EPS and (best is None or result[0] > best[0]):
                best = result[0], source_idx, result[1], result[2]
        if best is None:
            reason = "TIME" if now() >= cutoff else "NO_IMPROVING_COMPLETED_FRAGMENT"
            break
        if now() >= deadline - 0.03:
            reason = "AUDIT_RESERVE"
            break
        gain, source_idx, residual, picked = best
        proposal = build_proposal(routes, source_idx, residual, picked)
        score = task.evaluate(proposal, audit=True)
        accepted_at = now()
        if not score["independently_audited"] or abs(score["net_benefit_U"] - (value + gain)) > EPS:
            raise ValueError("Fragment relocation and strict whole-solution audit disagree")
        if accepted_at > deadline:
            counts["late"] += 1
            reason = "LATE_AUDIT"
            break
        if score["net_benefit_U"] <= value + EPS:
            reason = "NO_STRICT_IMPROVEMENT"
            break
        routes, value = proposal, score["net_benefit_U"]
        history.append(dict(score=score, routes=routes, elapsed_s=accepted_at - start,
                            removed_route_size=len(picked), retained_source=bool(residual),
                            gain_U=gain))
    else:
        reason = "SWEEP_LIMIT"
    return dict(history=history, counts=dict(counts), exit=reason)
