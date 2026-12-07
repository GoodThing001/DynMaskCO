"""Fixed-list comparisons of strict long-route search with safe pruning."""
from collections import Counter
from math import fsum, isclose
from time import perf_counter, process_time

from long_tail_exchange import EPS, Search, exchange


def check_deadline(deadline, now):
    if now() >= deadline:
        raise TimeoutError('Fixed-list diagnostic deadline reached')


def enumerate_moves(task, routes, *, limit, deadline, now=perf_counter):
    """Freeze the original pair/cut order before comparing implementations."""
    if type(limit) is not int or limit < 1:
        raise ValueError('Positive move-list limit required')
    began, cpu = now(), process_time()
    check_deadline(deadline,now)
    search = Search(task, deadline + .1, now)
    moves = []
    complete = True
    for i, j in search.pairs(routes):
        for a in range(len(routes[i]) + 1):
            for b in range(len(routes[j]) + 1):
                check_deadline(deadline, now)
                left, right = exchange(routes[i], routes[j], a, b)
                if (left, right) in ((routes[i], routes[j]), (routes[j], routes[i])):
                    continue
                if len(moves) == limit:
                    complete = False
                    break
                moves.append((i, j, a, b))
            if not complete:
                break
        if not complete:
            break
    return moves, dict(full_domain_enumerated=complete, attempted_cuts=len(moves),
                       wall_s=now()-began, cpu_s=process_time()-cpu,
                       pair_counts=dict(search.counts))


def run_pass(task, routes, value, moves, arm, *, cached, deadline,
             filter_type, now=perf_counter, cpu=process_time, progress=None):
    if arm not in ('REFERENCE', 'FILTER'):
        raise ValueError('Unregistered diagnostic arm')
    cached.cache_clear()
    started, cpu_started = now(), cpu()
    check_deadline(deadline, now)
    bound = None
    if arm == 'FILTER':
        bound = filter_type(task)
        bound.prepare(routes)
    requests = 0

    def score(route):
        nonlocal requests
        if not route:
            return 0.
        check_deadline(deadline, now)
        requests += 1
        result = task.route(route)
        check_deadline(deadline, now)
        return result.net_benefit if result.feasible else None

    old = tuple(score(route) for route in routes)
    if any(item is None for item in old):
        raise ValueError('Source contains an infeasible route')
    if not isclose(fsum(old), value, abs_tol=EPS, rel_tol=0):
        raise ValueError('Source value does not match strict route scores')
    best = None
    verdicts = []
    reasons = Counter()
    for index, (i, j, a, b) in enumerate(moves):
        check_deadline(deadline, now)
        if progress is not None:
            progress(index)
        left, right = exchange(routes[i], routes[j], a, b)
        reason = bound.rejection(i, j, a, b) if bound is not None else None
        estimate = None
        if reason is None:
            left_u = score(left)
            if left_u is not None:
                right_u = score(right)
                if right_u is not None:
                    estimate = fsum((value, -old[i], -old[j], left_u, right_u))
        else:
            reasons[reason] += 1
        verdicts.append(dict(feasible=estimate is not None, U=estimate, rejection=reason))
        if estimate is not None and estimate > value+EPS and (best is None or estimate > best['U']+EPS):
            best = dict(index=index, U=estimate)
    check_deadline(deadline, now)
    return dict(arm=arm, cpu_s=cpu()-cpu_started, wall_s=now()-started,
                oracle_requests=requests, skipped=sum(reasons.values()), rejections=dict(reasons),
                best=best, verdicts=verdicts)


def verify_passes(moves, passes, *, deadline, now=perf_counter):
    if Counter(p['arm'] for p in passes) != Counter(REFERENCE=3, FILTER=3):
        raise ValueError('Exactly three passes per arm required')
    reference = next(p for p in passes if p['arm']=='REFERENCE')
    checked = 0
    for result in passes:
        if len(result['verdicts']) != len(moves):
            raise ValueError('Partial fixed-list result')
        for actual, expected in zip(result['verdicts'], reference['verdicts']):
            check_deadline(deadline, now)
            if actual['rejection'] is not None and expected['feasible']:
                raise ValueError('Safe filter rejected a strictly feasible candidate')
            if actual['feasible'] != expected['feasible']:
                raise ValueError('Candidate feasibility differs')
            if actual['feasible'] and not isclose(actual['U'], expected['U'], abs_tol=EPS, rel_tol=0):
                raise ValueError('Strict candidate score differs')
            checked += 1
        if result['best'] != reference['best']:
            raise ValueError('Fixed-list selected candidate differs')
    return dict(status='PASS', false_prunes=0, compared_verdicts=checked,
                complete_passes=len(passes), selected_candidate_equal=True,
                feasible_candidate_set_equal=True)


def benchmark(task, routes, value, *, cached, orders, deadline, limit=2000,
              filter_type=None, now=perf_counter, cpu=process_time, runtime=None):
    from safe_long_filter import FeasibilityFilter
    filter_type = FeasibilityFilter if filter_type is None else filter_type
    routes = tuple(map(tuple, routes))
    if len(orders) != 6 or Counter(orders) != Counter(REFERENCE=3, FILTER=3):
        raise ValueError('Six preregistered paired passes required')
    if any(set(orders[i:i+2]) != {'REFERENCE','FILTER'} for i in (0,2,4)):
        raise ValueError('Each consecutive pair must contain both arms')
    moves, enumeration = enumerate_moves(task, routes, limit=limit, deadline=deadline, now=now)
    passes = []
    for pi, arm in enumerate(orders):
        if runtime is not None:
            runtime.mark('fixed_list_'+arm.lower()+'_pass_'+str(pi+1))
        def progress(index):
            if runtime is not None:
                runtime.active['attempted_iteration'] = pi*len(moves)+index+1
                runtime.active['completed_iterations'] = pi*len(moves)+index
                runtime.heartbeat()
        result=run_pass(task,routes,value,moves,arm,cached=cached,deadline=deadline,
                        filter_type=filter_type,now=now,cpu=cpu,progress=progress)
        result['pass_number']=pi+1
        passes.append(result)
    verification=verify_passes(moves,passes,deadline=deadline,now=now)
    if runtime is not None:
        runtime.active['completed_iterations']=len(moves)*6
        runtime.active['last_completed_iteration']=len(moves)*6
    pair_metrics=[]
    for index in range(0,6,2):
        pair={p['arm']:p for p in passes[index:index+2]}
        ref,filtered=pair['REFERENCE'],pair['FILTER']
        empty=not moves
        if not empty and ref['cpu_s']<=0:
            raise ValueError('CPU duration below clock resolution')
        pair_metrics.append(dict(pair=index//2+1,
            cpu_ratio=1. if empty else filtered['cpu_s']/ref['cpu_s'],
            oracle_saving=0. if empty else 1-filtered['oracle_requests']/ref['oracle_requests'],
            faster=False if empty else filtered['cpu_s']<ref['cpu_s']))
    reference=next(p for p in passes if p['arm']=='REFERENCE')
    best_routes=None
    if reference['best'] is not None:
        i,j,a,b=moves[reference['best']['index']]
        left,right=exchange(routes[i],routes[j],a,b)
        changed=list(routes);changed[i],changed[j]=left,right
        best_routes=tuple(route for route in changed if route)
    return dict(moves=moves,enumeration=enumeration,passes=passes,verification=verification,
                pair_metrics=pair_metrics,empty_domain=not moves,best_routes=best_routes,
                best_U=value if reference['best'] is None else reference['best']['U'])
