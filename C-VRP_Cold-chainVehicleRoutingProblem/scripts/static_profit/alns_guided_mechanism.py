"""Isolated train-only ALNS-repair candidate; pinned framework/acceptance unchanged."""
import contextlib
import math
import sys
import time
import numpy as np
from profit_core import EXTENSION_ROOT,ProfitTask,partial_batch
import profit_search as search
from timed_search import SearchClock,single_cpu_guard

ARMS=('original_alns','trained_alns','shuffled_alns','base_maskco')


def train_task(case):
    # No role/fold override exists in this experiment.
    return ProfitTask(case,fold=0,role='train')


def stream(seed,tag,iteration):
    return np.random.default_rng(np.random.SeedSequence([int(seed),int(tag),int(iteration)]))


@contextlib.contextmanager
def count_singletons():
    """Only add counters to existing extension functions; no change to choices."""
    original,options=search.insertion_options,search.InsertionIndex.options
    def insertion(*a,**kw):
        stats=kw.get('stats')
        if stats is not None:stats['singleton_checks']=stats.get('singleton_checks',0)+1
        return original(*a,**kw)
    def indexed(self,customer):
        if self.stats is not None:self.stats['singleton_checks']=self.stats.get('singleton_checks',0)+1
        return options(self,customer)
    search.insertion_options=insertion;search.InsertionIndex.options=indexed
    try:yield
    finally:search.insertion_options=original;search.InsertionIndex.options=options


class PairedHeatmap:
    def __init__(self,predictor,shuffled,seed):
        self.predictor,self.shuffled,self.seed=predictor,shuffled,seed
        self.forward_seconds=0.;self.calls=0
    def sync(self):
        import jax
        jax.block_until_ready(self.predictor.state)
    def heatmap(self,task,routes,removed,variant,step):
        from profit_neural import predict
        start=time.perf_counter()
        batch,_=partial_batch(task,routes,removed,variant)
        # Legacy batch validation receives the current full WORKING solution.
        # Only visible erased-edge context and current problem features reach
        # inference; supervision targets/row weights are explicitly discarded.
        logits=predict(self.predictor,{k:batch[k] for k in ('features','adjacency','timestep')})
        shifted=logits-logits.max(axis=1,keepdims=True)
        heat=shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))
        # Both controls generate a permutation and perform the same gather/copy.
        random_perm=np.r_[0,stream(self.seed,40,step).permutation(np.arange(1,101))]
        perm=random_perm if self.shuffled else np.arange(101)
        heat=heat[np.ix_(perm,perm)]
        self.forward_seconds+=time.perf_counter()-start;self.calls+=1
        return heat


def meter(task):
    original=task.route;counts=dict(route_requests=0)
    def route(r):
        counts['route_requests']+=1
        return original(tuple(r))
    route.cache_info=original.cache_info
    task.route=route
    return counts


def alns_run(task,arm,*,provider,seconds,iterations,seed,regime):
    if task.fold!=0 or task.role!='train' or arm not in ARMS[:3]:raise ValueError('train-only mechanism gate')
    affinity=single_cpu_guard();requests=meter(task)
    loading=time.perf_counter()
    sys.path.insert(0,str(EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
    import alns
    from alns import ALNS
    from alns.accept import SimulatedAnnealing
    from alns.select import RouletteWheel
    assert str(alns.__file__).startswith(str(EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
    loading=time.perf_counter()-loading
    clock=SearchClock(task,seconds,sync=provider.sync if provider else None)
    stats={};trace=[];count=0;complete=0
    uniform=np.random.default_rng(seed)
    initial=None
    try:
        initial=clock.initialize()
        initial_score=task.evaluate(initial)
        nominal=task.model.price*sum(r[3] for r in task.ins['nodes'])
        class State:
            def __init__(self,routes,pending=(),fallback=None,score=None):
                self.routes=tuple(tuple(r) for r in routes);self.pending=tuple(pending);self.fallback=fallback
                self.value=math.inf if pending else nominal-(score or task.evaluate(routes))['net_benefit_U']
            def objective(self):return self.value
        class Selection:
            def __init__(self):self.inner=RouletteWheel([25,5,1,0],.8,3,2)
            def __call__(self,rng,best,current):
                d,r=self.inner(stream(seed,10,count),best,current)
                trace[-1].update(destroy_index=int(d),repair_index=int(r));return d,r
            def update(self,cand,d,r,outcome):
                nonlocal complete
                self.inner.update(cand,d,r,outcome)
                trace[-1].update(outcome=int(outcome),accepted=int(outcome)<3,
                    completed_s=clock.elapsed(),candidate_U=nominal-cand.objective())
                complete+=1
        initial_state=State(initial,score=initial_score)
        sa=SimulatedAnnealing(max(1.,.02*initial_state.objective()),.01,.98)
        def accept(rng,best,current,candidate):
            if clock.elapsed()>seconds:raise search.BudgetExpired()
            value=sa(stream(seed,30,count),best,current,candidate)
            if clock.elapsed()>seconds:raise search.BudgetExpired()
            return value
        def stop(rng,best,current):
            nonlocal count
            if count>=iterations or clock.elapsed()>=seconds:return True
            count+=1
            random_removed=tuple(int(i) for i in uniform.choice(np.arange(1,101),10,replace=False))
            trace.append(dict(iteration=count,started_s=clock.elapsed(),before_routes=[list(r) for r in current.routes],
                before_U=nominal-current.objective(),random_removed=list(random_removed),completed_s=None))
            return False
        def destroy(state,rng,mode):
            if mode=='related':
                center=int(stream(seed,20,count).integers(1,101))
                removed=sorted(range(1,101),key=lambda i:(task.ins['distance'][center][i],i))[:10]
            elif mode=='worst':
                values=[]
                for route in state.routes:
                    before=task.route(route).net_benefit
                    for i in route:
                        shortened=tuple(j for j in route if j!=i)
                        after=task.route(shortened).net_benefit if shortened else 0
                        values.append((task.model.price*task.ins['nodes'][i][3]-(before-after),i))
                removed=[i for _,i in sorted(values,reverse=True)[:10]]
            else:removed=trace[-1]['random_removed']
            partial=search.remove_customers(state.routes,removed)
            trace[-1].update(removed=list(removed),partial_routes=[list(r) for r in partial])
            return State(partial,removed,state)
        engine=ALNS(np.random.default_rng(seed))
        for mode in ('random','related','worst'):
            engine.add_destroy_operator(lambda state,rng,mode=mode:destroy(state,rng,mode),name=mode)
        for use_regret in (False,True):
            def restore(state,rng,use_regret=use_regret):
                before=dict(stats)
                heat=None if provider is None else provider.heatmap(task,state.fallback.routes,state.pending,'maskco_base',count-1)
                routes=search.repair(task,state.routes,state.pending,heatmap=heat,topk=8,
                    regret=use_regret if arm=='original_alns' else True,deadline=clock.deadline,
                    implementation='classic' if arm=='original_alns' else 'vectorized',stats=stats,
                    fallback=arm=='original_alns')
                # Every candidate, including worse working solutions, is independently
                # audited before the unchanged acceptance criterion can see it.
                score=task.evaluate(routes,audit=True)
                trace[-1]['candidate_audit_completed_s']=clock.elapsed()
                trace[-1]['operator_counts']={k:v-before.get(k,0) for k,v in stats.items()}
                if clock.elapsed()>seconds:raise search.BudgetExpired()
                if not clock.events or score['net_benefit_U']>clock.events[-1]['score']['net_benefit_U']+1e-7:
                    if not clock.offer(routes,count):raise search.BudgetExpired()
                return State(routes,score=score)
            # Two aliases retain the original selector dimensions and draw count.
            # Candidate replaces BOTH original repair slots with guided regret2.
            engine.add_repair_operator(restore,name=('greedy' if not use_regret else 'regret2') if arm=='original_alns' else ('guided_regret2_alias'+str(int(use_regret))))
        with count_singletons():engine.iterate(initial_state,Selection(),accept,stop)
    except search.BudgetExpired:pass
    except Exception as exc:clock.failure=type(exc).__name__+': '+str(exc)
    result=clock.finish(arm,complete,task=task.identity(),regime=regime,seed=seed,
        cpu_affinity=affinity,operator_counts=stats,trace=trace,
        one_time_library_loading_s=loading,route_work=dict(**requests,**task.route.cache_info()._asdict()),
        inference_calls=provider.calls if provider else 0,inference_feature_transfer_seconds=provider.forward_seconds if provider else 0,
        attempted_iterations=count,requested_iterations=iterations,
        accepted=sum(bool(t.get('accepted')) for t in trace),
        accepted_worse=sum(bool(t.get('accepted')) and t.get('candidate_U',math.inf)<t['before_U']-1e-7 for t in trace))
    result['fixed_work_complete']=regime!='fixed' or complete==iterations
    return result


def base_run(task,provider,*,seconds,iterations,seed,regime):
    from timed_search import guided_search
    requests=meter(task)
    with count_singletons():result=guided_search(task,provider,'maskco_base',seconds=seconds,iterations=iterations,seed=seed)
    result.update(method='base_maskco',seed=seed,regime=regime,cpu_affinity=single_cpu_guard(),
        route_work=dict(**requests,**task.route.cache_info()._asdict()),accepted=max(0,len(result['history'])-1),accepted_worse=0,
        requested_iterations=iterations,fixed_work_complete=regime!='fixed' or result['iterations']==iterations)
    return result
