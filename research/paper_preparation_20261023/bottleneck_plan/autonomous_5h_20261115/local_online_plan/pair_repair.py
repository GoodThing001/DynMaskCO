"""Jointly reinsert one selected customer from each of two routes."""
from itertools import permutations
from math import fsum, isclose
from time import perf_counter

from ejection import Search, SearchLimit, EPS, insert
from reinsertion import donor_order


def original_order_expressible(before, after, donor=None):
    donor = donor if donor is not None else min(before, key=lambda r:(len(r),r))
    customers = set(donor)
    residual = sorted(tuple(c for c in r if c not in customers) for r in after)
    return sorted(r for r in before if r != donor) == residual


def polish(task, routes, value, *, start, deadline):
    search = Search(task, deadline, perf_counter)
    search.donor_deadline = deadline
    search.donor_requests = 0
    history, best = [], None
    seen = set()
    counts = search.counts
    reason = "NO_ECONOMIC_IMPROVEMENT"
    try:
        for _, source, i in donor_order(routes, search.distance, True):
            neighbors = sorted((min(search.distance[a][b] for a in source for b in r), j)
                               for j, r in enumerate(routes) if j != i)[:12]
            for _, j in neighbors:
                search.check()
                key = tuple(sorted((i, j)))
                if key in seen:
                    continue
                seen.add(key)
                counts['pairs_started'] += 1
                search.donor_deadline = min(deadline, perf_counter()+1)
                search.donor_requests = counts['route_requests']
                originals = (routes[i], routes[j])
                old_scores = [search.route(r).net_benefit for r in originals]
                selected = []
                for r, old_score in zip(originals, old_scores):
                    ranked = []
                    for c in r:
                        residual = tuple(x for x in r if x != c)
                        result = search.route(residual) if residual else None
                        if result is None or result.feasible:
                            gain = ((result.net_benefit if result else 0)-old_score
                                    +task.model.price*search.nodes[c][3])
                            ranked.append((-gain, c))
                    selected.append([c for _, c in sorted(ranked)[:2]])
                for a in selected[0]:
                    for b in selected[1]:
                        residual = tuple(tuple(c for c in r if c not in (a,b)) for r in originals)
                        for order in permutations((a,b)):
                            residual_scores = tuple(search.route(r).net_benefit if r else 0 for r in residual)
                            states = [(residual, residual_scores)]
                            for level, customer in enumerate(order):
                                expanded = {}
                                for state, scores in states:
                                    for target, r in enumerate(state):
                                        for position in range(len(r)+1):
                                            new = insert(r, customer, position)
                                            score = search.route(new)
                                            if score.feasible:
                                                candidate = list(state)
                                                candidate[target] = new
                                                candidate = tuple(candidate)
                                                new_scores = list(scores)
                                                new_scores[target] = score.net_benefit
                                                expanded[candidate] = tuple(new_scores)
                                                if level == 1:
                                                    estimate = value-fsum(old_scores)+fsum(new_scores)
                                                    counts['closed_solutions'] += 1
                                                    if estimate > value+EPS and (best is None or estimate > best[0]+EPS):
                                                        complete = tuple(r for k,r in enumerate(routes) if k not in (i,j))+tuple(r for r in candidate if r)
                                                        best = estimate, complete, (a,b), originals
                                states = sorted(expanded.items())
                counts['pairs_finished'] += 1
    except SearchLimit as exc:
        reason = str(exc)
        counts[reason] += 1
    if best is not None and perf_counter() < deadline:
        estimate, candidate, customers, originals = best
        score = task.evaluate(candidate, audit=True)
        elapsed = perf_counter()-start
        if not score['independently_audited'] or not isclose(score['net_benefit_U'],estimate,abs_tol=EPS,rel_tol=0):
            raise ValueError('Joint repair independent audit mismatch')
        if start+elapsed <= deadline:
            history.append(dict(routes=candidate,score=score,elapsed_s=elapsed,
                gain_U=score['net_benefit_U']-value,ejected_chains=[],source_route=originals[0],
                selected_customers=customers,source_pair=originals,
                original_order_expressible=original_order_expressible(routes,candidate,min(originals,key=lambda r:(len(r),r))),
                retained_after_cut=reason!='NO_ECONOMIC_IMPROVEMENT'))
            reason='ACCEPTED'
        else:
            reason='LATE_AUDIT'
    return dict(history=history,counts=dict(counts),cuts=[],exit=reason,late=reason=='LATE_AUDIT')
