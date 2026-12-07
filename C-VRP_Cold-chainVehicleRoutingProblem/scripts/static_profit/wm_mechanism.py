"""WM train-only mechanism. No optimizer, ALNS, SA or changed constraints."""
from contextlib import contextmanager
import copy
import math
import time


def frozen_routes(routes):return tuple(tuple(r) for r in routes)


class WorkingBest:
    """One audited transaction; independent owned snapshots of working and best."""
    def __init__(self,policy):
        if policy not in ('best_only','unconditional_feasible'):raise ValueError('unknown working policy')
        self.policy=policy;self.current=None;self.best=None;self.current_score=None;self.best_score=None
        self.events=[]

    def consider(self,routes,audit,elapsed,budget,iteration):
        candidate=frozen_routes(routes)
        try:score=copy.deepcopy(audit(candidate))
        except ValueError as exc:
            from experiment_scope import ScopeViolation
            if isinstance(exc,ScopeViolation):raise
            return dict(status='infeasible',error=str(exc),accepted=False,best_improved=False)
        if not isinstance(score,dict) or score.get('independently_audited') is not True:
            return dict(status='unaudited',accepted=False,best_improved=False)
        if not math.isfinite(score['net_benefit_U']):return dict(status='nonfinite',accepted=False,best_improved=False)
        completed=elapsed()
        if completed>budget:return dict(status='late',audit_completed_s=completed,accepted=False,best_improved=False,score=score)
        improves=self.best is None or score['net_benefit_U']>self.best_score['net_benefit_U']+1e-7
        accepted=self.current is None or self.policy=='unconditional_feasible' or score['net_benefit_U']>self.current_score['net_benefit_U']+1e-7
        if accepted:self.current=copy.deepcopy(candidate);self.current_score=copy.deepcopy(score)
        if improves:
            self.best=copy.deepcopy(candidate);self.best_score=copy.deepcopy(score)
            self.events.append(dict(iteration=iteration,elapsed_s=completed,routes=copy.deepcopy(candidate),score=copy.deepcopy(score)))
        return dict(status='valid',audit_completed_s=completed,accepted=accepted,best_improved=improves,score=score)


class MatchedProvider:
    def __init__(self,model,seed):self.model,self.seed=model,seed;self.calls=0;self.seconds=0.
    def sync(self):
        import jax
        jax.block_until_ready(self.model.state)
    def heatmaps(self,task,routes,removed,step):
        import numpy as np
        from profit_core import partial_batch
        from profit_neural import predict
        start=time.perf_counter()
        batch,_=partial_batch(task,routes,removed,'maskco_base')
        logits=predict(self.model,batch);self.calls+=1
        logits=logits-logits.max(axis=1,keepdims=True)
        trained=logits-np.log(np.exp(logits).sum(axis=1,keepdims=True))
        rng=np.random.default_rng(np.random.SeedSequence([self.seed,40,step]))
        perm=np.r_[0,rng.permutation(np.arange(1,101))]
        shuffled=trained[np.ix_(perm,perm)]
        distance=-np.asarray(task.ins['distance'],dtype=np.float64)
        self.seconds+=time.perf_counter()-start
        return dict(trained=trained,shuffled=shuffled,distance_top8=distance)


@contextmanager
def matched_index(heatmaps,ranking):
    """All arms compute all three orders; exact repair remains original top8."""
    import numpy as np
    import profit_search as search
    Original=search.InsertionIndex
    class Index(Original):
        def options(self,customer):
            edges=self.edges[self.edges[:,4]+self.task.ins['nodes'][customer][3]<=20000]
            if len(edges):
                rid,pos,a,b,_=edges.T
                for name in ('trained','shuffled','distance_top8'):
                    heat=heatmaps[name]
                    priority=heat[a,customer]+heat[customer,b]-heat[a,b]
                    np.lexsort((pos,rid,-priority))  # Deliberately done in ALL arms.
            if self.stats is not None:
                self.stats['matched_order_positions']=self.stats.get('matched_order_positions',0)+3*len(edges)
            original_route=self.task.route
            def observed_route(route):
                if tuple(route)==(customer,) and self.stats is not None:
                    self.stats['singleton_checks']=self.stats.get('singleton_checks',0)+1
                return original_route(route)
            self.task.route=observed_route
            try:return super().options(customer)
            finally:self.task.route=original_route
    search.InsertionIndex=Index
    try:yield
    finally:search.InsertionIndex=Original


def reconstruct(task,routes,removed,heatmaps,ranking,deadline,stats):
    import profit_search as search
    partial=search.remove_customers(routes,removed)
    with matched_index(heatmaps,ranking):
        return search.repair(task,partial,removed,heatmap=heatmaps[ranking],topk=8,regret=True,
            deadline=deadline,implementation='vectorized',stats=stats,fallback=False)


def execute_cell(spec,model):
    import datetime
    import numpy as np
    from profit_core import ProfitTask
    from profit_search import BudgetExpired
    from timed_search import single_cpu_guard
    from experiment_scope import require_case,require_operation
    require_case(spec['case'],0,'train');require_operation('search')
    affinity=single_cpu_guard();provider=MatchedProvider(model,spec['seed']);provider.sync()
    cap=180 if spec['regime']=='fixed' else 60
    limit=32 if spec['regime']=='fixed' else 1000000
    begin=time.perf_counter();utc=datetime.datetime.now(datetime.timezone.utc)
    elapsed=lambda:time.perf_counter()-begin;deadline=begin+cap
    task=ProfitTask(spec['case'],fold=0,role='train');loading=elapsed()
    requests={'route_requests':0};original=task.route
    def route(r):requests['route_requests']+=1;return original(tuple(r))
    task.route=route
    engine=WorkingBest(spec['policy']);trace=[];stats={};rng=np.random.default_rng(spec['seed'])
    completed=0;failure=None;initialization=None;fallback=None
    try:
        fallback=task.initial()
        init=engine.consider(fallback,lambda r:task.evaluate(r,audit=True),elapsed,cap,0)
        initialization=elapsed()
        if init['status']!='valid':raise RuntimeError('Initialization did not finish audited in budget: '+init['status'])
        for step in range(limit):
            if elapsed()>=cap:break
            removed=tuple(int(i) for i in rng.choice(np.arange(1,101),10,replace=False))
            before=engine.current;currentU=engine.current_score['net_benefit_U'];bestU=engine.best_score['net_benefit_U']
            event=dict(iteration=step+1,started_s=elapsed(),before_routes=before,before_U=currentU,before_best_U=bestU,
                removed=removed,completed=False,accepted=False,candidate_routes=None,audit_completed_s=None)
            trace.append(event);counts0=dict(stats)
            try:
                heatmaps=provider.heatmaps(task,before,removed,step)
                candidate=reconstruct(task,before,removed,heatmaps,spec['ranking'],deadline,stats)
                event['candidate_routes']=candidate
                result=engine.consider(candidate,lambda r:task.evaluate(r,audit=True),elapsed,cap,step+1)
                event.update(result);event['candidate_U']=result.get('score',{}).get('net_benefit_U')
                if result['status']=='late':break
                if result['status']!='valid':raise RuntimeError('candidate not audited feasible: '+result['status'])
                completed+=1;event['completed']=True
                event['after_U']=engine.current_score['net_benefit_U'];event['after_best_U']=engine.best_score['net_benefit_U']
            finally:
                event['finished_s']=elapsed();event['operator_counts']={k:v-counts0.get(k,0) for k,v in stats.items()}
    except BudgetExpired:pass
    except Exception as exc:failure=type(exc).__name__+': '+str(exc)
    search_finished=elapsed();closing_start=time.perf_counter()
    final=task.evaluate(engine.best,audit=True) if engine.best is not None else None
    closing=time.perf_counter()-closing_start;total=elapsed()
    for event in engine.events:event['completed_at_utc']=(utc+datetime.timedelta(seconds=event['elapsed_s'])).isoformat()
    anytime={str(t):next((e for e in reversed(engine.events) if e['elapsed_s']<=t),None) for t in (1,10,60)}
    fixed_complete=spec['regime']!='fixed' or completed==32
    status='FAILED' if failure else ('INITIALIZATION_TIMEOUT' if not engine.events else ('BUDGET_EXHAUSTED' if search_finished>=cap else 'WORK_LIMIT_COMPLETE'))
    return dict(**spec,task=task.identity(),fold=0,role='train',formal_experiment=False,status=status,failure=failure,
        fixed_work_complete=fixed_complete,iterations=completed,attempted_iterations=len(trace),forward_calls=provider.calls,
        routes=engine.best,final=final,current_routes=engine.current,current_score=engine.current_score,
        history=engine.events,anytime=anytime,trace=trace,operator_counts=stats,
        route_work=dict(**requests,**original.cache_info()._asdict()),cpu_affinity=affinity,
        accepted=sum(bool(t.get('accepted')) for t in trace),
        accepted_worse=sum(bool(t.get('accepted')) and t.get('candidate_U',math.inf)<t['before_U']-1e-7 for t in trace),
        timing=dict(budget_s=cap,problem_loading_in_budget_s=loading,initialization_s=initialization,
            inference_features_transfer_s=provider.seconds,search_finished_s=search_finished,search_overrun_s=max(0,search_finished-cap),
            closing_audit_s=closing,total_measured_s=total,gpu_sync_before_start=True,
            boundary='instance loading, online initialization, all rankings, repair, full independent candidate audit included; loading/JIT reported separately'),
        initializer_fallback_outside_budget=fallback if engine.best is None else None)
