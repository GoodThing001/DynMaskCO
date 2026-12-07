"""Capacity-supported cross-route exchanges with exhaustive economic reinsertion."""
from contextlib import nullcontext
import math
import time

from profit_search import BudgetExpired, check_time, repair

EPS=1e-7


def base_rebuild(task, partial, removed, heatmap, deadline, *, stats=None, removed_rng=None):
    return repair(task,partial,removed,heatmap=heatmap,topk=8,regret=True,
                  deadline=deadline,implementation='vectorized',stats=stats,fallback=False)


def route_sum(route, matrix):
    if not route:return 0.
    return math.fsum(float(matrix[a][b]) for a,b in zip((0,)+route,route+(0,)))


def inserted(route, customer, position):
    return route[:position]+(customer,)+route[position:]


def pair_support(source, demands, check=lambda:None):
    owner={u:rid for rid,r in enumerate(source) for u in r}
    loads=[sum(demands[u] for u in r) for r in source]
    customers=sorted(owner);support=[];intra=excluded=0
    for index,u in enumerate(customers):
        check();a=owner[u]
        for v in customers[index+1:]:
            b=owner[v]
            if a==b:intra+=1;continue
            if loads[a]-demands[u]+demands[v]>20000 or loads[b]-demands[v]+demands[u]>20000:
                excluded+=1;continue
            support.append((u,v,a,b))
    return support,dict(support_pairs=len(support),capacity_excluded_pairs=excluded,intra_route_pairs=intra)


def priority(source, descriptor, matrix, maximize, check=lambda:None):
    u,v,a,b=descriptor;A,B=source[a],source[b]
    A0=tuple(x for x in A if x!=u);B0=tuple(x for x in B if x!=v)
    values=[]
    for route,customer in ((A0,v),(B0,u)):
        positions=[]
        for position in range(len(route)+1):
            check();positions.append(route_sum(inserted(route,customer,position),matrix))
        values.append(max(positions) if maximize else min(positions))
    before=route_sum(A,matrix)+route_sum(B,matrix)
    return math.fsum(values)-before if maximize else before-math.fsum(values)


def best_reinsertion(task, route, customer, check, counts):
    best=None
    for position in range(len(route)+1):
        check();candidate=inserted(route,customer,position)
        counts['swap_position_requests']+=1;score=task.route(candidate);check()
        if score.feasible and (best is None or score.net_benefit>best[0]):
            best=(float(score.net_benefit),position,candidate)
    return best


def evaluate_pair(task, source, descriptor, check, counts):
    u,v,a,b=descriptor;A,B=source[a],source[b]
    original_positions=(A.index(u),B.index(v))
    A0=tuple(x for x in A if x!=u);B0=tuple(x for x in B if x!=v)
    first=best_reinsertion(task,A0,v,check,counts)
    second=best_reinsertion(task,B0,u,check,counts)
    if first is None or second is None:
        counts['swap_infeasible_pairs']+=1
        return dict(status='INFEASIBLE',pair=(u,v),routes=None,score=None,positions=None)
    positions=(first[1],second[1]);candidate=list(source);candidate[a]=first[2];candidate[b]=second[2]
    candidate=tuple(candidate)
    if candidate[a]==B and candidate[b]==A:
        counts['swap_equivalent_labels']+=1
        return dict(status='VEHICLE_LABEL_EQUIVALENT',pair=(u,v),routes=candidate,score=None,positions=positions)
    check();counts['swap_full_solution_evaluations']+=1
    score=task.evaluate(candidate);counts['swap_complete_pairs']+=1
    free=positions!=original_positions
    counts['swap_free_reinsertion_pairs']+=int(free)
    return dict(status='COMPLETE',pair=(u,v),routes=candidate,score=score,positions=positions,
                in_place_positions=original_positions,free_reinsertion=free)


class SwapController:
    def __init__(self,arm,limit,rng,meter,emit=lambda row:None):
        self.arm,self.limit,self.rng,self.meter,self.emit=arm,limit,rng,meter,emit
        self.source=None;self.queue=None;self.cursor=0;self.unaccepted=0

    def invalidate(self,source):
        source=tuple(tuple(r) for r in source)
        if source!=self.source:
            if self.queue is not None:self.meter.count['swap_queue_invalidations']+=1
            self.source=source;self.queue=None;self.cursor=0

    def after_base(self,source,accepted,in_budget):
        self.invalidate(source)
        if accepted:self.unaccepted=0;return False
        if not in_budget:return False
        self.unaccepted+=1;self.meter.count['B_unaccepted_in_budget']+=1
        if self.queue is not None and self.cursor==len(self.queue):return False
        return self.limit>0 and self.unaccepted>=32

    def build(self,task,heatmap,check):
        with self.meter.timing('swap_queue_support_s'):
            support,counts=pair_support(self.source,[r[3] for r in task.ins['nodes']],check)
        self.meter.count.update(counts);check()
        with self.meter.timing('swap_queue_sort_s'):
            if self.arm=='Q':queue=[support[int(i)] for i in self.rng.permutation(len(support))]
            else:
                matrix=heatmap if self.arm=='G' else task.ins['distance']
                scored=[(priority(self.source,p,matrix,self.arm=='G',check),p) for p in support]
                scored.sort(key=lambda x:(-x[0],x[1][0],x[1][1]));queue=[p for _,p in scored]
        self.queue=queue;self.cursor=0;self.meter.count['swap_queue_builds']+=1
        self.emit(dict(kind='swap_queue',source_routes=self.source,pairs=queue,cursor=0,**counts))
        check()

    def block(self,task,source,source_value,heatmap,deadline,offer,*,check=None):
        check=check or (lambda:check_time(deadline));self.invalidate(source)
        self.meter.count['swap_triggers']+=1;accepted=False;visited=0
        try:
            with self.meter.timing('swap_all_inclusive_s'):
                check()
                if self.queue is None:self.build(task,heatmap,check)
                while visited<self.limit and self.cursor<len(self.queue):
                    check();descriptor=self.queue[self.cursor];self.cursor+=1;visited+=1
                    self.meter.count['swap_visited_pairs']+=1
                    with self.meter.timing('swap_exact_pair_s'):
                        row=evaluate_pair(task,self.source,descriptor,check,self.meter.count)
                    row.update(kind='swap_pair',cursor=self.cursor,queue_size=len(self.queue),accepted=False)
                    self.emit(row.copy());check()
                    if row['score'] is not None and row['score']['net_benefit_U']>source_value+EPS:
                        self.meter.count['swap_pair_improves_source']+=1
                        check();accepted=offer(row['routes'])
                        row['accepted']=accepted
                        if accepted:
                            self.meter.count['swap_accepted']+=1
                            self.meter.count['swap_free_reinsertion_accepted']+=int(row['free_reinsertion'])
                        self.emit(dict(row,kind='swap_audit_decision'))
                    if accepted:
                        self.invalidate(row['routes']);return row['routes'],row['score'],True
                    check()
                self.meter.count['swap_queue_remaining_at_last_block']=len(self.queue)-self.cursor
                return source,None,False
        except BudgetExpired:
            self.meter.count['swap_unfinished_blocks']+=1
            self.emit(dict(kind='swap_unfinished',cursor=self.cursor,visited_this_block=visited,score=None))
            raise
        finally:
            self.unaccepted=0
