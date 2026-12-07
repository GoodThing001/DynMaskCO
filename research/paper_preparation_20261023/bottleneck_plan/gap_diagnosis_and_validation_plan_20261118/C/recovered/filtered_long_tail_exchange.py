"""Bounded economic 2-opt* over route pairs excluded by the 13-customer group cap."""
from collections import Counter
from math import fsum, isclose
from time import perf_counter

from safe_long_filter import FeasibilityFilter

EPS = 1e-7
SOFT_REQUESTS = 180_000


class SearchCut(Exception):
    pass


def exchange(left, right, a, b):
    return left[:a]+right[b:], right[:b]+left[a:]


class Search:
    def __init__(self, task, deadline, now):
        self.task, self.deadline, self.now = task, deadline-0.1, now
        self.counts = Counter()
        self.best = None

    def check(self):
        if self.now() >= self.deadline:
            raise SearchCut('TIME')
        if self.counts['route_requests'] >= SOFT_REQUESTS:
            raise SearchCut('SOFT_REQUEST_LIMIT')

    def score(self, route):
        if not route:
            return 0.0
        self.check()
        self.counts['route_requests'] += 1
        result = self.task.route(route)
        return result.net_benefit if result.feasible else None

    def pairs(self, routes):
        distance = self.task.ins['distance']
        seen = set()
        for i, source in enumerate(routes):
            neighbors = []
            for j, receiver in enumerate(routes):
                if i == j:
                    continue
                self.check()
                neighbors.append((min(distance[a][b] for a in source for b in receiver),j))
            for _, j in sorted(neighbors)[:12]:
                pair = tuple(sorted((i,j)))
                if pair in seen:
                    continue
                seen.add(pair)
                if len(source)+len(routes[j]) <= 13:
                    self.counts['pairs_excluded_small'] += 1
                    continue
                yield pair

    def scan(self, routes, value):
        self.best = None
        old = tuple(self.score(route) for route in routes)
        if any(score is None for score in old):
            raise ValueError('Long-tail incumbent contains an infeasible route')
        feasibility = FeasibilityFilter(self.task)
        feasibility.prepare(routes)
        for i,j in self.pairs(routes):
            self.counts['long_pairs'] += 1
            left,right = routes[i],routes[j]
            for a in range(len(left)+1):
                for b in range(len(right)+1):
                    self.check()
                    new_left,new_right = exchange(left,right,a,b)
                    if (new_left,new_right) in ((left,right),(right,left)):
                        continue
                    self.counts['filter_checks'] += 1
                    rejection = feasibility.rejection(i,j,a,b)
                    if rejection is not None:
                        self.counts['filtered_'+rejection] += 1
                        continue
                    left_U = self.score(new_left)
                    if left_U is None:
                        continue
                    right_U = self.score(new_right)
                    if right_U is None:
                        continue
                    estimate = fsum((value,-old[i],-old[j],left_U,right_U))
                    self.counts['complete_candidates'] += 1
                    if estimate <= value+EPS or (self.best is not None and estimate <= self.best[0]+EPS):
                        continue
                    candidate = list(routes)
                    candidate[i],candidate[j] = new_left,new_right
                    candidate = tuple(route for route in candidate if route)
                    self.best = estimate,candidate,(left,right),(a,b)


def polish(task,routes,value,*,start,deadline,now=perf_counter):
    local_start = now()
    deadline = min(deadline,local_start+1.0)
    routes = tuple(tuple(route) for route in routes if route)
    search = Search(task,deadline,now)
    history,cuts = [],[]
    reason,late = 'NO_ECONOMIC_IMPROVEMENT',False
    for sweep in range(2):
        truncated = None
        try:
            search.scan(routes,value)
        except SearchCut as exc:
            truncated = str(exc)
            search.counts[truncated] += 1
            cuts.append(dict(sweep=sweep,reason=truncated,retained_candidates=int(search.best is not None)))
        if search.best is None:
            reason = truncated or 'NO_ECONOMIC_IMPROVEMENT'
            break
        if now() >= deadline:
            reason = 'TIME'
            break
        estimate,candidate,source_pair,positions = search.best
        score = task.evaluate(candidate,audit=True)
        finished = now()
        if not score['independently_audited'] or not isclose(score['net_benefit_U'],estimate,abs_tol=EPS,rel_tol=0):
            raise ValueError('Long-tail independent audit differs from strict economics')
        if finished > deadline:
            late,reason = True,'LATE_AUDIT'
            break
        actual = score['net_benefit_U']
        if actual <= value+EPS:
            reason = 'NO_ECONOMIC_IMPROVEMENT'
            break
        history.append(dict(routes=candidate,score=score,elapsed_s=finished-start,gain_U=actual-value,
            ejected_chains=[],source_route=source_pair[0],source_pair=source_pair,
            move='LONG_ROUTE_TWO_OPT_STAR',cut_positions=positions,
            retained_after_cut=truncated is not None))
        routes,value = candidate,actual
        reason = 'ACCEPTED'
        if truncated:
            reason = truncated
            break
    return dict(history=history,counts=dict(search.counts),cuts=cuts,exit=reason,late=late,
                local_start_s=local_start-start,local_deadline_s=deadline-start,
                acceptance_limit=2,soft_route_request_limit=SOFT_REQUESTS)
