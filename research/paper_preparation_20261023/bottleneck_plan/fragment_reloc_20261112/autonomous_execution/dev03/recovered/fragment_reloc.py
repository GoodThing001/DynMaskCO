"""Bounded customer-fragment cross-route economic redistribution (v2).

FRAGMENT_RELOC_20261112 autonomous execution reference implementation.

H1 (single-source): carve a bounded contiguous fragment (1..MAX_FRAGMENT
customers) from ONE source route of any length, retain the residual source
route in order, and redistribute the fragment across up to ``neighbors``
receiver routes via order-preserving interleaving and a joint subset-partition
DP. Strict cold-chain economic columns; whole-solution audit inside the shared
60 s clock.

H1 ablation (``whole_only=True``): same code path, but the source must be a
whole route of at most MAX_FRAGMENT customers (residual empty), recovering the
historical short-route cover donor rule.

H2 (dual-source): two source routes each contribute a bounded contiguous
fragment. The two residuals are retained in order and both fragments are
jointly redistributed across a receiver pool (the two residuals plus
``neighbors`` other routes) with one DP; a residual absorbs only the other
source's fragment, and other routes absorb either. The finite parameter range
and selection basis are documented; the locked H2 config is fixed after dev01.

Request protection: the per-cell column budget (CELL_CALLS) is checked before
every route evaluation. Hard protections (CELL_CALLS / DONOR_CALLS /
H2_INTERLEAVE_CAP / H2_MAX_PAIRS) are separated from preregistered
neighbourhood pruning (MAX_SOURCES / MAX_FRAGMENTS_PER_SOURCE / MAX_RECEIVERS).
"""
from collections import Counter
from itertools import combinations
import time

EPS = 1e-7
CELL_CALLS = 60_000
DONOR_CALLS = 6_000
# Total per-cell core-strict increment for a fragment arm (column enumeration
# CELL_CALLS + residual/original evaluations + online whole-solution audits).
FRAGMENT_BUDGET_INCREMENT = 100_000
MAX_SOURCES = 4
MAX_RECEIVERS = 4
MAX_FRAGMENT = 3
MAX_FRAGMENTS_PER_SOURCE = 8
MAX_SWEEPS = 2

H2_MAX_SOURCES = 2
# H2 config v3: dev02's TIGHT cap (combined=4) made 3+3=6 pairs impossible, so
# long-route geometries were never enumerated. Rise the combined cap to 6 so the
# dual-source exchange is actually tested on long routes; keep the other caps.
H2_MAX_FRAGMENTS_PER_SOURCE = 2
H2_MAX_RECEIVERS = 1
H2_MAX_COMBINED = 6
H2_INTERLEAVE_CAP = 100
H2_MAX_PAIRS = 6


class CellExhausted(Exception):
    """Per-cell column budget reached; abort the current domain."""


def interleavings(base, insert):
    """Generate each order-preserving merge of two disjoint ordered lists once."""
    for positions in combinations(range(len(base) + len(insert)), len(insert)):
        selected = set(positions)
        kept, added = iter(base), iter(insert)
        yield tuple(next(added if i in selected else kept)
                    for i in range(len(base) + len(insert)))


def merge_sequences(seqs, cap):
    """Yield interleavings of several ordered sequences preserving each one's
    internal order, up to ``cap`` yields."""
    seqs = tuple(tuple(s) for s in seqs if s)
    if not seqs:
        yield ()
        return
    yielded = [0]

    def rec(current):
        if yielded[0] >= cap:
            return
        if not any(current):
            yielded[0] += 1
            yield ()
            return
        for i in range(len(current)):
            seq = current[i]
            if not seq:
                continue
            rest = list(current)
            rest[i] = seq[1:]
            for tail in rec(tuple(rest)):
                yield (seq[0],) + tail

    yield from rec(seqs)


def segments(route, k, whole_only):
    """Yield ``(residual, fragment)`` pairs.

    ``whole_only=True`` emits only ``((), route)`` when ``0 < len(route) <= k``
    (historical short-route donor rule). ``whole_only=False`` emits every
    contiguous fragment of size ``1..k``, size-3 first, residual equal to the
    route with the fragment spliced out.
    """
    if whole_only:
        if 0 < len(route) <= k:
            yield (), route
        return
    n = len(route)
    for size in range(min(k, n), 0, -1):
        for i in range(n - size + 1):
            j = i + size
            yield route[:i] + route[j:], route[i:j]


def cover(tables, full):
    """Each receiver supplies one column; selected masks partition the fragment."""
    states = {0: (0.0, ())}
    for index, table in tables:
        next_states = {}
        for covered, (gain, picked) in states.items():
            for mask, (delta, route) in table.items():
                if covered & mask:
                    continue
                combined = covered | mask
                added = () if mask == 0 else ((index, route),)
                candidate = (gain + delta, picked + added)
                if combined not in next_states or candidate[0] > next_states[combined][0]:
                    next_states[combined] = candidate
        states = next_states
    return states.get(full)


def _sources(routes, distance):
    return sorted((i for i, r in enumerate(routes) if r),
                  key=lambda i: (-(distance[0][routes[i][0]] + distance[routes[i][-1]][0]), routes[i]))


def relocate(task, routes, source_idx, receivers, *, whole_only, counts, cutoff, now):
    """H1 single-source fragment relocation.

    Returns ``(gain, residual, picked, fragment_length)`` or ``None``.
    """
    source = routes[source_idx]
    if not source:
        return None
    if counts["route_requests"] >= CELL_CALLS:
        counts["cell_domain_remaining_insufficient"] += 1
        return None

    def evaluate(route):
        if counts["route_requests"] >= CELL_CALLS:
            raise CellExhausted()
        counts["route_requests"] += 1
        return task.route(route)

    try:
        original = evaluate(source).net_benefit
    except CellExhausted:
        counts["cell_domain_remaining_insufficient"] += 1
        return None

    best = None
    emitted = 0
    fully_enumerated = True
    try:
        for residual, fragment in segments(source, MAX_FRAGMENT, whole_only):
            if now() >= cutoff or emitted >= MAX_FRAGMENTS_PER_SOURCE:
                fully_enumerated = False
                break
            emitted += 1
            counts["fragment_size_" + str(len(fragment)) + "_checked"] += 1
            full = (1 << len(fragment)) - 1
            residual_value = 0.0
            if residual:
                row = evaluate(residual)
                if not row.feasible:
                    counts["residual_infeasible"] += 1
                    continue
                residual_value = row.net_benefit
            tables = []
            for index in receivers:
                base = routes[index]
                old = evaluate(base).net_benefit
                table = {0: (0.0, base)}
                for mask in range(1, full + 1):
                    inserted = tuple(c for bit, c in enumerate(fragment) if mask & (1 << bit))
                    for route in interleavings(base, inserted):
                        if now() >= cutoff:
                            counts["fragment_time_cut"] += 1
                            fully_enumerated = False
                            return None
                        row = evaluate(route)
                        if row.feasible:
                            delta = row.net_benefit - old
                            if mask not in table or delta > table[mask][0]:
                                table[mask] = (delta, route)
                tables.append((index, table))
            solution = cover(tables, full)
            if solution is not None:
                counts["donor_feasible_cover"] += 1
                delta, picked = solution
                gain = residual_value - original + delta
                if gain > EPS and (best is None or gain > best[0]):
                    best = (gain, residual, picked, len(fragment))
            else:
                counts["donor_no_feasible_cover"] += 1
            if counts["route_requests"] > DONOR_CALLS:
                counts["donor_domain_too_large"] += 1
                fully_enumerated = False
                break
    except CellExhausted:
        counts["cell_domain_remaining_insufficient"] += 1
        fully_enumerated = False
    if emitted == 0:
        counts["donor_skipped"] += 1
    elif fully_enumerated:
        counts["donor_complete"] += 1
    else:
        counts["donor_truncated"] += 1
    return best


def _dual_table_single(task, base, fragment, counts, cutoff, now):
    """Column table for a receiver absorbing ONE fragment (residual case)."""
    old = task.route(base).net_benefit
    counts["route_requests"] += 1
    table = {0: (0.0, base)}
    full = (1 << len(fragment)) - 1
    for mask in range(1, full + 1):
        inserted = tuple(c for bit, c in enumerate(fragment) if mask & (1 << bit))
        for route in interleavings(base, inserted):
            if now() >= cutoff:
                counts["fragment_time_cut"] += 1
                raise CellExhausted()
            if counts["route_requests"] >= CELL_CALLS:
                raise CellExhausted()
            row = task.route(route)
            counts["route_requests"] += 1
            if row.feasible:
                delta = row.net_benefit - old
                if mask not in table or delta > table[mask][0]:
                    table[mask] = (delta, route)
    return table


def _dual_table_both(task, base, f1, f2, counts, cutoff, now):
    """Column table for a receiver absorbing BOTH fragments (other-route case).

    Masks are in combined space: low |f1| bits = f1 customers, high bits = f2.
    """
    old = task.route(base).net_benefit
    counts["route_requests"] += 1
    table = {0: (0.0, base)}
    n1, n2 = len(f1), len(f2)
    full = (1 << (n1 + n2)) - 1
    for mask in range(1, full + 1):
        m1 = mask & ((1 << n1) - 1)
        m2 = mask >> n1
        f1_sub = tuple(c for bit, c in enumerate(f1) if m1 & (1 << bit))
        f2_sub = tuple(c for bit, c in enumerate(f2) if m2 & (1 << bit))
        for route in merge_sequences((base, f1_sub, f2_sub), H2_INTERLEAVE_CAP):
            if now() >= cutoff:
                counts["fragment_time_cut"] += 1
                raise CellExhausted()
            if counts["route_requests"] >= CELL_CALLS:
                raise CellExhausted()
            row = task.route(route)
            counts["route_requests"] += 1
            if row.feasible:
                delta = row.net_benefit - old
                if mask not in table or delta > table[mask][0]:
                    table[mask] = (delta, route)
    return table


def dual_move(task, routes, s1, s2, receivers, *, counts, cutoff, now):
    """H2 dual-source fragment exchange for one fixed source pair.

    Returns ``(gain, residual1, residual2, picked, len_f1, len_f2)`` or ``None``.
    """
    if s1 == s2:
        return None
    src1, src2 = routes[s1], routes[s2]

    def evaluate(route):
        if counts["route_requests"] >= CELL_CALLS:
            raise CellExhausted()
        counts["route_requests"] += 1
        return task.route(route)

    try:
        original1 = evaluate(src1).net_benefit
        original2 = evaluate(src2).net_benefit
        best = None
        pairs = 0
        f1_list = list(segments(src1, MAX_FRAGMENT, False))[:H2_MAX_FRAGMENTS_PER_SOURCE]
        f2_list = list(segments(src2, MAX_FRAGMENT, False))[:H2_MAX_FRAGMENTS_PER_SOURCE]
        for residual1, f1 in f1_list:
            for residual2, f2 in f2_list:
                if now() >= cutoff:
                    counts["dual_time_cut"] += 1
                    return None
                if len(f1) + len(f2) > H2_MAX_COMBINED:
                    continue
                if pairs >= H2_MAX_PAIRS:
                    counts["dual_pairs_truncated"] += 1
                    return best
                pairs += 1
                rv1 = 0.0
                if residual1:
                    row = evaluate(residual1)
                    if not row.feasible:
                        counts["residual_infeasible"] += 1
                        continue
                    rv1 = row.net_benefit
                rv2 = 0.0
                if residual2:
                    row = evaluate(residual2)
                    if not row.feasible:
                        counts["residual_infeasible"] += 1
                        continue
                    rv2 = row.net_benefit
                tables = []
                # Residual r1 absorbs only f2 (high bits in combined space).
                if residual1:
                    t = _dual_table_single(task, residual1, f2, counts, cutoff, now)
                    shifted = {0: t[0]} | {m << len(f1): v for m, v in t.items() if m}
                    tables.append((s1, shifted))
                # Residual r2 absorbs only f1 (low bits).
                if residual2:
                    t = _dual_table_single(task, residual2, f1, counts, cutoff, now)
                    tables.append((s2, t))
                # Other routes absorb both.
                for index in receivers:
                    tables.append((index, _dual_table_both(task, routes[index], f1, f2, counts, cutoff, now)))
                full = (1 << (len(f1) + len(f2))) - 1
                solution = cover(tables, full)
                if solution is None:
                    counts["dual_no_feasible_cover"] += 1
                    continue
                delta, picked = solution
                gain = (rv1 - original1) + (rv2 - original2) + delta
                if gain > EPS and (best is None or gain > best[0]):
                    best = (gain, residual1, residual2, picked, len(f1), len(f2))
        return best
    except CellExhausted:
        counts["cell_domain_remaining_insufficient"] += 1
        return None


def build_proposal(routes, source_idx, residual, picked):
    updates = dict(picked)
    out = []
    for i, route in enumerate(routes):
        if i == source_idx:
            if residual:
                out.append(residual)
            continue
        out.append(updates.get(i, route))
    return tuple(out)


def build_dual_proposal(routes, s1, s2, residual1, residual2, picked):
    updates = dict(picked)
    out = []
    for i, route in enumerate(routes):
        if i == s1:
            if i in updates:
                out.append(updates[i])  # r1 absorbed the other source's fragment
            elif residual1:
                out.append(residual1)
            continue
        if i == s2:
            if i in updates:
                out.append(updates[i])
            elif residual2:
                out.append(residual2)
            continue
        out.append(updates.get(i, route))
    return tuple(out)


def polish(task, routes, value, *, neighbors, whole_only, dual, start, deadline, now=time.perf_counter):
    """Accept complete strictly improving fragment relocations within the clock."""
    counts = Counter()
    history = []
    distance = task.ins["distance"]
    cutoff = deadline - 0.10
    for _ in range(MAX_SWEEPS):
        if now() >= cutoff:
            reason = "TIME"
            break
        best = None
        if dual:
            sources = _sources(routes, distance)[:H2_MAX_SOURCES]
            if len(sources) >= 2:
                s1 = sources[0]
                s2 = min(sources[1:], key=lambda j: min(distance[a][b] for a in routes[s1] for b in routes[j]))
                ordered = sorted((i for i in range(len(routes)) if i not in (s1, s2)),
                                 key=lambda i: (min(distance[a][b] for a in routes[s1] + routes[s2] for b in routes[i]), routes[i]))
                receivers = ordered[:neighbors]
                result = dual_move(task, routes, s1, s2, receivers, counts=counts, cutoff=cutoff, now=now)
                if result is not None and result[0] > EPS:
                    best = (s1, s2, result)
        else:
            for source_idx in _sources(routes, distance)[:MAX_SOURCES]:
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
                    best = (source_idx, result)
        if best is None:
            reason = "TIME" if now() >= cutoff else "NO_IMPROVING_COMPLETED_FRAGMENT"
            break
        if now() >= deadline - 0.03:
            reason = "AUDIT_RESERVE"
            break
        if dual:
            s1, s2, (gain, residual1, residual2, picked, len_f1, len_f2) = best
            proposal = build_dual_proposal(routes, s1, s2, residual1, residual2, picked)
            retained = bool(residual1 or residual2)
            fragment_length = len_f1 + len_f2
            changed_receivers = len(picked)
        else:
            source_idx, (gain, residual, picked, fragment_length) = best
            proposal = build_proposal(routes, source_idx, residual, picked)
            retained = bool(residual)
            changed_receivers = len(picked)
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
                            fragment_length=fragment_length, retained_source=retained,
                            changed_receivers=changed_receivers, gain_U=gain, dual=dual))
    else:
        reason = "SWEEP_LIMIT"
    return dict(history=history, counts=dict(counts), exit=reason)
