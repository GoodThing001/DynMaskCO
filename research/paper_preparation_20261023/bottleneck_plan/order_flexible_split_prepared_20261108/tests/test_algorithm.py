import datetime as dt
import itertools,math,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from ofs_core import *
from ofs_search import JointHook,run_online_cell
from split_core import NecessaryBounds


class Tick:
    def __init__(self):self.t=0.
    def __call__(self):return self.t


class Task:
    def __init__(self,values,tick=None):self.values=values;self.tick=tick or Tick();self.requests=[];self.audits=0;self.audit_delay=0.
    def route(self,r):
        r=tuple(r);self.requests.append(r);u=self.values.get(r)
        return SimpleNamespace(feasible=u is not None,net_benefit=u or 0.,reason='synthetic')
    def evaluate(self,routes,*,audit=False):
        if audit:self.audits+=1;self.tick.t+=self.audit_delay
        return dict(net_benefit_U=sum(self.values[tuple(r)] for r in routes))


def features(n):
    return dict(service={i:1. for i in range(1,n+1)},weight={i:1.+i for i in range(1,n+1)},
        nominal={i:100. for i in range(1,n+1)},distance=[[abs(i-j) for j in range(n+1)] for i in range(n+1)],
        distance_price=1.,cold_price=1.,speed=1.)


def engine(mode,pi,routes,values,tick=None,features_factory=None):
    tick=tick or Tick();task=Task(values,tick);event={};original={}
    for i in range(len(pi)):
        for j in range(i+1,len(pi)+1):original[i,j]=values.get(tuple(pi[i:j]))
    value=sum(values[tuple(r)] for r in routes)
    clock=SimpleNamespace(start=0.,deadline=60.,utc=dt.datetime.now(dt.timezone.utc),events=[dict(score=dict(net_benefit_U=value))],rejected_late=0)
    got=refine(mode,pi,routes,value,original,task=task,bounds=None,window=Window(0.,60.,tick),
        offer=lambda r,w:bounded_offer(clock,task,r,1,w),features_factory=features_factory or (lambda:features(len(pi))),event=event)
    return got,event,task,clock


class AlgorithmTests(unittest.TestCase):
    def test_reverse_two_and_more_distance_can_win(self):
        # U represents the complete economic score; no distance prefilter exists.
        v={(1,):4.,(2,):4.,(1,2):10.,(2,1):12.}
        for mode in ARMS[1:4]:
            got,e,t,c=engine(mode,(1,2),((1,2),),v)
            self.assertEqual(got,(((2,1),),12.));self.assertEqual(t.requests,[(2,1)])
            self.assertEqual(t.audits,1);self.assertEqual(e['gap'],'UNKNOWN')

    def test_infeasible_original_set_still_reordered(self):
        v={(1,):4.,(2,):4.,(2,1):12.}
        for mode in ARMS[2:4]:
            got,_,_,_=engine(mode,(1,2),((1,),(2,)),v)
            self.assertEqual(got[0],((2,1),))

    def test_higher_distance_but_better_complete_economics_is_accepted(self):
        distance=features(3)['distance']
        def length(order):
            route=(0,)+tuple(order)+(0,)
            return sum(distance[a][b] for a,b in zip(route,route[1:]))
        original=(1,2,3);improved=(2,1,3)
        self.assertGreater(length(improved),length(original))
        values={original:30.,improved:40.}
        for mode in ARMS[1:4]:
            got,_,_,_=engine(mode,original,(original,),values)
            self.assertEqual(got,((improved,),40.))

    def test_fixed_cuts_subset_and_joint_exhaustive_reference(self):
        pi=(1,2,3,4);v={}
        for i in range(4):
            for j in range(i+1,5):
                for order in itertools.permutations(pi[i:j]):v[order]=len(order)*5.+sum((k+1)*x for k,x in enumerate(order))*.01
        v[(3,2)]=30.;routes=((1,2),(3,4))
        p,pe,_,_=engine(ARMS[1],pi,routes,v)
        self.assertEqual([set(r) for r in p[0]],[{1,2},{3,4}])
        reference=-math.inf
        for mask in range(1<<3):
            cuts=[0]+[i+1 for i in range(3) if mask>>i&1]+[4]
            reference=max(reference,sum(max(v[o] for o in itertools.permutations(pi[i:j])) for i,j in zip(cuts,cuts[1:])))
        for mode in ARMS[2:4]:
            got,e,_,_=engine(mode,pi,routes,v)
            self.assertAlmostEqual(got[1],reference);self.assertTrue(e['domain_exhausted'])
            self.assertGreaterEqual(got[1],p[1]);self.assertEqual(e['closed_arcs'],6)
            self.assertLessEqual(e['submissions'],e['closed_arcs'])

    def test_bound_direction_and_nonnegative_conditions(self):
        f=features(4);w=Window(0,60,Tick());bound=economic_lower_bound((1,2,3,4),f,w)
        for order in itertools.permutations(range(1,5)):
            age=0.;q=0.;distance=0.;last=0
            for i in order:
                d=f['distance'][last][i];distance+=d;age+=d+f['service'][i];q+=f['weight'][i]*age;last=i
            distance+=f['distance'][last][0]
            self.assertLessEqual(bound,q+distance+(4+distance))
        f['weight'][1]=-1
        with self.assertRaises(ValueError):economic_lower_bound((1,2),f,w)

    def test_estimated_closed_path_does_not_prune_open_arcs(self):
        v={(1,):5.,(2,):5.,(1,2):9.,(2,1):50.}
        f=features(2);f['weight']={1:1e9,2:1e9}
        got,e,_,_=engine(ARMS[3],(1,2),((1,),(2,)),v,features_factory=lambda:f)
        self.assertEqual(got[1],50.);self.assertTrue(e['domain_exhausted'])

    def test_local_audit_overrun_no_history_commit(self):
        tick=Tick();task=Task({(1,):20.},tick);task.audit_delay=.51
        c=SimpleNamespace(start=0.,deadline=60.,utc=dt.datetime.now(dt.timezone.utc),events=[dict(score=dict(net_benefit_U=10.))],rejected_late=0)
        self.assertFalse(bounded_offer(c,task,((1,),),1,Window(0,60,tick)))
        self.assertEqual(len(c.events),1);self.assertEqual(c.rejected_late,1)

    def test_partial_arc_never_exposes_unclosed_best(self):
        tick=Tick();task=Task({(1,2,3):10.,(1,3,2):30.},tick);original={(0,3):10.}
        original.update({(i,j):None for i in range(3) for j in range(i+1,4) if (i,j)!=(0,3)})
        def route(r):
            tick.t+=.2;return SimpleNamespace(feasible=True,net_benefit=30.)
        task.route=route;e={}
        got=refine(ARMS[1],(1,2,3),((1,2,3),),10.,original,task=task,bounds=None,
            window=Window(0,60,tick),offer=lambda *_:self.fail('unclosed candidate offered'),features_factory=lambda:None,event=e)
        self.assertEqual(got[1],10.);self.assertTrue(e['truncated']);self.assertFalse(e['arc_records'][0]['closed']);self.assertGreater(e['overrun_s'],0)

    def test_request_error_propagates(self):
        with patch.object(Task,'route',side_effect=RuntimeError('request protection')):
            with self.assertRaisesRegex(RuntimeError,'request protection'):engine(ARMS[2],(1,2),((1,2),),{(1,2):10.})

    def test_truncation_keeps_previously_audited_improvement(self):
        tick=Tick();v={(1,2):10.,(2,1):12.,(3,4):10.,(4,3):14.};original={}
        pi=(1,2,3,4)
        for i in range(4):
            for j in range(i+1,5):original[i,j]=v.get(pi[i:j])
        task=Task(v,tick);real_route=task.route
        def slow(r):
            tick.t+=.1 if tuple(r)==(2,1) else .5
            return real_route(r)
        task.route=slow
        c=SimpleNamespace(start=0.,deadline=60.,utc=dt.datetime.now(dt.timezone.utc),events=[dict(score=dict(net_benefit_U=20.))],rejected_late=0)
        e={};got=refine(ARMS[1],pi,((1,2),(3,4)),20.,original,task=task,bounds=None,window=Window(0,60,tick),
            offer=lambda r,w:bounded_offer(c,task,r,1,w),features_factory=lambda:None,event=e)
        self.assertEqual(got,(((2,1),(3,4)),22.));self.assertTrue(e['truncated']);self.assertEqual(e['accepted'],1)

    def test_complete_candidate_audited_once_across_triggers(self):
        submitted=set();calls=[];task=Task({(1,2):10.,(2,1):20.})
        for _ in range(2):
            refine(ARMS[1],(1,2),((1,2),),10.,{(0,2):10.},task=task,bounds=None,
                window=Window(0,60,Tick()),offer=lambda r,w:calls.append(r) or False,
                features_factory=lambda:None,event={},submitted=submitted)
        self.assertEqual(len(calls),1)

    def test_eight_opportunities_and_nonrecursive_acceptance(self):
        tick=Tick();task=Task({(1,):3.,(2,):3.,(1,2):6.,(2,1):8.},tick)
        clock=SimpleNamespace(start=0.,deadline=60.,utc=dt.datetime.now(dt.timezone.utc),events=[dict(score=dict(net_benefit_U=6.))],rejected_late=0,elapsed=tick)
        clock.offer=lambda *_:False
        rec=SimpleNamespace(event=lambda *_:None,progress=lambda *_,**kw:None)
        hook=JointHook(ARMS[1],task,clock,rec,expected=(1,2),bounds=None,snapshot_consumption=lambda:{},serialize_heatmap=lambda x:x,now=tick)
        for i in range(10):hook.on_accept(((1,2),),6.,source_routes=((1,2),),removed=(),heatmap=None,iteration=i)
        self.assertEqual(hook.triggered,8);self.assertEqual(len(hook.events),8)
        self.assertEqual([e['ordinal'] for e in hook.events],list(range(1,9)))
        self.assertEqual(sum(e['invoked'] for e in hook.events),8)
        self.assertEqual(task.audits,1)
        tick.t=60.
        h=JointHook(ARMS[3],task,clock,rec,expected=(1,2),bounds=None,snapshot_consumption=lambda:{},serialize_heatmap=lambda x:x,now=tick)
        h.on_accept(((1,2),),6.,source_routes=(),removed=(),heatmap=None,iteration=1)
        self.assertEqual(h.triggered,1);self.assertFalse(h.events[0]['invoked'])
        class ReturnedC:
            triggered=0;events=[]
            def on_accept(self,routes,value,**kw):
                self.triggered+=1;self.events=[dict(status='COMPLETE')];return routes,value
        h=JointHook(ARMS[3],task,clock,rec,expected=(1,2),bounds=None,snapshot_consumption=lambda:{},serialize_heatmap=lambda x:x,now=tick,c_factory=lambda *a,**kw:ReturnedC())
        h.on_accept(((1,2),),6.,source_routes=(),removed=(),heatmap=None,iteration=1)
        self.assertEqual(h.events[0]['status'],'NO_INCREMENT_TIME');self.assertFalse(h.events[0]['invoked'])

    def test_actual_online_runner_uses_c_then_new_module_and_saves_failure(self):
        for fail in (False,True):
            tick=Tick();task=Task({(1,):4.,(2,):4.,(1,2):10.,(2,1):12.},tick)
            task.ins={'distance':features(2)['distance']};task.identity=lambda:{'artificial':True}
            task.initial=lambda:((1,),(2,))
            evaluate=task.evaluate
            def full(routes,*,audit=False):
                result=evaluate(routes,audit=audit)
                result['distance_km']=sum(task.ins['distance'][a][b] for r in routes for a,b in zip((0,)+tuple(r),tuple(r)+(0,)))
                return result
            task.evaluate=full;original_route=task.route
            def oracle(route):
                if fail and tuple(route)==(2,1):raise RuntimeError('synthetic interface protection')
                return original_route(route)
            task.route=oracle;finished=[];failed=[];closing=[];calls=[]
            class Clock:
                def __init__(self,task,seconds,sync=None):
                    self.task=task;self.seconds=seconds;self.start=0.;self.deadline=seconds;self.utc=dt.datetime.now(dt.timezone.utc)
                    self.events=[];self.rejected_late=0;self.failure=None
                def elapsed(self):return tick()-self.start
                def initialize(self):routes=self.task.initial();self.offer(routes,0);return routes
                def offer(self,routes,iteration):
                    score=self.task.evaluate(routes,audit=True)
                    if self.elapsed()>self.seconds:return False
                    if self.events and score['net_benefit_U']<=self.events[-1]['score']['net_benefit_U']+EPS:return False
                    self.events.append(dict(routes=[list(r) for r in routes],score=score,elapsed_s=self.elapsed(),iteration=iteration));return True
                def finish(self,method,iterations,**kw):
                    e=self.events[-1]
                    return dict(routes=e['routes'],final=e['score'],history=self.events,anytime={},iterations=iterations,failure=None)
            class Expired(Exception):pass
            def heatmap(*a):calls.append(1);tick.t=.1 if len(calls)==1 else 60.;return None
            def repair(*a,**kw):
                if tick()>=60:raise Expired()
                return ((1,2),)
            bindings=SimpleNamespace(require_search=lambda:None,clock_factory=Clock,rng_factory=lambda seed:None,
                sample_removed=lambda *_:(1,2),remove_customers=lambda *_:(),repair=repair,budget_errors=(Expired,),serialize_heatmap=lambda x:x)
            provider=SimpleNamespace(sync=lambda:None,heatmap=heatmap,arm='B')
            recorder=SimpleNamespace(event=lambda *_:None,progress=lambda *_,**kw:None,finish=finished.append,fail=lambda *a,**kw:failed.append(a))
            kwargs=dict(mode=ARMS[1],recorder=recorder,snapshot_consumption=lambda:{'synthetic':len(task.requests)},
                enter_closing=lambda:closing.append(1),seconds=60,seed=8300,bindings=bindings,now=tick,expected=(1,2),
                bounds=NecessaryBounds({1:1,2:1},{1:1,2:1},100,0,.8))
            if fail:
                with self.assertRaisesRegex(RuntimeError,'synthetic interface protection'):run_online_cell(lambda:task,provider,'maskco_base',**kwargs)
                self.assertEqual(len(failed),1);self.assertEqual(len(calls),1);self.assertFalse(finished)
            else:
                result=run_online_cell(lambda:task,provider,'maskco_base',**kwargs)
                self.assertEqual(result['routes'],[[2,1]]);self.assertEqual(result['split']['module'],ARMS[1])
                self.assertEqual(result['split']['triggered'],1);self.assertEqual(len(finished),1);self.assertEqual(len(closing),1)

if __name__=='__main__':unittest.main()
