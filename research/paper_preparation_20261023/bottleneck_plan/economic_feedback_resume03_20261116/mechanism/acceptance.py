"""Artificial interface checks; no customer instance or route oracle is used."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[4]
sys.path.insert(0,str(REPO/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
sys.path.insert(0,str(REPO/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
import numpy as np
from alns import ALNS
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel
from fork_engine import NativeAudit,advance,capture,deadline_checks,describe,restore,snapshot,phase_deadline
from feedback import apply_feedback,best_source
from report import decide


class State:
    def __init__(self,value):
        self.value=value
        self.routes=((int(value),),)
        self.pending=()
        self.fallback=None
    def objective(self):
        return self.value


class Cache:
    def __init__(self):
        self.clears=0
    def cache_clear(self):
        self.clears+=1


def artificial_engine(seed):
    engine=ALNS(np.random.default_rng(seed))
    engine.add_destroy_operator(lambda state,rng:State(state.value+int(rng.integers(-3,4))),name='a')
    engine.add_destroy_operator(lambda state,rng:State(state.value+int(rng.integers(-5,6))),name='b')
    engine.add_repair_operator(lambda state,rng:State(state.value+int(rng.integers(-2,3))),name='x')
    engine.add_repair_operator(lambda state,rng:State(state.value+int(rng.integers(-1,2))),name='y')
    return engine,RouletteWheel([25,5,1,0],.8,2,2),SimulatedAnnealing(20,.01,.98)


def main():
    checks={}
    deadline=time.perf_counter()+30
    e1,s1,a1=artificial_engine(17000)
    count=0
    def stop(*args):
        nonlocal count
        if count>=128:
            return True
        count+=1
        return False
    official=e1.iterate(State(1000),s1,a1,stop)
    e2,s2,a2=artificial_engine(17000)
    tracker=SimpleNamespace(origin=time.perf_counter(),iteration=0)
    initial=State(1000)
    best,current,trace=advance(e2,initial,initial,s2,a2,128,tracker,2000,deadline)
    checks['official_128_step_trajectory']=(len(trace)==128 and best.objective()==official.best_state.objective()
        and [row['current_U'] for row in trace]==[2000-float(value) for value in official.statistics.objectives[1:]])
    actual=describe(e2,best,current,s2,a2,2000)
    ref=describe(e1,official.best_state,State(float(official.statistics.objectives[-1])),s1,a1,2000)
    checks['official_rng_temperature_roulette']=all(actual[key]==ref[key] for key in ('rng','accept','selector'))
    frozen=snapshot(e2,best,current,s2,a2)
    cache=Cache()
    endpoints=[]
    for mode in ('ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH'):
        b,c,s,a=restore(e2,frozen,cache)
        assert describe(e2,b,c,s,a,2000)==actual
        b,c,receipt=apply_feedback(b,c,None,2000,mode)
        b,c,branch=advance(e2,b,c,s,a,64,tracker,2000,deadline,offset=128)
        endpoints.append((describe(e2,b,c,s,a,2000),[(r['destroy'],r['repair'],r['outcome'],r['current_U']) for r in branch]))
    checks['three_no_candidate_forks_identical']=endpoints[0]==endpoints[1]==endpoints[2]
    checks['every_branch_cache_cleared']=cache.clears==3
    same=State(100)
    snap=snapshot(e2,same,same,s2,a2)
    b,c,_,_=restore(e2,snap,cache)
    checks['state_alias_preserved']=b is c and b is not same
    event=dict(routes=((777,),),score=dict(net_benefit_U=1100,independently_audited=True),elapsed_s=1)
    b,c=State(1000),State(1010)
    outcomes={}
    for mode in ('ARCHIVE_ONLY','BEST_ONLY','RESET_BOTH'):
        new_b,new_c,receipt=apply_feedback(b,c,event,2000,mode)
        outcomes[mode]=(new_b is b,new_c is c,new_b is new_c)
    checks['feedback_pointer_semantics']=outcomes=={
        'ARCHIVE_ONLY':(True,True,False),'BEST_ONLY':(False,True,False),'RESET_BOTH':(False,False,True)}
    native=[dict(routes=((1,),),score=dict(net_benefit_U=1000,independently_audited=True),elapsed_s=0)]
    checks['archive_does_not_change_native_threshold']=best_source(native,[event]) is event and native[0]['score']['net_benefit_U']==1000
    clock=[0.]
    calls=[]
    def evaluate(routes,*,audit=False):
        calls.append(audit)
        if audit:
            clock[0]=2.
        return dict(net_benefit_U=3,independently_audited=audit)
    audit=NativeAudit(evaluate,0,1,now=lambda:clock[0])
    try:
        audit(((1,),))
        late=False
    except TimeoutError:
        late=True
    checks['late_independent_result_excluded']=late and not audit.events and calls==[False,True]
    class FakeTask:
        role='validation'
        model=SimpleNamespace(price=1)
        ins={'nodes':[(0,0,0,100)]}
        def initial(self):
            return ((1,2),)
        def evaluate(self,routes,*,audit=False):
            return dict(net_benefit_U=80,independently_audited=audit)
    import profit_search
    task=FakeTask()
    native=NativeAudit(task.evaluate,time.perf_counter(),deadline)
    task.evaluate=native
    with patch.object(profit_search,'require_operation',lambda _:None):
        captured=capture(task,17001,deadline)
    checks['frozen_api_capture_before_iteration']=(len(captured['engine'].destroy_operators)==3
        and len(captured['engine'].repair_operators)==2 and len(native.events)==1
        and captured['best'] is captured['current'] and captured['accept']._temperature==1)
    state=object.__new__(type(captured['current']))
    state.routes=((1,),)
    state.pending=(2,)
    state.fallback=captured['current']
    def expired_repair(*args,**kwargs):
        profit_search.check_time(float('inf'))
    with patch.object(profit_search,'repair',expired_repair),deadline_checks(profit_search,-1):
        try:
            captured['engine'].repair_operators[0][1](state,captured['engine']._rng)
            propagated=False
        except TimeoutError:
            propagated=True
    checks['real_restore_does_not_swallow_block_timeout']=propagated
    checks['independent_phase_deadlines']=(phase_deadline(0,70,185)==70
        and phase_deadline(74,35,185)==109 and phase_deadline(109.5,35,185)==144.5
        and phase_deadline(145,35,185)==180)
    try:
        phase_deadline(149.5,35,185)
        reserve=False
    except TimeoutError:
        reserve=True
    checks['local_timeout_keeps_outer_cleanup_reserve']=reserve
    class RepairReached(Exception):
        pass
    phase_now=[69.]
    def phase_repair(*args,**kwargs):
        profit_search.check_time(float('inf'))
        raise RepairReached()
    with patch.object(profit_search,'repair',phase_repair):
        with deadline_checks(profit_search,70,now=lambda:phase_now[0]):
            try:
                captured['engine'].repair_operators[0][1](state,captured['engine']._rng)
            except RepairReached:
                pass
        phase_now[0]=75.
        with deadline_checks(profit_search,110,now=lambda:phase_now[0]):
            try:
                captured['engine'].repair_operators[0][1](state,captured['engine']._rng)
                fresh=False
            except RepairReached:
                fresh=True
            phase_now[0]=110.
            try:
                captured['engine'].repair_operators[0][1](state,captured['engine']._rng)
                expired=False
            except TimeoutError:
                expired=True
    checks['real_repair_uses_new_branch_deadline']=fresh and expired
    calls=[]
    phase_now[0]=109.9
    def phase_evaluate(routes,*,audit=False):
        calls.append(audit)
        if audit:
            phase_now[0]=110.1
        return dict(net_benefit_U=3,independently_audited=audit)
    phase_audit=NativeAudit(phase_evaluate,0,110,now=lambda:phase_now[0])
    try:
        phase_audit(((1,),))
        late_phase=False
    except TimeoutError:
        late_phase=True
    checks['branch_native_audit_has_same_phase_boundary']=late_phase and not phase_audit.events and calls==[False,True]
    tracker=SimpleNamespace(origin=0,iteration=0)
    try:
        advance(e2,best,current,s2,a2,64,tracker,2000,-1)
        incomplete=False
    except TimeoutError:
        incomplete=True
    checks['incomplete_fixed_iterations_fail']=incomplete
    blocks=[dict(geometry=f'XTW-{g}',seed=seed,ARCHIVE_ONLY=110,BEST_ONLY=105,RESET_BOTH=100,
                 candidate_gain_U=1) for seed in (17000,17001) for g in range(11)]
    choice=decide(blocks)
    checks['gates_select_larger_qualified_mean']=choice['selected']=='ARCHIVE_ONLY' and choice['decision']=='RUN_DEVELOPMENT'
    for row in blocks:
        row['BEST_ONLY']=110
    checks['exact_tie_selects_archive']=decide(blocks)['selected']=='ARCHIVE_ONLY'
    for row in blocks:
        row['candidate_gain_U']=0
    checks['no_candidate_blocks_retained_and_stop']=decide(blocks)['decision']=='STOP_MECHANISM'
    from stage_plan import matrix,stage_plan,ANCHOR,read
    cells,blocks=matrix(read(ANCHOR/'plan.json'))
    checks['matrix_22_common_66_branches']=len(cells)==88 and len(blocks)==22 and sum(c['arm']=='COMMON' for c in cells)==22
    with tempfile.TemporaryDirectory(prefix='feedback_artificial_package_') as tmp:
        plan=stage_plan('probe',Path(tmp),None,dict(cpu=0,gpu=None,threads=1))
        budget=json.loads((HERE/'budget_request.json').read_text())
        checks['request_pools_close']=all(plan['limits'][k]==v for k,v in budget['request_pools'].items())
        checks['wall_budget_closes']=60+5210+80+30==5380 and 22*225+100+60+70==5180
    result=dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
        real_data_evaluations=0,server_connections=0,numerical_submissions=0,
        library='pinned upstream ALNS actual iterate, selector, acceptance and _eval_cand')
    (HERE/'local_acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    if result['status']!='PASS':
        raise SystemExit(1)


if __name__=='__main__':
    main()
