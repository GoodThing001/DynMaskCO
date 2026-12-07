"""MASKCO reconstruction operators for static cold-chain profit."""
from collections import defaultdict
from math import fsum
from time import perf_counter

import numpy as np


def slot_order(neural, mileage, topk, feasible):
    """Keep the neural shortlist unless it misses every least-detour feasible slot."""
    order=np.argsort(-neural,kind="stable")[:topk]
    if len(neural)<=topk:
        return order,False
    selected=set(map(int,order))
    distance_order=np.argsort(mileage,kind="stable")
    best=None
    for raw in distance_order:
        j=int(raw)
        if best is not None and mileage[j]>mileage[best]:
            break
        if feasible(j):
            if j in selected:
                return order,False
            if best is None:
                best=j
    if best is None:
        return order,False
    order[-1]=best
    return order,True


def make_slot_index(original,distance):
    from profit_search import check_time

    class SlotIndex(original):
        def options(self,customer):
            task,routes=self.task,self.routes
            eligible=self.edges[self.edges[:,4]+task.ins["nodes"][customer][3]<=20000]
            choices=[]
            stats=self.stats
            if stats is not None:
                stats["slot_decisions"]=stats.get("slot_decisions",0)+1
                stats["ranked_positions"]=stats.get("ranked_positions",0)+len(eligible)
            inspected={}
            def score(j):
                if j not in inspected:
                    check_time(self.deadline)
                    rid,pos=map(int,eligible[j,:2]);old=routes[rid]
                    new=old[:pos]+(customer,)+old[pos:]
                    result=task.route(new)
                    inspected[j]=(result,rid,pos,old,new)
                    if stats is not None:stats["exact_positions"]=stats.get("exact_positions",0)+1
                return inspected[j]
            if len(eligible):
                _,_,a,b,_=eligible.T
                neural=self.heatmap[a,customer]+self.heatmap[customer,b]-self.heatmap[a,b]
                mileage=distance[a,customer]+distance[customer,b]-distance[a,b]
                order,changed=slot_order(neural,mileage,self.topk,lambda j:score(j)[0].feasible)
                if stats is not None:
                    stats["slot_changed"]=stats.get("slot_changed",0)+int(changed)
                for j in order:
                    result,rid,pos,old,new=score(int(j))
                    if result.feasible:
                        choices.append((result.net_benefit-task.route(old).net_benefit,rid,pos,new))
            single=task.route((customer,))
            if single.feasible and len(routes)<100:
                choices.append((single.net_benefit,len(routes),0,(customer,)))
            choices.sort(key=lambda v:(-v[0],v[1],v[2]))
            return choices

    return SlotIndex


def best_components(old,new,route_value):
    """Recombine whole feasible routes only across customer-disjoint components."""
    old=tuple(old);new=tuple(new)
    common=set(old).intersection(new)
    left=[r for r in old if r not in common]
    right=[r for r in new if r not in common]
    if not left:
        return old,0.,0
    owner={customer:i for i,r in enumerate(left) for customer in r}
    parent=list(range(len(left)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for route in right:
        leader=find(owner[route[0]])
        for customer in route[1:]:
            parent[find(owner[customer])]=leader
    lhs=defaultdict(list);rhs=defaultdict(list)
    for route in left:lhs[find(owner[route[0]])].append(route)
    for route in right:rhs[find(owner[route[0]])].append(route)
    gains={g:fsum(map(route_value,rhs[g]))-fsum(map(route_value,routes)) for g,routes in lhs.items()}
    winning={g for g,x in gains.items() if x>1e-7}
    saved=fsum(gains[g] for g in winning)-max(0.,fsum(gains.values()))
    if not winning:return old,0.,len(lhs)
    if len(winning)==len(lhs):return new,0.,len(lhs)
    solution=[];emitted=set()
    for route in old:
        if route in common:
            solution.append(route)
            continue
        g=find(owner[route[0]])
        if g not in winning:
            solution.append(route)
        elif g not in emitted:
            solution.extend(rhs[g]);emitted.add(g)
    return tuple(solution),saved,len(lhs)


def masked_relocation(task,routes,mask,deadline):
    """Take the best strictly profitable move found for this reconstruction mask."""
    routes=tuple(routes)
    owner={i:j for j,r in enumerate(routes) for i in r}
    old_scores=[task.route(r).net_benefit for r in routes]
    best=None;best_gain=1e-7;attempts=0
    def finish():
        if best is None:return routes,0.,attempts
        si,di,rem,inserted=best
        result=list(routes)
        if si==di:result[si]=inserted
        else:
            result[si]=rem
            if di==len(routes):result.append(inserted)
            else:result[di]=inserted
        return tuple(r for r in result if r),best_gain,attempts
    for customer in mask:
        if perf_counter()>=deadline:break
        si=owner[customer];src=routes[si];rem=tuple(i for i in src if i!=customer)
        rem_score=task.route(rem) if rem else None
        if rem and not rem_score.feasible:continue
        reduction=(rem_score.net_benefit if rem else 0.)-old_scores[si]
        for di in range(len(routes)+1):
            dest=rem if si==di else (routes[di] if di<len(routes) else ())
            if not dest and di==len(routes) and not rem:continue
            for pos in range(len(dest)+1):
                if perf_counter()>=deadline:return finish()
                inserted=dest[:pos]+(customer,)+dest[pos:]
                if di==si and inserted==src:continue
                scored=task.route(inserted);attempts+=1
                if not scored.feasible:continue
                gain=scored.net_benefit-old_scores[si] if si==di else reduction+scored.net_benefit-(old_scores[di] if di<len(routes) else 0.)
                if gain>best_gain:
                    best_gain=gain;best=(si,di,rem,inserted)
    return finish()

