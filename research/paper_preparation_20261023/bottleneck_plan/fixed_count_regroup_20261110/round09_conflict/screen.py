"""Directed route generation inside the disagreement components of two parents."""
from collections import deque
import math
from pathlib import Path
import sys
import time

import base_worker
from kernel import EPS, prefix_guard
from pool_cover import ComponentDeadline, cover
from tail_kernel import polish
from two_parent_overlap import best_route_mix

MIX = base_worker.arm_run


def columns(group, task, guard, *, deadline):
    raw = set(group['first_routes']+group['second_routes'])
    customers = sorted(c for r in group['first_routes'] for c in r)
    distance = task.ins['distance']
    edges = {c:set() for c in customers}
    for route in raw:
        for a,b in zip(route,route[1:]):
            edges[a].add(b)
    bridges = {c:tuple(x for x in sorted((x for x in customers if x!=c),key=lambda x:(distance[c][x],x))[:2]
                       if x not in edges[c]) for c in customers}
    native = {c:tuple(sorted(e)) for c,e in edges.items()}
    queue = deque(((c,),False,guard[0]) for c in customers)
    scored, attempts = {}, 0
    while queue and attempts < 6000 and time.perf_counter() < deadline:
        route, bridged, prefix = queue.popleft()
        last = route[-1]
        attempts += 1
        step = guard[1](prefix,last)
        if step is None:
            continue
        if route not in raw:
            score = task.route(route)
            if time.perf_counter() >= deadline:
                return scored, attempts, True
            if score.feasible:
                scored[route] = score.net_benefit
        if len(route)<8:
            queue.extend(((*route,x),bridged,step) for x in native[last] if x not in route)
            if not bridged:
                queue.extend(((*route,x),True,step) for x in bridges[last] if x not in route)
    return scored, attempts, bool(queue)


def optimize(task, parents, *, deadline):
    base, base_U, groups = best_route_mix(*parents,lambda r:task.route(r).net_benefit)
    guard = prefix_guard(task.model)
    out = []
    attempts = feasible = selected = opened = truncated = 0
    for group in groups:
        a,b = group['first_routes'],group['second_routes']
        old = a if group['source']==0 else b
        updated = old
        if set(a)!=set(b) and group['customers']<=18 and time.perf_counter() < deadline-0.008:
            opened += 1
            generated, n, limited = columns(group,task,guard,deadline=min(deadline-0.006,time.perf_counter()+0.037))
            attempts += n
            feasible += len(generated)
            truncated += int(limited)
            if generated and time.perf_counter() < deadline-0.003:
                pool = {**generated,**{r:task.route(r).net_benefit for r in sorted(set(a+b))}}
                try:
                    score, replacement = cover(pool,[c for r in old for c in r],
                                               deadline=min(deadline,time.perf_counter()+0.02))
                    if score > max(group['first_U'],group['second_U'])+EPS and time.perf_counter() < deadline:
                        updated = replacement
                        selected += sum(r in generated for r in updated)
                except ComponentDeadline:
                    truncated += 1
        out.extend(updated)
    return base,base_U,tuple(sorted(out)),dict(attempts=attempts,feasible=feasible,selected=selected,
                                               groups=opened,truncated=truncated)


def arm_run(task,cached,parents,scores,arm,quota):
    if arm=='MIX_REPAIR':
        return MIX(task,cached,parents,scores,arm,quota)
    begin=time.perf_counter()
    before=quota.operations.copy()
    cached.cache_clear()
    base,base_U,candidate,mechanism=optimize(task,parents,deadline=begin+0.8)
    base_score=task.evaluate(base,audit=True)
    if abs(base_score['net_benefit_U']-base_U)>EPS:
        raise ValueError('two-parent mix score mismatch')
    value=base_U
    if time.perf_counter() > begin+5:
        i=int(scores[1]>scores[0])
        base,value=parents[i],scores[i]
    mechanism['accepted']=False
    if candidate!=base and time.perf_counter() < begin+4.97:
        audited=task.evaluate(candidate,audit=True)
        if time.perf_counter() <= begin+5 and audited['net_benefit_U']>value+EPS:
            base,value=candidate,audited['net_benefit_U']
            mechanism['accepted']=True
    repaired=polish(task,base,value,'ORDERED',quota,cached,start=begin,deadline=begin+5)
    return dict(arm=arm,initial_U=value,terminal_U=value+repaired['gain_U'],pair_U=base_U,
                mechanism=mechanism,tail=repaired,counts=dict(quota.operations-before))


if __name__=='__main__':
    base_worker.ARMS=('MIX_REPAIR','OVERLAP_REPAIR')
    base_worker.arm_run=arm_run
    base_worker.main(Path(sys.argv[1]),Path(sys.argv[2]))
