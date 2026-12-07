import datetime as dt
import itertools,random,sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
PACKAGE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PACKAGE/'runtime'))
import block_core as core
import block_search as search
from rbs_budget import *


class Time:
    def __init__(self):self.t=0.
    def __call__(self):return self.t


class Distance:
    """Artificial interface scores, with no customer coordinates or instance file."""
    def __init__(self,advance=None):self.advance=advance
    def __getitem__(self,a):
        parent=self
        class Row:
            def __getitem__(self,b):
                if parent.advance:parent.advance()
                return 0. if a==b else float(((a+2)*(b+3))%13)
        return Row()


class Task:
    def __init__(self,values=None):self.values=values or {};self.calls=[];self.evaluations=[]
    def value(self,r):return self.values.get(tuple(r),float(len(r)))
    def route(self,r):
        self.calls.append(tuple(r));u=self.value(r)
        return NS(feasible=u is not None,net_benefit=u or 0.,reason='ARTIFICIAL')
    def evaluate(self,routes,*,audit=False):
        self.evaluations.append(audit)
        return dict(net_benefit_U=sum(self.value(r) for r in routes),independently_audited=audit)


def counters():
    return dict(sequence_lookups=0,sequence_cache_hits=0,strict_sequence_requests=0,
        pair_strict_requests=0,full_strict_requests=0,route_evaluation_s=0.,dag_s=0.,
        pair_cache_hits=0,pair_split_attempts=0,pair_split_completed=0,pair_records=[],
        scored_candidates=0,scoring_truncated=False)


def candidate(i,order=None):
    return dict(id=i,distance_rank=i,distance_score=10-i,order=order or (0,1,2),
        added=[(i,i+1)],removed=[],economic_score=None,score_status='UNKNOWN')


class AlgorithmTests(unittest.TestCase):
    def test_pool_matches_exhaustive_moves_and_full_adjacency_difference(self):
        blocks=((6,5),(4,),(3,),(2,),(1,),(7,));clock=Time();d=Distance()
        pool,total=core.candidate_pool(blocks,d,case_index=0,seed=8400,ordinal=1,window=core.Window(0,60,clock))
        original=tuple(range(6));ref={}
        def score(order):return sum(d[blocks[a][-1]][0]+d[0][blocks[b][0]]-d[blocks[a][-1]][blocks[b][0]] for a,b in zip(order,order[1:]))
        for i,j in itertools.product(range(6),repeat=2):
            order=list(original);v=order.pop(i);order.insert(j,v);order=tuple(order)
            if order!=original:ref[tuple(c for k in order for c in blocks[k])]=(score(order)-score(original),order)
        ranked=sorted(ref,key=lambda pi:(-ref[pi][0],pi))
        self.assertEqual(total,len(ref));self.assertEqual(len(pool),16)
        self.assertEqual({c['pi'] for c in pool if c['pool_source']=='TOP8'},set(ranked[:8]))
        self.assertEqual(sum(c['pool_source']=='SAMPLE8' for c in pool),8)
        self.assertEqual(len({c['pi'] for c in pool}),16)
        for c in pool:
            self.assertEqual((c['distance_score'],c['order']),ref[c['pi']])
            self.assertEqual(sorted(c['pi']),[1,2,3,4,5,6,7]);self.assertIn((6,5),[blocks[x] for x in c['order']])
            self.assertLessEqual(len(c['added'])+len(c['removed']),6)

    def test_pool_small_ties_nonpositive_no_fill_and_rng_isolation(self):
        class Zero:
            def __getitem__(self,a):return self
            def __float__(self):return 0.
        d=[[0.]*8 for _ in range(8)];before=random.getstate()
        for k,want in [(1,0),(2,1),(3,4),(5,16)]:
            blocks=tuple((i,) for i in range(1,k+1));kw=dict(case_index=3,seed=8401,ordinal=8,window=core.Window(0,60,Time()))
            first,total=core.candidate_pool(blocks,d,**kw);second,_=core.candidate_pool(blocks,d,**kw)
            self.assertEqual(first,second);self.assertEqual(len(first),want)
            self.assertTrue(all(c['distance_score']==0 for c in first))
            self.assertEqual([c['pi'] for c in first],sorted(c['pi'] for c in first))
        self.assertEqual(random.getstate(),before)

    def test_explicit_sequence_and_pair_subset_preserve_order(self):
        clock=Time();event=counters();task=Task({(4,3,2,1):100.});oracle=core.SequenceOracle(task,{},event)
        result=core.explicit_split(((4,3),(2,1)),oracle,window=core.Window(0,60,clock),bounds=None,stage='pair',event=event)
        self.assertEqual(result.routes,((4,3,2,1),));self.assertIn((4,3,2,1),task.calls)
        self.assertNotIn((2,1,4,3),task.calls);self.assertEqual(task.evaluations,[])
        self.assertEqual(set(x for r in result.routes for x in r),{1,2,3,4})

    def test_pair_original_partition_fallback_and_directed_cache(self):
        event=counters();task=Task({(1,2):100.,(3,4):100.});oracle=core.SequenceOracle(task,{},event);cache={};blocks=((1,2),(3,4))
        kw=dict(window=core.Window(0,60,Time()),bounds=None,event=event)
        self.assertGreaterEqual(core.pair_gain((0,1),blocks,oracle,cache,**kw),0)
        count=len(task.calls);core.pair_gain((0,1),blocks,oracle,cache,**kw);self.assertEqual(len(task.calls),count)
        core.pair_gain((1,0),blocks,oracle,cache,**kw);self.assertEqual(set(cache),{(0,1),(1,0)})
        self.assertEqual(event['pair_split_attempts'],2);self.assertEqual(event['pair_cache_hits'],1)

    def test_economic_order_known_positive_nonpositive_and_unknown(self):
        pool=[candidate(i) for i in range(4)];clock=Time();event=counters()
        def gain(edge,*a,**kw):
            if edge[0]==3:clock.t=.151
            return {0:-2.,1:0.,2:3.,3:100.}[edge[0]]
        with patch.object(core,'local_rng',return_value=NS(sample=lambda a,n:[2,0,3,1])),patch.object(core,'pair_gain',side_effect=gain):
            order=core.economic_order(pool,(),None,case_index=0,seed=8400,ordinal=1,window=core.Window(0,60,clock),bounds=None,event=event)
        self.assertEqual([c['id'] for c in order],[2,0,1,3]);self.assertEqual(event['scored_candidates'],2)
        self.assertEqual(pool[0]['economic_score'],-2.);self.assertIsNone(pool[3]['economic_score']);self.assertIsNone(pool[1]['economic_score'])
        self.assertEqual(event['fallback_candidates'],3);self.assertTrue(event['scoring_truncated'])

    def test_partial_economic_sum_never_becomes_score(self):
        c=candidate(0);c['added']=[(0,1),(1,2)];clock=Time();event=counters();seen=[]
        def gain(edge,*a,**kw):
            seen.append(edge)
            if len(seen)==2:clock.t=.2
            return 100.
        with patch.object(core,'pair_gain',side_effect=gain):
            order=core.economic_order([c],(),None,case_index=0,seed=8400,ordinal=1,window=core.Window(0,60,clock),bounds=None,event=event)
        self.assertIsNone(c['economic_score']);self.assertEqual(c['score_status'],'UNKNOWN');self.assertEqual(order,[c])

    def test_expired_scoring_skips_pairs_without_wait_or_new_time_origin(self):
        clock=Time();clock.t=.16;pool=[candidate(0)];event=counters()
        with patch.object(core,'pair_gain',side_effect=AssertionError('late pair start')):
            order=core.economic_order(pool,(),None,case_index=0,seed=8400,ordinal=1,window=core.Window(0,60,clock),bounds=None,event=event)
        self.assertEqual(order,pool);self.assertEqual(clock.t,.16);self.assertEqual(event['scored_candidates'],0)

    def test_incomplete_pool_is_discarded_for_both_arms(self):
        for arm in ARMS[1:3]:
            clock=Time();event={};routes=((1,),(2,),(3,))
            def advance():clock.t+=.3
            returned,value=core.refine(arm,(1,2,3),routes,3.,[],task=Task(),bounds=None,
                window=core.Window(0,60,clock),case_index=0,seed=8400,ordinal=1,distance_factory=lambda:Distance(advance),
                offer=lambda *a:self.fail('partial pool submitted'),event=event)
            self.assertEqual(returned,routes);self.assertEqual(value,3.);self.assertFalse(event['pool_complete']);self.assertEqual(event['pool'],[])

    def test_pool_finishing_after_score_deadline_uses_distance_fallback(self):
        timer=Time();event={};routes=((1,),(2,),(3,));seen=[]
        pool=[candidate(0,(1,0,2)),candidate(1,(0,2,1))]
        def generate(*a,**kw):timer.t=.16;return pool,4
        def split(blocks,*a,**kw):
            seen.append((blocks,kw['window'].deadline));return NS(routes=blocks,value=3.,cuts=(1,2,3))
        with patch.object(core,'candidate_pool',side_effect=generate),patch.object(core,'explicit_split',side_effect=split),\
             patch.object(core,'pair_gain',side_effect=AssertionError('late scoring started')):
            result=core.refine(ARMS[2],(1,2,3),routes,3.,[],task=Task(),bounds=None,window=core.Window(0,60,timer),
                case_index=0,seed=8400,ordinal=1,distance_factory=Distance,offer=lambda *a:False,event=event)
        self.assertEqual(result,(routes,3.));self.assertEqual([x[1] for x in seen],[.5,.5])
        self.assertEqual(event['traversed_ids'],[0,1]);self.assertEqual(event['scored_candidates'],0)
        self.assertEqual(timer.t,.16)

    def test_atomic_scoring_overrun_keeps_consumption_and_unknown(self):
        clock=Time();event=counters();task=Task()
        def route(r):task.calls.append(tuple(r));clock.t=.151;return NS(feasible=True,net_benefit=1.)
        task.route=route;oracle=core.SequenceOracle(task,{},event);pool=[candidate(0)]
        core.economic_order(pool,((1,),(2,)),oracle,case_index=0,seed=8400,ordinal=1,window=core.Window(0,60,clock),bounds=None,event=event)
        self.assertEqual(event['strict_sequence_requests'],1);self.assertEqual(len(task.calls),1)
        self.assertIsNone(pool[0]['economic_score']);self.assertGreater(clock.t,.15)

    def test_prior_accepted_solution_survives_final_split_truncation(self):
        clock=Time();event={};routes=((1,),(2,),(3,));pool=[candidate(0,(1,0,2)),candidate(1,(0,2,1))];calls=[]
        def split(blocks,*a,**kw):
            calls.append(blocks)
            if len(calls)==2:clock.t=.51;raise core.LocalDeadline()
            return NS(routes=blocks,value=10.,cuts=(1,2,3))
        task=Task();task.evaluate=lambda *a,**kw:dict(net_benefit_U=10.)
        with patch.object(core,'candidate_pool',return_value=(pool,4)),patch.object(core,'explicit_split',side_effect=split):
            returned,value=core.refine(ARMS[1],(1,2,3),routes,3.,[],task=task,bounds=None,window=core.Window(0,60,clock),
                case_index=0,seed=8400,ordinal=1,distance_factory=Distance,offer=lambda *a:True,event=event)
        self.assertEqual(returned,((2,),(1,),(3,)));self.assertEqual(value,10.);self.assertEqual(event['accepted'],1)
        self.assertEqual(event['submissions'],1);self.assertTrue(event['truncated'])

    def test_local_audit_overrun_never_writes_history(self):
        clocktime=Time();clock=NS(start=0.,deadline=60.,utc=dt.datetime.now(dt.timezone.utc),events=[dict(score=dict(net_benefit_U=0.))],rejected_late=0)
        def evaluate(*a,**kw):self.assertTrue(kw['audit']);clocktime.t=.501;return dict(net_benefit_U=10.)
        self.assertFalse(core.bounded_offer(clock,NS(evaluate=evaluate),((1,),),1,core.Window(0,60,clocktime)))
        self.assertEqual(len(clock.events),1);self.assertEqual(clock.rejected_late,1)

    def test_request_and_audit_errors_propagate(self):
        event={}
        with patch.object(core,'candidate_pool',side_effect=RuntimeError('request protection')):
            with self.assertRaisesRegex(RuntimeError,'request protection'):
                core.refine(ARMS[2],(1,2),((1,),(2,)),2.,[],task=Task(),bounds=None,window=core.Window(0,60,Time()),
                    case_index=0,seed=8400,ordinal=1,distance_factory=Distance,offer=lambda *a:True,event=event)
        self.assertEqual(event['status'],'FAILED')
        clock=NS(start=0.,deadline=60.,events=[],rejected_late=0)
        with self.assertRaisesRegex(AssertionError,'independent mismatch'):
            core.bounded_offer(clock,NS(evaluate=lambda *a,**k:(_ for _ in ()).throw(AssertionError('independent mismatch'))),((1,),),1,core.Window(0,60,Time()))

    def test_eight_unique_opportunities_no_ninth_or_recursive_call(self):
        timer=Time();clock=NS(start=0.,deadline=60.,events=[]);calls=[]
        class C:
            def __init__(self,*a,**kw):self.triggered=0;self.events=[]
            def on_accept(self,routes,value,**kw):
                if self.triggered<8:
                    self.triggered+=1;timer.t+=.01;self.events.append(dict(status='COMPLETE',permutation=(1,2),work=dict(records=[])))
                return routes,value
        recorder=NS(event=lambda *a:None,progress=lambda *a,**kw:None)
        hook=search.BlockHook(ARMS[2],object(),clock,recorder,expected=(1,2),bounds=None,case_index=0,seed=8400,
            snapshot_consumption=lambda:{},serialize_heatmap=lambda x:x,now=timer,c_factory=C)
        def refine(*args,**kw):calls.append((kw['ordinal'],kw['window'].start));timer.t+=.02;return ((1,),(2,)),99.
        with patch.object(search,'refine',side_effect=refine):
            for i in range(10):hook.on_accept(((1,),(2,)),2.,iteration=i)
        self.assertEqual([x[0] for x in calls],list(range(1,9)));self.assertEqual(len(hook.events),8)
        self.assertAlmostEqual(calls[0][1],.01);self.assertEqual(hook.events[0]['local_deadline_s'],.51)

    def test_actual_online_origin_precedes_task_construction(self):
        timer=Time();saved={};task=Task();task.ins=dict(distance=[[0.]*3 for _ in range(3)]);task.identity=lambda:{}
        class Clock:
            def __init__(self,task,seconds,sync=None):self.start=timer();self.deadline=self.start+seconds;self.events=[];self.rejected_late=0
            def elapsed(self):return timer()-self.start
            def initialize(self):saved['initial_elapsed']=self.elapsed();return ((1,),(2,))
            def finish(self,*a,**kw):
                saved['origin']=self.start
                return dict(routes=((1,),(2,)),final=dict(distance_km=0.),history=[],anytime={})
        def factory():timer.t+=2;return task
        def sync():timer.t=5.
        bindings=NS(require_search=lambda:None,clock_factory=Clock,rng_factory=lambda x:None,serialize_heatmap=lambda x:x,budget_errors=())
        recorder=NS(progress=lambda *a,**kw:None,finish=lambda *a:None,fail=lambda *a,**kw:None)
        search.run_online_cell(factory,NS(sync=sync,arm='B'),'maskco_base',mode=ARMS[1],case_index=0,seed=8400,
            recorder=recorder,snapshot_consumption=lambda:{},enter_closing=lambda:None,bindings=bindings,
            iterations=0,now=timer,expected=(1,2),bounds=object())
        self.assertEqual(saved,dict(initial_elapsed=2.,origin=5.))

    def test_integer_request_and_time_reserves(self):
        from canonical_split_plan import TIME_LIMITS
        import dispatch
        self.assertEqual(CELL[ARMS[1]]['core_strict'],15672000)
        self.assertEqual(CELL[ARMS[2]]['core_strict'],19551200)
        self.assertEqual(CELL[ARMS[2]]['independent'],20800)
        self.assertEqual(STATE_LIMIT[ARMS[2]],328)
        self.assertEqual(GLOBAL['core_strict'],76*sum(CELL[a]['core_strict'] for a in ARMS))
        for key in ('prep_strict','core_strict','post_closing_strict','independent','forward_attempts'):
            self.assertEqual(GLOBAL[key],sum(s.get(key,0) for s in STAGES.values()))
        self.assertEqual(sum(TIME_LIMITS[k] for k in ('preparation','transport_load','online_nominal','cell_outer_additional','remote_audit','local_recovery_report','shared')),36000)
        timer=Time();activity=dispatch.Activity(123.,now=timer);timer.t=10.
        self.assertEqual(activity.remaining(),36000-133.)
        with self.assertRaises(TimeoutError):activity.require(36000)


if __name__=='__main__':unittest.main()
