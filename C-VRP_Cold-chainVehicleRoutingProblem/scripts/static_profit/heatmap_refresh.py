"""MASKCO regret repair with one optional heatmap refresh after insertion5."""
import time
import numpy as np
from profit_core import partial_batch,route_edges,ProfitTask
from profit_search import InsertionIndex,remove_customers,check_time,BudgetExpired
from timed_search import SearchClock,single_cpu_guard
from experiment_scope import require_case,require_operation

INPUTS=('features','adjacency','timestep')

def initial_input(task,routes,removed):
    batch,partial=partial_batch(task,routes,removed,'maskco_base')
    return {k:batch[k] for k in INPUTS},partial

def refreshed_input(features,partial,pending):
    """Only static features, visible route edges and uninserted flags are inputs."""
    f=features.copy();n=f.shape[1];pending=set(pending)
    visible=[i for r in partial for i in r]
    if len(visible)!=len(set(visible)) or set(visible)!=set(range(1,n))-pending:
        raise ValueError('visible routes and pending mask disagree')
    f[0,:,10]=1
    f[0,list(pending),10]=0
    adjacency=np.zeros((n,n),np.float32)
    for a,b in route_edges(partial):adjacency[a,b]+=1;adjacency[b,a]+=1
    timestep=adjacency[1:].sum()/((n-1)*2)
    return dict(features=f,adjacency=adjacency[None],timestep=np.array([timestep],np.float32))

class Heatmaps:
    def __init__(self,model):
        self.model=model;self.calls=0;self.initial_calls=0;self.refresh_calls=0
        self.features_s=0.;self.forward_s=0.;self.first=None
    def sync(self):
        import jax
        jax.block_until_ready(self.model.state)
    def forward(self,batch,refresh=False):
        from profit_neural import predict
        t=time.perf_counter();logits=predict(self.model,batch);self.forward_s+=time.perf_counter()-t
        self.calls+=1
        if refresh:self.refresh_calls+=1
        else:self.initial_calls+=1
        if self.first is None:self.first={**{k:v.copy() for k,v in batch.items()},'logits':logits.copy()}
        shifted=logits-logits.max(axis=1,keepdims=True)
        return shifted-np.log(np.exp(shifted).sum(axis=1,keepdims=True))
    def initial(self,task,routes,removed):
        t=time.perf_counter();batch,partial=initial_input(task,routes,removed)
        self.features_s+=time.perf_counter()-t
        return self.forward(batch),partial,batch['features']
    def refresh(self,features,partial,pending):
        t=time.perf_counter();batch=refreshed_input(features,partial,pending)
        self.features_s+=time.perf_counter()-t
        return self.forward(batch,True)

def repair(task,partial,removed,heatmap,*,deadline,stats,refresh=None):
    """Original vectorized top8 regret2 decisions, with a fresh index each step."""
    require_operation('search')
    routes,pending=list(partial),sorted(removed);inserted=[]
    while pending:
        check_time(deadline)
        if len(inserted)==5 and refresh is not None:
            heatmap=refresh(tuple(routes),tuple(pending),tuple(inserted))
            check_time(deadline)
        index=InsertionIndex(task,routes,heatmap,8,deadline,stats,False)
        decisions=[]
        for i in pending:
            check_time(deadline);choices=index.options(i)
            if not choices:raise ValueError('singleton-feasible cohort must permit completion with K=n')
            priority=choices[0][0]-choices[1][0] if len(choices)>1 else choices[0][0]
            decisions.append((priority,-i,i,choices[0]))
        _,_,i,(_,rid,pos,new)=max(decisions)
        if rid==len(routes):routes.append(new)
        else:routes[rid]=new
        pending.remove(i);inserted.append(i)
    routes=tuple(routes);task.evaluate(routes)
    return routes,tuple(inserted)

def execute_cell(spec,model):
    require_case(spec['case'],0,'train');require_operation('search');require_operation('infer')
    affinity=single_cpu_guard();provider=Heatmaps(model)
    cap=180 if spec['regime']=='fixed' else 60
    limit=32 if spec['regime']=='fixed' else 1000000
    clock=SearchClock(None,cap,sync=provider.sync)
    begin=time.perf_counter();task=ProfitTask(spec['case'],fold=0,role='train');clock.task=task
    loading=time.perf_counter()-begin;original=task.route;requests=[0]
    def route(r):requests[0]+=1;return original(tuple(r))
    task.route=route;trace=[];stats={};completed=0;routes=None
    rng=np.random.default_rng(spec['seed'])
    try:
        routes=clock.initialize();value=task.evaluate(routes)['net_benefit_U']
        for step in range(limit):
            if clock.elapsed()>=cap:break
            removed=tuple(int(i) for i in rng.choice(np.arange(1,101),10,replace=False))
            event=dict(iteration=step+1,started_s=clock.elapsed(),before_routes=routes,before_U=value,
                removed=removed,completed=False,accepted=False,candidate_routes=None,refresh=None)
            trace.append(event);old_counts=dict(stats);t=time.perf_counter()
            try:
                heat,partial,features=provider.initial(task,routes,removed)
                check_time(clock.deadline)
                def refresh(visible,pending,inserted):
                    info=dict(partial_routes=visible,pending=pending,inserted=inserted,started_s=clock.elapsed())
                    event['refresh']=info
                    new=provider.refresh(features,visible,pending)
                    info['completed_s']=clock.elapsed();return new
                candidate,order=repair(task,partial,removed,heat,deadline=clock.deadline,stats=stats,
                    refresh=refresh if spec['arm']=='refresh5' else None)
                score=task.evaluate(candidate);event.update(candidate_routes=candidate,insertion_order=order,candidate_score=score)
                if clock.elapsed()>cap:break
                if score['net_benefit_U']>value+1e-7:
                    accepted=clock.offer(candidate,step+1);event['accepted']=accepted
                    event['accept_audit_completed_s']=clock.elapsed()
                    if not accepted and clock.elapsed()>cap:break
                    if accepted:routes,value=candidate,score['net_benefit_U']
                if clock.elapsed()>cap:break
                completed+=1;event['completed']=True
                event['after_U']=value
            finally:
                event['finished_s']=clock.elapsed();event['reconstruction_s']=time.perf_counter()-t;event['forward_calls_so_far']=provider.calls
                event['operator_counts']={k:v-old_counts.get(k,0) for k,v in stats.items()}
    except BudgetExpired:pass
    except Exception as exc:clock.failure=type(exc).__name__+': '+str(exc)
    result=clock.finish(spec['arm'],completed,task=task.identity(),spec=spec,fold=0,regime=spec['regime'],seed=spec['seed'],
        trace=trace,operator_counts=stats,forward_calls=provider.calls,initial_forwards=provider.initial_calls,
        refresh_forwards=provider.refresh_calls,first_forward=provider.first,
        route_work=dict(route_requests=requests[0],**original.cache_info()._asdict()),
        cpu_affinity=affinity,feature_seconds=provider.features_s,forward_sync_transfer_seconds=provider.forward_s)
    result['anytime']={k:v['incumbent'] for k,v in result['anytime'].items()}
    result['timing']['problem_loading_in_budget_s']=loading
    result['fixed_work_complete']=spec['regime']!='fixed' or completed==32
    return result
