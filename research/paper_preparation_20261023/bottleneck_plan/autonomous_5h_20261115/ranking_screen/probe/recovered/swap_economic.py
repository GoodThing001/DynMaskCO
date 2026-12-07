"""Strict-economic single relocation and SWAP* with bounded complete moves."""
from collections import Counter
from math import fsum, isclose
from time import perf_counter

from ejection import EPS, SearchLimit, insert
from reinsertion import donor_order


class MoveSearch:
    def __init__(self, task, deadline, now, priority='economic'):
        self.task = task
        self.deadline = deadline - 0.1
        self.now = now
        self.counts = Counter()
        self.best = None
        if priority not in ('economic', 'distance'):
            raise ValueError('Unknown complete-candidate priority')
        self.priority = priority
        self.economic_winner = None
        self.distance_winner = None
        self.positive_candidates = 0

    def distance(self, route):
        d = self.task.ins['distance']
        return fsum(d[a][b] for a,b in zip((0,)+route,route+(0,))) if route else 0.0

    def ranking(self):
        def fields(winner):
            if winner is None:
                return None
            estimate,candidate,move,customers,source_pair,gain,distance_gain = winner
            return dict(net_gain_U=gain,distance_gain_km=distance_gain,move=move,
                        customers=customers,routes=candidate)
        economic,distance = self.economic_winner,self.distance_winner
        return dict(positive_candidates=self.positive_candidates,
                    economic_winner=fields(economic),distance_winner=fields(distance),
                    selection_regret_U=economic[5]-distance[5] if economic else 0.0,
                    ranking_reversal=bool(economic and economic[5]>distance[5]+EPS
                                          and distance[6]>economic[6]+EPS),
                    economic_regret_positive=bool(economic and economic[5]>distance[5]+EPS),
                    different_winners=bool(economic and economic[1]!=distance[1]))

    def check(self):
        if self.now() >= self.deadline:
            raise SearchLimit("TIME")
        if self.counts["route_requests"] >= 180_000:
            raise SearchLimit("SOFT_REQUEST_LIMIT")

    def score(self, route):
        self.check()
        if not route:
            return 0.0
        self.counts["route_requests"] += 1
        result = self.task.route(route)
        return result.net_benefit if result.feasible else None

    def offer(self, routes, value, old_scores, i, j, left, right,
              left_score, right_score, move, customers):
        estimate = fsum((value, -old_scores[i], -old_scores[j], left_score, right_score))
        self.counts["closed_solutions"] += 1
        if estimate <= value + EPS:
            return
        candidate = list(routes)
        candidate[i], candidate[j] = left, right
        candidate = tuple(route for route in candidate if route)
        gain = estimate-value
        distance_gain = fsum((self.distance(routes[i]),self.distance(routes[j]),
                              -self.distance(left),-self.distance(right)))
        proposal = (estimate,candidate,move,customers,(routes[i],routes[j]),gain,distance_gain)
        self.positive_candidates += 1
        if self.economic_winner is None or estimate>self.economic_winner[0]+EPS:
            self.economic_winner = proposal
        if self.distance_winner is None or distance_gain>self.distance_winner[6]+EPS:
            self.distance_winner = proposal
        self.best = self.economic_winner if self.priority=='economic' else self.distance_winner

    def pairs(self, routes):
        distance = self.task.ins["distance"]
        selected = donor_order(routes, distance, True)
        directed = []
        for _, source, i in selected:
            self.check()
            neighbors = sorted((min(distance[a][b] for a in source for b in route), j)
                               for j, route in enumerate(routes) if j != i)[:12]
            directed.extend((i, j) for _, j in neighbors)
        return directed

    def scan(self, routes, value):
        self.best = None
        self.economic_winner = None
        self.distance_winner = None
        self.positive_candidates = 0
        old_scores = tuple(self.score(route) for route in routes)
        if any(score is None for score in old_scores):
            raise ValueError("The incumbent contains an infeasible route")
        pairs = self.pairs(routes)
        for i, j in pairs:
            self.counts["relocate_pairs"] += 1
            source, receiver = routes[i], routes[j]
            for position, customer in enumerate(source):
                residual = source[:position] + source[position + 1:]
                residual_score = self.score(residual)
                if residual_score is None:
                    continue
                for target in range(len(receiver) + 1):
                    new_receiver = insert(receiver, customer, target)
                    receiver_score = self.score(new_receiver)
                    if receiver_score is not None:
                        self.offer(routes, value, old_scores, i, j, residual, new_receiver,
                                   residual_score, receiver_score, "RELOCATE", (customer,))
        seen = set()
        for i, j in pairs:
            key = tuple(sorted((i, j)))
            if key in seen:
                continue
            seen.add(key)
            self.counts["swap_pairs"] += 1
            left, right = routes[i], routes[j]
            for left_position, a in enumerate(left):
                left_residual = left[:left_position] + left[left_position + 1:]
                for right_position, b in enumerate(right):
                    right_residual = right[:right_position] + right[right_position + 1:]
                    best_left = None
                    for target in range(len(left_residual) + 1):
                        candidate_left = insert(left_residual, b, target)
                        candidate_score = self.score(candidate_left)
                        if candidate_score is not None and (best_left is None or candidate_score > best_left[0] + EPS):
                            best_left = candidate_score, candidate_left
                    if best_left is None:
                        continue
                    for target in range(len(right_residual) + 1):
                        candidate_right = insert(right_residual, a, target)
                        right_score = self.score(candidate_right)
                        if right_score is not None:
                            self.offer(routes, value, old_scores, i, j, best_left[1], candidate_right,
                                       best_left[0], right_score, "SWAP_STAR", (a, b))


def polish(task, routes, value, *, start, deadline, now=perf_counter, priority='economic'):
    routes = tuple(map(tuple, routes))
    search = MoveSearch(task, deadline, now, priority)
    history, cuts = [], []
    sweeps = []
    reason, late = "NO_ECONOMIC_IMPROVEMENT", False
    for sweep in range(2):
        truncated = None
        try:
            search.scan(routes, value)
        except SearchLimit as exc:
            truncated = str(exc)
            search.counts[truncated] += 1
            cuts.append(dict(sweep=sweep, reason=truncated, retained_candidates=int(search.best is not None)))
        ranking = search.ranking()
        ranking.update(sweep=sweep,complete_scan=truncated is None,cut_reason=truncated,
                       cumulative_route_requests=search.counts['route_requests'])
        sweeps.append(ranking)
        if search.best is None:
            reason = truncated or "NO_ECONOMIC_IMPROVEMENT"
            break
        if now() >= deadline:
            reason = "TIME"
            break
        estimate, candidate, move, customers, source_pair, gain, distance_gain = search.best
        score = task.evaluate(candidate, audit=True)
        finished = now()
        actual = score["net_benefit_U"]
        if not score["independently_audited"] or not isclose(actual, estimate, abs_tol=EPS, rel_tol=0):
            raise ValueError("SWAP* independent audit differs from route economics")
        if finished > deadline:
            late, reason = True, "LATE_AUDIT"
            break
        if actual <= value + EPS:
            reason = "NO_ECONOMIC_IMPROVEMENT"
            break
        history.append(dict(routes=candidate, score=score, elapsed_s=finished - start,
                            gain_U=actual - value, ejected_chains=[], source_route=source_pair[0],
                            source_pair=source_pair, move=move, selected_customers=customers,
                            retained_after_cut=truncated is not None,sweep_ranking=ranking,
                            selected_distance_gain_km=distance_gain,priority=priority))
        routes, value = candidate, actual
        reason = "ACCEPTED"
    return dict(history=history, counts=dict(search.counts), cuts=cuts, exit=reason, late=late,
                priority=priority,sweeps=sweeps)
