"""Abstract score-table tests; no physical customer instance or model is loaded."""
from collections import Counter
import copy
import itertools
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import economic_swap_star as star
from action_calibration_search import Meter,audited_offer
from contextual_removal_worker import jsonl
from timed_search import SearchClock


class TableTask:
    def __init__(self,values,customers=(1,2,3,4)):
        self.values=values;self.customers=customers;self.calls=[];self.evaluations=0
        self.ins=dict(nodes=[[0,0,0,0]]+[[i,0,0,100] for i in range(1,8)],distance=np.zeros((8,8)))
    def route(self,r):
        r=tuple(r);self.calls.append(r)
        return SimpleNamespace(feasible=r in self.values,net_benefit=self.values.get(r,0))
    def evaluate(self,routes,*,audit=False):
        self.evaluations+=1
        if sorted(u for r in routes for u in r)!=list(self.customers):raise ValueError('abstract coverage')
        return dict(net_benefit_U=sum(self.route(r).net_benefit for r in routes),independently_audited=audit)


class Check(unittest.TestCase):
    def setUp(self):
        self.source=((1,2),(3,4));self.pair=(1,3,0,1)
        self.task=TableTask({(3,2):7,(2,3):9,(1,4):5,(4,1):5})
        self.root=Path(os.environ['SWAP_TEST_SCRATCH']);self.root.mkdir(parents=True,exist_ok=True)

    def test_01_capacity_and_different_routes(self):
        demands=[0,16000,3000,5000,1000]
        support,counts=star.pair_support(self.source,demands)
        self.assertIn((1,3,0,1),support);self.assertNotIn((2,3,0,1),support)
        self.assertTrue(all(u<v and a!=b for u,v,a,b in support))
        self.assertEqual(counts['capacity_excluded_pairs'],2)
        empty,_=star.pair_support(((1,2,3),),[0,1,1,1]);self.assertEqual(empty,[])

    def test_02_exhaustive_independent_optimum_and_coverage(self):
        counts=Counter();result=star.evaluate_pair(self.task,self.source,self.pair,lambda:None,counts)
        candidates=[((3,2),(1,4)),((3,2),(4,1)),((2,3),(1,4)),((2,3),(4,1))]
        values=[sum(self.task.values[r] for r in candidate) for candidate in candidates]
        self.assertEqual(result['score']['net_benefit_U'],max(values))
        self.assertEqual(result['positions'],(1,0));self.assertTrue(result['free_reinsertion'])
        self.assertEqual(sorted(u for r in result['routes'] for u in r),[1,2,3,4])
        self.assertEqual(self.task.evaluations,1);self.assertEqual(counts['swap_position_requests'],4)

    def test_03_all_positions_including_boundary(self):
        source=((1,2,5,6,7),(3,4));A0=(2,5,6,7)
        values={star.inserted(A0,3,p):float(p) for p in range(5)}
        values.update({(1,4):1,(4,1):0});task=TableTask(values,(1,2,3,4,5,6,7));counts=Counter()
        row=star.evaluate_pair(task,source,self.pair,lambda:None,counts)
        self.assertEqual(row['positions'][0],4);self.assertEqual(counts['swap_position_requests'],7)

    def test_04_singletons_and_vehicle_labels(self):
        task=TableTask({(1,):1,(2,):2},(1,2));counts=Counter()
        row=star.evaluate_pair(task,((1,),(2,)),(1,2,0,1),lambda:None,counts)
        self.assertEqual(row['status'],'VEHICLE_LABEL_EQUIVALENT');self.assertEqual(task.evaluations,0)
        self.assertEqual(star.route_sum((),np.ones((3,3))),0)

    def test_05_ties_earliest_and_no_feasible_direction(self):
        self.task.values[(3,2)]=9;counts=Counter()
        row=star.evaluate_pair(self.task,self.source,self.pair,lambda:None,counts)
        self.assertEqual(row['positions'],(0,0))
        task=TableTask({(3,2):1});counts=Counter()
        row=star.evaluate_pair(task,self.source,self.pair,lambda:None,counts)
        self.assertEqual(row['status'],'INFEASIBLE');self.assertIsNone(row['score'])
        self.assertEqual(counts['swap_position_requests'],4);self.assertEqual(task.evaluations,0)

    def test_06_trigger_only_completed_unaccepted_B(self):
        c=star.SwapController('G',8,None,Meter())
        for _ in range(31):self.assertFalse(c.after_base(self.source,False,True))
        self.assertFalse(c.after_base(self.source,False,False));self.assertEqual(c.unaccepted,31)
        self.assertTrue(c.after_base(self.source,False,True))
        self.assertFalse(c.after_base(self.source,True,True));self.assertEqual(c.unaccepted,0)

    def test_07_same_support_sort_ties_and_no_true_U_for_ranking(self):
        queues=[]
        for arm in ('G','D','Q'):
            c=star.SwapController(arm,8,np.random.default_rng(91),Meter());c.invalidate(self.source)
            c.build(self.task,np.zeros((8,8)),lambda:None);queues.append(c.queue)
        self.assertEqual(set(queues[0]),set(queues[1]));self.assertEqual(set(queues[0]),set(queues[2]))
        self.assertEqual(queues[0],sorted(queues[0]));self.assertEqual(self.task.calls,[])
        matrix=np.arange(64,dtype=float).reshape(8,8)
        expected=max(star.route_sum(r,matrix) for r in ((3,2),(2,3)))+max(star.route_sum(r,matrix) for r in ((1,4),(4,1)))-sum(star.route_sum(r,matrix) for r in self.source)
        self.assertEqual(star.priority(self.source,self.pair,matrix,True),expected)

    def test_08_cursor_source_invalidation_and_exhaustion(self):
        meter=Meter();path=self.root/'queue.jsonl'
        c=star.SwapController('G',1,None,meter,lambda row:jsonl(path,row))
        c.block(self.task,self.source,100,np.zeros((8,8)),1e100,lambda r:False,check=lambda:None)
        self.assertEqual(c.cursor,1)
        c.block(self.task,self.source,100,None,1e100,lambda r:False,check=lambda:None)
        self.assertEqual(c.cursor,2);self.assertEqual(meter.count['swap_queue_builds'],1)
        c.limit=8;c.block(self.task,self.source,100,None,1e100,lambda r:False,check=lambda:None)
        for _ in range(64):self.assertFalse(c.after_base(self.source,False,True))
        self.assertEqual(meter.count['swap_queue_builds'],1)
        c.invalidate(tuple(reversed(self.source)));self.assertIsNone(c.queue);self.assertEqual(c.cursor,0)

    def test_09_Q_stream_isolation(self):
        removed=np.random.default_rng(4700);control=np.random.default_rng(4700)
        branch=np.random.default_rng(14700);c=star.SwapController('Q',1,branch,Meter())
        c.block(self.task,self.source,100,None,1e100,lambda r:False,check=lambda:None)
        state=copy.deepcopy(branch.bit_generator.state)
        c.block(self.task,self.source,100,None,1e100,lambda r:False,check=lambda:None)
        self.assertEqual(state,branch.bit_generator.state)
        np.testing.assert_array_equal(removed.choice(100,10,False),control.choice(100,10,False))

    def test_10_first_audited_accept_ends_block(self):
        meter=Meter();c=star.SwapController('G',8,None,meter)
        routes,score,accepted=c.block(self.task,self.source,-100,np.zeros((8,8)),1e100,lambda r:True,check=lambda:None)
        self.assertTrue(accepted);self.assertEqual(meter.count['swap_visited_pairs'],1)
        self.assertEqual(meter.count['swap_accepted'],1);self.assertEqual(c.unaccepted,0)

    def test_11_deadline_and_actual_audit_logger(self):
        meter=Meter();path=self.root/'deadline.jsonl';c=star.SwapController('G',8,None,meter,lambda row:jsonl(path,row))
        def expired():raise star.BudgetExpired()
        with self.assertRaises(star.BudgetExpired):c.block(self.task,self.source,100,None,1,lambda r:True,check=expired)
        self.assertEqual(self.task.calls,[]);self.assertIsNone(json.loads(path.read_text().splitlines()[-1])['score'])
        now=[0.];clock=SearchClock(self.task,60,now=lambda:now[0]);log=self.root/'audit.jsonl'
        def emit(row):jsonl(log,row);now[0]=61.
        self.assertFalse(audited_offer(clock,((2,3),(1,4)),0,emit));self.assertEqual(clock.events,[])
        self.assertTrue(json.loads(log.read_text())['score']['independently_audited'])

    def test_12_zero_joint_calls_original_B_without_RNG_draw(self):
        rng=np.random.default_rng(4700);before=copy.deepcopy(rng.bit_generator.state)
        with patch.object(star,'repair',return_value=self.source) as original:
            result=star.base_rebuild(self.task,((2,),(4,)),(1,3),None,90,removed_rng=rng)
        self.assertEqual(result,self.source);self.assertEqual(before,rng.bit_generator.state)
        self.assertEqual(original.call_args.kwargs['topk'],8);self.assertFalse(original.call_args.kwargs['fallback'])
        self.assertTrue(original.call_args.kwargs['regret']);self.assertEqual(original.call_args.kwargs['implementation'],'vectorized')


if __name__=='__main__':unittest.main(failfast=True)
