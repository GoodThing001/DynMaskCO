"""Strict-economic, order-preserving single-route split."""
from math import fsum, isclose
from time import perf_counter

EPS = 1e-7


def scan(task, routes, value, *, start, deadline, bounded=True, now=perf_counter):
    entered = now()
    end = min(deadline, entered + .10) if bounded else deadline
    search_end = min(end, entered + .08) if bounded else end - .02
    routes = tuple(map(tuple, routes))
    best = None
    evaluated = 0
    complete = True
    first_positive = None
    if len(routes) < 100:
        for i in sorted(range(len(routes)), key=lambda j: routes[j]):
            route = routes[i]
            if len(route) < 2:
                continue
            if now() >= search_end:
                complete = False
                break
            old = task.route(route)
            if not old.feasible:
                raise ValueError('Infeasible split source')
            for cut in range(1, len(route)):
                if now() >= search_end:
                    complete = False
                    break
                left, right = task.route(route[:cut]), task.route(route[cut:])
                evaluated += 1
                if not left.feasible or not right.feasible:
                    continue
                gain = fsum((left.net_benefit, right.net_benefit, -old.net_benefit))
                if gain > EPS and (best is None or gain > best[0] + EPS):
                    candidate = routes[:i] + (route[:cut], route[cut:]) + routes[i+1:]
                    best = (gain, candidate, i, cut, now()-entered)
                    if first_positive is None:
                        first_positive = now()-entered
            if not complete:
                break
    history = []
    late = False
    if best is not None and now() < end:
        score = task.evaluate(best[1], audit=True)
        at = now()
        if not score['independently_audited'] or not isclose(score['net_benefit_U'], value+best[0], rel_tol=0, abs_tol=EPS):
            raise ValueError('Split economic decomposition differs from strict audit')
        late = at > end
        if not late:
            history.append(dict(routes=best[1], score=score, elapsed_s=at-start,
                component='single_route_split', gain_U=score['net_benefit_U']-value,
                source_route=routes[best[2]], cut=best[3]))
    return dict(history=history, complete_scan=complete, cuts=evaluated,
                first_positive_s=first_positive, best_cut_completed_s=None if best is None else best[4],
                elapsed_s=now()-entered, late=late, bounded=bounded)


def run(task, routes, value, recipe, quota, cached, *, start, window_start, deadline, state=None, meter):
    import timing_pipeline
    from cache_isolation import economic_cache
    with economic_cache(task,cached,quota,meter):
        split = scan(task, routes, value, start=start, deadline=deadline)
    if split['history']:
        entry = split['history'][-1]
        routes, value = entry['routes'], entry['score']['net_benefit_U']
    result = timing_pipeline.run(task, routes, value, recipe, quota, cached,
        start=start, window_start=window_start, deadline=deadline, state=state)
    result['history'] = split['history'] + result['history']
    result['single_route_split'] = split
    result['late'] = result['late'] or split['late']
    return result
