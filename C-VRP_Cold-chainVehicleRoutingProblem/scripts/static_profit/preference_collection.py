"""Bounded independent reconstructions and context-level preference admission."""
from collections import Counter
import itertools
import math
import time
import numpy as np
from profit_search import InsertionIndex
from profit_preference import canonical, partial, target, symmetric_signature, EPS
from experiment_scope import require_operation

CASES=('r101','r201','rc101','rc201')
ARMS=('trained_top8','gumbel1','gumbel2','gumbel3','gumbel4','gumbel5','gumbel6','distance_top8')
SCORE_EPS=1e-9


class CollectionLimit(RuntimeError):pass


class Meter:
    def __init__(self, *, now=time.perf_counter, seconds=3600, route_limit=1100000, candidate_limit=4096):
        self.now=now;self.start=now();self.end=self.start+seconds
        self.route_limit=route_limit;self.candidate_limit=candidate_limit
        self.requests=0;self.categories=Counter();self.repair_end=math.inf
        self.candidate_requests=0;self.total_candidate_requests=0
        self.cache_hits=0;self.cache_misses=0;self.completed_raw_routes=0
        self.last_results={}

    def time_check(self):
        if self.now()>=self.end:raise CollectionLimit('total_3600s')
        if self.now()>=self.repair_end:raise CollectionLimit('repair_10s')

    def check(self):
        self.time_check()
        if self.requests>=self.route_limit:raise CollectionLimit('global_route_requests')
        if self.candidate_requests>=self.candidate_limit:raise CollectionLimit('repair_candidate_requests')

    def request(self,kind,n=1):
        self.time_check()
        if self.requests+n>self.route_limit:raise CollectionLimit('global_route_requests')
        self.requests+=n;self.categories[kind]+=n

    def candidate(self):
        self.check();self.candidate_requests+=1;self.total_candidate_requests+=1

    def begin_repair(self):
        self.candidate_requests=0;self.repair_end=min(self.end,self.now()+10)
        self.last_results.clear();self.check()

    def snapshot(self):
        return dict(route_requests=self.requests,request_categories=dict(self.categories),
            total_exact_candidate_requests=self.total_candidate_requests,
            current_exact_candidate_requests=self.candidate_requests,cache_hits=self.cache_hits,
            cache_misses=self.cache_misses,completed_raw_routes=self.completed_raw_routes,elapsed_s=self.now()-self.start)


def metered_task(task,meter):
    cache=task.route;raw=task.model.route
    def cached(route):
        route=tuple(route);meter.request('cached_route_request')
        before=cache.cache_info();result=cache(route);after=cache.cache_info()
        meter.cache_hits+=after.hits-before.hits;meter.cache_misses+=after.misses-before.misses
        meter.last_results[route]=result;return result
    def uncached(route,*args,**kwargs):
        route=tuple(route);meter.request('independent_raw_route_request')
        result=raw(route,*args,**kwargs);meter.completed_raw_routes+=1
        meter.last_results[route]=result;return result
    task.route=cached;task.model.route=uncached
    return cache


def audited(task,routes,meter):
    """Count cached checks, raw reconstruction and both independent route passes."""
    from gvns_replay_engineering import independent_components
    score=task.evaluate(routes)
    n=len(routes)
    # Dispatch n backward/forward checks and n independent money rebuilds.
    # The remaining n raw model calls are counted individually by metered_task.
    if meter.requests+3*n>meter.route_limit:raise CollectionLimit('global_route_requests')
    meter.request('independent_backward_forward_request',n)
    meter.request('independent_money_rebuild_request',n)
    independent=independent_components(task,tuple(tuple(r) for r in routes))
    for k in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km',
              'refrigeration_cost_U','used_vehicles','minimum_quality'):
        if abs(score[k]-independent[k])>EPS:raise AssertionError('independent field mismatch: '+k)
    meter.check();score['independently_audited']=True
    return score,independent


def position_order(priority,rid,pos,*,context,arm,step,customer):
    """One independent PCG64 stream per actual position-query counter."""
    if 1<=arm<=6:
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([1000,context,arm,step,customer])))
        priority=priority.astype(np.float64)+rng.gumbel(0.,1.,len(priority))
    return np.lexsort((pos,rid,-priority))


class CollectionIndex(InsertionIndex):
    def __init__(self,*args,meter,context,arm,step,trace,**kwargs):
        super().__init__(*args,**kwargs)
        self.meter,self.context,self.arm,self.step,self.trace=meter,context,arm,step,trace

    def options(self,customer):
        task,routes=self.task,self.routes;meter=self.meter
        edges=self.edges[self.edges[:,4]+task.ins['nodes'][customer][3]<=20000]
        if len(edges):
            rid,pos,a,b,_=edges.T
            priority=self.heatmap[a,customer]+self.heatmap[customer,b]-self.heatmap[a,b]
            order=position_order(priority,rid,pos,context=self.context,arm=self.arm,step=self.step,customer=customer)
            edges=edges[order]
        selected=edges[:8];choices=[]
        self.stats['ranked_positions']=self.stats.get('ranked_positions',0)+len(edges)
        self.trace.append(dict(insert_step=self.step,customer=customer,
            counter=[1000,self.context,self.arm,self.step,customer] if 1<=self.arm<=6 else None,
            top8=[[int(r),int(p)] for r,p,*_ in selected]))
        for rid,pos,*_ in selected:
            meter.candidate();rid,pos=int(rid),int(pos)
            old=routes[rid];new=old[:pos]+(customer,)+old[pos:]
            self.stats['exact_positions']=self.stats.get('exact_positions',0)+1
            result=task.route(new);meter.check()
            if result.feasible:
                old_score=task.route(old);meter.check()
                choices.append((result.net_benefit-old_score.net_benefit,rid,pos,new))
        meter.candidate();self.stats['singleton_requests']=self.stats.get('singleton_requests',0)+1
        single=task.route((customer,));meter.check()
        if single.feasible and len(routes)<100:choices.append((single.net_benefit,len(routes),0,(customer,)))
        choices.sort(key=lambda v:(-v[0],v[1],v[2]))
        return choices


def reconstruct(task,partial_routes,removed,heatmap,*,meter,context,arm,stats,shortlists,steps):
    """The fixed vectorized regret2 kernel, changing position ranking only."""
    require_operation('search')
    routes=list(partial_routes);pending=sorted(removed)
    while pending:
        meter.check();step=len(removed)-len(pending)
        index=CollectionIndex(task,routes,heatmap,8,meter.repair_end,stats,False,
            meter=meter,context=context,arm=arm,step=step,trace=shortlists)
        decisions=[]
        for customer in pending:
            meter.check();choices=index.options(customer)
            if not choices:raise ValueError('no feasible singleton completion')
            regret=choices[0][0]-choices[1][0] if len(choices)>1 else choices[0][0]
            decisions.append((regret,-customer,customer,choices[0]))
        _,_,customer,(gain,rid,pos,new)=max(decisions)
        if rid==len(routes):routes.append(new)
        else:routes[rid]=new
        pending.remove(customer);steps.append(dict(customer=customer,rid=rid,pos=pos,gain_U=gain))
    meter.check();return tuple(routes)


def logprob64(logits):
    z=np.asarray(logits,dtype=np.float64);z=z-z.max(axis=-1,keepdims=True)
    return z-np.log(np.exp(z).sum(axis=-1,keepdims=True))


def describe(values):
    if not values:return None
    a=np.asarray(values,dtype=float)
    return dict(n=len(a),min=float(a.min()),q25=float(np.quantile(a,.25)),median=float(np.median(a)),
                q75=float(np.quantile(a,.75)),max=float(a.max()),mean=float(a.mean()))


def context_analysis(rows,logits,*,n=101):
    """All admission and ranking counts share this final learnable-pair filter."""
    pool={};valid=[r for r in rows if r['valid']]
    for row in valid:
        key=canonical(row['routes'])
        if key not in pool:pool[key]=dict(candidate=row,arms=[])
        elif abs(pool[key]['candidate']['score']['net_benefit_U']-row['score']['net_benefit_U'])>EPS:
            raise AssertionError('duplicate complete routes have different audited amounts')
        pool[key]['arms'].append(row['arm'])
    pool=list(pool.values());pairs=[];excluded=Counter()
    logp=logprob64(logits);targets=[target(r['candidate']['routes'],n) for r in pool]
    signatures=[symmetric_signature(r['candidate']['routes'],n) for r in pool]
    energies=[float(np.sum(t*logp)/(n-1)) for t in targets]
    best=max((r['candidate']['score']['net_benefit_U'] for r in pool),default=None)
    for a,b in itertools.combinations(range(len(pool)),2):
        x,y=pool[a]['candidate'],pool[b]['candidate']
        if len(x['routes'])!=len(y['routes']):excluded['unequal_K']+=1;continue
        delta=x['score']['net_benefit_U']-y['score']['net_benefit_U']
        if abs(delta)<=EPS:excluded['amount_tie']+=1;continue
        if signatures[a]==signatures[b]:excluded['symmetric_energy_collision']+=1;continue
        gap=float(np.sum((targets[a]-targets[b])*logp)/(n-1))
        oriented=gap if delta>0 else -gap
        outcome='tie' if abs(gap)<=SCORE_EPS else ('correct' if oriented>0 else 'wrong')
        near=best-x['score']['net_benefit_U']<=10 and best-y['score']['net_benefit_U']<=10
        pairs.append(dict(a=a,b=b,delta_U=delta,abs_delta_U=abs(delta),score_a=energies[a],score_b=energies[b],
                          score_difference=gap,preferred_score_margin=oriented,outcome=outcome,near10=near))
    outcomes=Counter(p['outcome'] for p in pairs);N=len(pairs)
    return dict(valid_candidates=len(valid),unique_candidates=len(pool),duplicate_candidates=len(valid)-len(pool),
        duplicate_rate=(len(valid)-len(pool))/len(valid) if valid else None,
        pool=[dict(arms=r['arms'],candidate_index=r['candidate']['candidate_index'],score=energies[i]) for i,r in enumerate(pool)],
        excluded=dict(excluded),pairs=pairs,learnable_pairs=N,admitted_context=N>0,
        near10_context=any(p['near10'] for p in pairs),pool_best_U=best,
        strict_accuracy=outcomes['correct']/N if N else None,
        tie_half_accuracy=(outcomes['correct']+.5*outcomes['tie'])/N if N else None,
        tie_rate=outcomes['tie']/N if N else None,outcomes=dict(outcomes),
        score_margin=describe([p['preferred_score_margin'] for p in pairs]),delta_U=describe([p['abs_delta_U'] for p in pairs]))


def admission(contexts,*,complete):
    per_case={}
    for case in CASES:
        rows=[r['analysis'] for r in contexts if r['spec']['case']==case]
        eligible=[r for r in rows if r['admitted_context']]
        per_case[case]=dict(contexts=len(rows),effective_contexts=len(eligible),
            near10_contexts=sum(r['near10_context'] for r in rows),
            strict_accuracy_macro=float(np.mean([r['strict_accuracy'] for r in eligible])) if eligible else None,
            tie_half_accuracy_macro=float(np.mean([r['tie_half_accuracy'] for r in eligible])) if eligible else None,
            tie_rate_macro=float(np.mean([r['tie_rate'] for r in eligible])) if eligible else None,
            duplicate_rate_context_mean=float(np.mean([r['duplicate_rate'] for r in rows if r['duplicate_rate'] is not None])) if any(r['duplicate_rate'] is not None for r in rows) else None,
            collision_excluded_pairs=sum(r['excluded'].get('symmetric_energy_collision',0) for r in rows))
    near=sum(r['near10_contexts'] for r in per_case.values())
    passed=complete and all(r['effective_contexts']>=6 for r in per_case.values()) and near>=8
    return dict(passed=passed,complete=complete,per_case=per_case,near10_contexts=near,
        each_case_requires=6,near10_requires=8,aggregation_unit='context then original instance; pairs are dependent',
        strict_accuracy_instance_macro=float(np.mean([r['strict_accuracy_macro'] for r in per_case.values()])) if all(r['strict_accuracy_macro'] is not None for r in per_case.values()) else None,
        tie_rate_instance_macro=float(np.mean([r['tie_rate_macro'] for r in per_case.values()])) if all(r['tie_rate_macro'] is not None for r in per_case.values()) else None,
        decision='DATA_ADMITTED_TRAINING_NOT_AUTHORIZED' if passed else 'STOP_COLLECTION_V1_NO_ADDITIONAL_COLLECTION_OR_TRAINING')
