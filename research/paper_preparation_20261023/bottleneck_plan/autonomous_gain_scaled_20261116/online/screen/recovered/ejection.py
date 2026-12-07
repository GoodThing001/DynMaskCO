"""Bounded route elimination with strict evaluation of closed insertion chains."""
from collections import Counter
from math import fsum, isclose
from time import perf_counter

EPS = 1e-7


class SearchLimit(Exception):
    pass


def insert(route, customer, position):
    return route[:position] + (customer,) + route[position:]


def replace(routes, index, route):
    return routes[:index] + (route,) + routes[index + 1:]


class Search:
    def __init__(self, task, deadline, now):
        self.task = task
        self.distance = task.ins["distance"]
        self.nodes = task.ins["nodes"]
        self.deadline = deadline - .1
        self.now = now
        self.counts = Counter()

    def check(self):
        if self.now() >= self.deadline:
            raise SearchLimit("TIME")
        if self.now() >= self.donor_deadline:
            raise SearchLimit("DONOR_TIME")
        requests = self.counts["route_requests"]
        if requests >= 180_000:
            raise SearchLimit("SOFT_REQUEST_LIMIT")
        if requests - self.donor_requests >= 25_000:
            raise SearchLimit("DONOR_REQUEST_LIMIT")

    def route(self, route):
        self.check()
        self.counts["route_requests"] += 1
        return self.task.route(route)

    def positions(self, route, customer):
        d = self.distance
        edges = zip((0,) + route, route + (0,))
        return sorted((d[a][customer] + d[customer][b] - d[a][b], i)
                      for i, (a, b) in enumerate(edges))

    def chains(self, routes, values, customer, depth, visited, moved):
        self.check()
        receivers = []
        for i, route in enumerate(routes):
            if i not in visited:
                positions = self.positions(route, customer)
                receivers.append((positions[0][0], i, positions))
        continuation = []
        for _, i, positions in sorted(receivers)[:8]:
            route = routes[i]
            for _, position in positions:
                new = insert(route, customer, position)
                score = self.route(new)
                if score.feasible:
                    yield replace(routes, i, new), replace(values, i, score.net_benefit), moved
            if not depth:
                continue
            choices = sorted((self.distance[customer][v], v, j) for j, v in enumerate(route)
                             if v not in moved and v != customer)[:2]
            for _, displaced, j in choices:
                residual = route[:j] + route[j+1:]
                for _, position in self.positions(residual, customer)[:3]:
                    new = insert(residual, customer, position)
                    score = self.route(new)
                    if score.feasible:
                        adjusted = (score.net_benefit - values[i]
                                    + self.task.model.price * self.nodes[displaced][3])
                        continuation.append((-adjusted, i, displaced, new, score.net_benefit))
        for _, i, displaced, route, value in sorted(continuation)[:2]:
            yield from self.chains(replace(routes, i, route), replace(values, i, value),
                                   displaced, depth - 1, visited | {i}, moved + (customer, displaced))

    def eliminate(self, routes, donor, depth):
        self.donor_deadline = self.now() + 1
        self.donor_requests = self.counts["route_requests"]
        pending = sorted(routes[donor], key=lambda c: (self.nodes[c][5], -self.nodes[c][3], c))
        remaining = routes[:donor] + routes[donor+1:]
        beam = [(remaining, tuple(self.route(r).net_benefit for r in remaining), ())]
        for customer in pending:
            candidates = {}
            for partial, values, history in beam:
                for new, new_values, chain in self.chains(partial, values, customer, depth, set(), ()):
                    moves = history + ((chain,) if chain else ())
                    if new not in candidates or (len(moves), moves) < (
                            len(candidates[new][2]), candidates[new][2]):
                        candidates[new] = (new, new_values, moves)
            beam = sorted(candidates.values(), key=lambda item: (-fsum(item[1]), item[0]))[:4]
            if not beam:
                return []
        return [(fsum(values), new, history) for new, values, history in beam]


def polish(task, routes, value, depth, *, start, deadline, now=perf_counter):
    search = Search(task, deadline, now)
    history = []
    late = False
    reason = "NO_COMPLETE_CHAIN"
    for _ in range(2):
        if now() >= search.deadline:
            reason = "TIME"
            break
        if len(routes) < 2:
            break
        d = search.distance
        donors = sorted((-(d[0][r[0]] + d[r[-1]][0]) / len(r), r, i)
                        for i, r in enumerate(routes) if 1 <= len(r) <= 20)
        best = None
        truncated = None
        for _, source, donor in donors[:4]:
            search.counts["donors_started"] += 1
            try:
                candidates = search.eliminate(routes, donor, depth)
            except SearchLimit as exc:
                truncated = str(exc)
                search.counts[truncated] += 1
                if truncated in ("TIME", "SOFT_REQUEST_LIMIT"):
                    break
                continue
            search.counts["donors_finished"] += 1
            search.counts["closed_solutions"] += len(candidates)
            for estimate, candidate, moves in candidates:
                if estimate > value + EPS and (best is None or estimate > best[0] + EPS):
                    best = estimate, candidate, moves, source
        if best is None:
            reason = truncated or ("NO_ECONOMIC_IMPROVEMENT" if search.counts["closed_solutions"]
                                   else "NO_COMPLETE_CHAIN")
            break
        if now() >= deadline:
            reason = "TIME"
            break
        estimate, candidate, moves, source = best
        score = task.evaluate(candidate, audit=True)
        finished = now()
        if not isclose(score["net_benefit_U"], estimate, rel_tol=0, abs_tol=EPS):
            raise ValueError("Complete route economics differ from chain economics")
        if not score["independently_audited"]:
            raise ValueError("Unaudited chain")
        if finished > deadline:
            late, reason = True, "LATE_AUDIT"
            break
        if score["net_benefit_U"] <= value + EPS:
            break
        history.append(dict(routes=candidate, score=score, elapsed_s=finished-start,
                            ejected_chains=moves, source_route=source,
                            gain_U=score["net_benefit_U"]-value))
        routes, value = candidate, score["net_benefit_U"]
        reason = "ACCEPTED"
    return dict(history=history, counts=dict(search.counts), exit=reason, late=late)
