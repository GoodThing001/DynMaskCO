"""Bounded complete-profit alternatives to the frozen MASKCO regret repair."""
from dataclasses import dataclass
import time

EPS=1e-7

@dataclass(frozen=True)
class Prefix:
    step:int
    routes:tuple
    pending:tuple
    first_customer:int
    first_option:tuple
    second_customer:int|None
    second_customer_option:tuple|None
    customer_gap:float|None
    second_position:tuple|None
    position_gap:float|None

def apply(routes,pending,customer,option):
    updated=list(routes);_,rid,_,new=option
    if rid==len(updated):updated.append(tuple(new))
    else:updated[rid]=tuple(new)
    return tuple(updated),tuple(i for i in pending if i!=customer)

def trace_repair(task,partial,removed,heatmap,deadline,*,stats=None,index_type=None,check=None):
    from profit_search import InsertionIndex,check_time
    index_type=index_type or InsertionIndex;check=check or check_time
    routes,pending=list(partial),sorted(removed);prefixes=[]
    while pending:
        check(deadline);index=index_type(task,routes,heatmap,8,deadline,stats,False)
        decisions=[];options={}
        for i in pending:
            check(deadline);choices=index.options(i)
            if not choices:raise ValueError('singleton-feasible cohort must permit completion with K=n')
            priority=choices[0][0]-choices[1][0] if len(choices)>1 else choices[0][0]
            decisions.append((priority,-i,i,choices[0]));options[i]=choices
        ordered=sorted(decisions,reverse=True);first=ordered[0];i=first[2];choices=options[i]
        second=ordered[1] if len(ordered)>=2 else None
        different=next((v for v in choices[1:] if v[1:]!=choices[0][1:]),None)
        prefixes.append(Prefix(len(prefixes),tuple(tuple(r) for r in routes),tuple(pending),i,first[3],
            second[2] if second else None,second[3] if second else None,
            first[0]-second[0] if second else None,different,
            choices[0][0]-different[0] if different is not None else None))
        _,rid,_,new=first[3]
        if rid==len(routes):routes.append(new)
        else:routes[rid]=new
        pending.remove(i)
    routes=tuple(routes);score=task.evaluate(routes)
    return routes,prefixes,score

def choose_prefix(prefixes,kind,random=False,rng=None):
    eligible=[p for p in prefixes if len(p.pending)>=2 and
        (p.second_customer is not None if kind=='customer' else p.second_position is not None)]
    if not eligible:return None
    if random:return eligible[int(rng.integers(len(eligible)))]
    return min(eligible,key=lambda p:(p.customer_gap if kind=='customer' else p.position_gap,p.step))

def complete_alternative(task,prefix,kind,heatmap,deadline,stats):
    from profit_search import repair
    customer=prefix.second_customer if kind=='customer' else prefix.first_customer
    option=prefix.second_customer_option if kind=='customer' else prefix.second_position
    routes,pending=apply(prefix.routes,prefix.pending,customer,option)
    return repair(task,routes,pending,heatmap=heatmap,topk=8,regret=True,deadline=deadline,
        implementation='vectorized',stats=stats,fallback=False)

def repair_with_completion_lookahead(task,source_routes,partial,removed,heatmap,deadline,version,branch_rng,
        *,random_branch=False,stats=None,emit=None,now=time.perf_counter):
    from profit_search import BudgetExpired,check_time
    if version not in ('zero','R1','R2'):raise ValueError('only zero/R1/R2 are defined')
    emit=emit or (lambda row:None)
    counts=dict(base_complete=0,customer_attempted=0,customer_complete=0,position_attempted=0,position_complete=0,
        base_improves=0,branch_beats_base=0,branch_beats_source=0,duplicate_complete=0,unfinished_branches=0,
        basic_seconds=0.,branch_seconds=0.,record_selection_seconds=0.)
    start=now();base,trace,score=trace_repair(task,partial,removed,heatmap,deadline,stats=stats)
    counts['base_complete']=1;counts['basic_seconds']=now()-start
    source_value=task.evaluate(source_routes)['net_benefit_U']
    best,best_score,best_kind=base,score,'base'
    def output(kind,routes,value,**extra):
        emit(dict(kind=kind,routes=routes,score=value,completed_s=now(),before_deadline=now()<=deadline,**extra))
    output('base',base,score)
    if version=='zero':return best,counts
    check_time(deadline)
    if score['net_benefit_U']>source_value+EPS:
        counts['base_improves']=1;return base,counts
    selection_start=now()
    kinds=('customer',) if version=='R1' else ('customer','position')
    selected={kind:choose_prefix(trace,kind,random_branch,branch_rng[0 if kind=='customer' else 1]) for kind in kinds}
    emit(dict(kind='branch_selection',random=random_branch,version=version,
        trace=[dict(step=p.step,first_customer=p.first_customer,second_customer=p.second_customer,
            customer_gap=p.customer_gap,position_gap=p.position_gap) for p in trace],
        selected={k:None if p is None else p.step for k,p in selected.items()}))
    counts['record_selection_seconds']=now()-selection_start
    seen={tuple(tuple(r) for r in base)}
    for kind in kinds:
        prefix=selected[kind]
        if prefix is None:continue
        if now()>=deadline:break
        counts[kind+'_attempted']+=1;branch_start=now()
        try:
            branch=complete_alternative(task,prefix,kind,heatmap,deadline,stats)
            candidate_score=task.evaluate(branch);counts[kind+'_complete']+=1
            key=tuple(tuple(r) for r in branch)
            counts['duplicate_complete']+=int(key in seen);seen.add(key)
            output(kind,branch,candidate_score,branch_step=prefix.step,forced_customer=prefix.second_customer if kind=='customer' else prefix.first_customer,
                prefix_routes=prefix.routes,prefix_pending=prefix.pending,
                forced_option=prefix.second_customer_option if kind=='customer' else prefix.second_position)
            if now()<=deadline and candidate_score['net_benefit_U']>best_score['net_benefit_U']+EPS:
                best,best_score,best_kind=branch,candidate_score,kind
        except BudgetExpired:
            counts['unfinished_branches']+=1;emit(dict(kind='unfinished',branch=kind,branch_step=prefix.step,score=None));break
        finally:counts['branch_seconds']+=now()-branch_start
    counts['branch_beats_base']=int(best_score['net_benefit_U']>score['net_benefit_U']+EPS)
    counts['branch_beats_source']=int(best_kind!='base' and best_score['net_benefit_U']>source_value+EPS)
    emit(dict(kind='selected_complete',selected_kind=best_kind,net_benefit_U=best_score['net_benefit_U'],before_deadline=now()<=deadline))
    return best,counts
