"""Arithmetic, candidate indexing and request limits without customer data."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import economic_shortlist_phaseA as m


class EconomicShortlist(unittest.TestCase):
    def test_equal_priorities_use_route_position_order(self):
        entries=[(2,1,0,0),(0,2,0,0),(0,0,0,0),(1,0,0,0)]
        self.assertEqual(m.rank(entries,[1,1,1,1]),[2,1,3,0])

    def test_capacity_and_depot_position_indices(self):
        entries,before=m.candidate_index(((1,2),(3,)),{1:9000,2:9000,3:500,4:2001},4)
        self.assertEqual(before,5);self.assertEqual(entries,[(1,0,0,3),(1,1,3,0)])

    def test_capacity_equal_limit_is_kept(self):
        entries,_=m.candidate_index(((1,),),{1:18000,2:2000},2)
        self.assertEqual(len(entries),2)

    def test_wait_absorption_and_unfiltered_bad_approximate_window(self):
        base=SimpleNamespace(departure=0,returned=12,stops=[dict(completion=10)])
        rows={1:{3:3,4:10,6:0},2:{3:5,4:0,5:-1,6:0}}
        distance={0:{1:2,2:1},1:{0:2,2:1},2:{0:1,1:1}}
        value=m.propagate_fixed_departure((1,),2,0,base,rows,distance,1,1,.01,2,1)
        self.assertAlmostEqual(value,4.95)
        self.assertEqual(m.rank([(0,0,0,1)],[value]),[0])

    def test_suffix_delay_is_mass_weighted(self):
        base=SimpleNamespace(departure=0,returned=4,stops=[dict(completion=2)])
        rows={1:{3:10,4:0,6:0},2:{3:5,4:0,6:2}}
        distance={0:{1:2,2:1},1:{0:2,2:1},2:{0:1,1:1}}
        value=m.propagate_fixed_departure((1,),2,0,base,rows,distance,1,1,.01,2,1)
        self.assertAlmostEqual(value,5*(1-.01*3)-.01*10*2-2*2)

    def test_nonfinite_rank_stops(self):
        with self.assertRaises(ValueError):m.rank([(0,0,0,1)],[float('nan')])

    def test_forward_and_route_request_caps(self):
        limits=m.Limits(now=lambda:0.)
        for _ in range(16):limits.request('forwards')
        with self.assertRaises(RuntimeError):limits.request('forwards')
        limits.count['route_requests']=70000
        with self.assertRaises(RuntimeError):limits.request('route_requests')
        self.assertEqual(limits.count['forwards'],16)

    def test_process_deadline(self):
        now=[0.];limits=m.Limits(now=lambda:now[0]);now[0]=1800.;limits.check();now[0]=1800.001
        with self.assertRaises(TimeoutError):limits.request('positions')

    def test_singleton_dominance_and_missed_existing_action(self):
        positions=[dict(feasible=True,delta_U=float(i),reason='ok') for i in range(10)]
        orders={a:list(range(10)) for a in m.ARMS}
        rows=m.action_metrics(positions,dict(feasible=True,delta_U=8),orders)
        self.assertTrue(all(r['singleton_missed_existing'] for r in rows))
        self.assertTrue(all(r['action_regret_U']==1 for r in rows))

    def test_missing_existing_positions_are_not_zero_filled(self):
        positions=[dict(feasible=False,delta_U=None,reason='quality')]
        rows=m.action_metrics(positions,dict(feasible=True,delta_U=4),{a:[0] for a in m.ARMS})
        self.assertTrue(all(r['best_covered'] is None and r['existing_regret_U'] is None for r in rows))
        self.assertTrue(all(r['existing_status']=='NO_FEASIBLE_EXISTING' for r in rows))


if __name__=='__main__':unittest.main()
