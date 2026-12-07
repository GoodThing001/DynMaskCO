"""Preserve complete route reinsertions at search limits."""
from math import fsum, isclose
from time import perf_counter

from ejection import EPS, Search, SearchLimit, insert, replace


def donor_order(routes, distance, expanded):
    ranked = sorted((-(distance[0][r[0]] + distance[r[-1]][0]) / len(r), r, i)
                    for i, r in enumerate(routes) if 1 <= len(r) <= 20)
    chosen = ranked[:4]
    if expanded:
        remaining = ranked[4:]
        queues = (iter(remaining), iter(sorted(remaining, key=lambda t: (len(t[1]), t[1], t[2]))))
        seen = {item[2] for item in chosen}
        for turn in range(min(8, len(remaining))):
            item = next(item for item in queues[turn % 2] if item[2] not in seen)
            chosen.append(item)
            seen.add(item[2])
    return chosen


class CompleteSearch(Search):
    def direct_chains(self, routes, values, customer):
        self.check()
        receivers = []
        for index, route in enumerate(routes):
            positions = self.positions(route, customer)
            receivers.append((positions[0][0], index, positions))
        for _, index, positions in sorted(receivers)[:self.receiver_limit]:
            route = routes[index]
            for _, position in positions:
                new = insert(route, customer, position)
                score = self.route(new)
                if score.feasible:
                    yield replace(routes, index, new), replace(values, index, score.net_benefit), ()

    def eliminate(self, routes, donor, depth, *, expanded=False):
        self.donor_deadline = self.now() + 1
        self.donor_requests = self.counts["route_requests"]
        pending = sorted(routes[donor], key=lambda c: (self.nodes[c][5], -self.nodes[c][3], c))
        remaining = routes[:donor] + routes[donor+1:]
        candidates, first = {}, None
        level = 0
        try:
            beam = [(remaining, tuple(self.route(r).net_benefit for r in remaining), ())]
            for level, customer in enumerate(pending, 1):
                candidates = {}
                for partial, values, history in beam:
                    chains = (self.direct_chains(partial, values, customer) if expanded else
                              self.chains(partial, values, customer, depth, set(), ()))
                    for new, new_values, chain in chains:
                        moves = history + ((chain,) if chain else ())
                        if new not in candidates or (len(moves), moves) < (
                                len(candidates[new][2]), candidates[new][2]):
                            candidates[new] = (new, new_values, moves)
                        if level == len(pending) and first is None:
                            first = dict(U=fsum(new_values), at=self.now())
                beam = sorted(candidates.values(), key=lambda item: (-fsum(item[1]), item[0]))[:4]
                if not beam:
                    break
            complete = [(fsum(values), new, moves) for new, values, moves in beam
                        if level == len(pending)]
            return complete, None
        except SearchLimit as exc:
            complete = []
            if level == len(pending):
                ranked = sorted(candidates.values(), key=lambda item: (-fsum(item[1]), item[0]))[:4]
                complete = [(fsum(values), new, moves) for new, values, moves in ranked]
            detail = dict(reason=str(exc), customer_step=level, pending_total=len(pending),
                          first_complete=first, best_complete_U=complete[0][0] if complete else None)
            return complete, detail


def polish(task, routes, value, depth, *, start, deadline, expanded=False, now=perf_counter, receiver_limit=12, sweeps=2):
    if expanded and depth:
        raise ValueError("Expanded search only supports direct reinsertion")
    search = CompleteSearch(task, deadline, now)
    search.receiver_limit = receiver_limit
    history, cuts = [], []
    late = False
    reason = "NO_COMPLETE_CHAIN"
    for sweep in range(sweeps):
        if now() >= search.deadline:
            reason = "TIME"
            break
        if len(routes) < 2:
            break
        best = None
        truncated = None
        for _, source, donor in donor_order(routes, search.distance, expanded):
            search.counts["donors_started"] += 1
            candidates, detail = search.eliminate(routes, donor, depth, expanded=True)
            if detail is None:
                search.counts["donors_finished"] += 1
            else:
                truncated = detail["reason"]
                search.counts[truncated] += 1
                cuts.append(dict(**detail, sweep=sweep, source_route=source,
                                 retained_candidates=len(candidates)))
            search.counts["closed_solutions"] += len(candidates)
            for estimate, candidate, moves in candidates:
                if estimate > value + EPS and (best is None or estimate > best[0] + EPS):
                    best = estimate, candidate, moves, source, detail
            if detail and truncated in ("TIME", "SOFT_REQUEST_LIMIT"):
                break
        if best is None:
            reason = truncated or ("NO_ECONOMIC_IMPROVEMENT" if search.counts["closed_solutions"]
                                   else "NO_COMPLETE_CHAIN")
            break
        if now() >= deadline:
            reason = "TIME"
            break
        estimate, candidate, moves, source, detail = best
        score = task.evaluate(candidate, audit=True)
        finished = now()
        actual = score["net_benefit_U"]
        if (not score["independently_audited"]
                or not isclose(actual, estimate, rel_tol=0, abs_tol=EPS)):
            raise ValueError("Independent audit differs from reinsertion score")
        if finished > deadline:
            late, reason = True, "LATE_AUDIT"
            break
        if actual <= value + EPS:
            break
        history.append(dict(routes=candidate, score=score, elapsed_s=finished-start,
                            ejected_chains=moves, source_route=source, gain_U=actual-value,
                            retained_after_cut=detail is not None))
        routes, value = candidate, actual
        reason = "ACCEPTED"
    return dict(history=history, counts=dict(search.counts), cuts=cuts, exit=reason, late=late)
