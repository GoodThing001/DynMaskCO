"""Explicit data-free destroy, budget and startup contracts (12 cases)."""
import os
import sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[1]/'static_profit')]
import json
import math
import subprocess
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import numpy as np
from economic_destroy_selection import allocate,distribution,anchor_from_u,related,RemovalRNG,Quota,numpy_removal_interface
from action_calibration_search import Meter
from economic_destroy_worker import progress_recorder

class Contracts(unittest.TestCase):
    def test_01_internal_and_depot_conservation(self):
        nodes={1:(0,0,0,2),2:(0,0,0,3)}
        distance={0:{1:2},1:{2:6},2:{0:4}}
        score=NS(feasible=True,route=(1,2),stops=({'customer':1,'quality':.9},{'customer':2,'quality':.8}),
            quality_loss_value=8.,refrigeration_cost=5.,distance=12.)
        pieces=allocate((1,2),score,nodes,distance,10.,2.)
        np.testing.assert_allclose(pieces[1],[2.,10.,2.],rtol=0,atol=1e-12)
        np.testing.assert_allclose(pieces[2],[6.,14.,3.],rtol=0,atol=1e-12)
        self.assertAlmostEqual(math.fsum(map(math.fsum,pieces.values())),37.)
    def test_02_singleton_two_depot_arcs(self):
        score=NS(feasible=True,route=(7,),stops=({'customer':7,'quality':.75},),quality_loss_value=5.,refrigeration_cost=3.,distance=9.)
        self.assertEqual(allocate((7,),score,{7:(0,0,0,2)},{0:{7:4},7:{0:5}},10.,2.)[7],[5.,18.,3.])
    def test_03_invalid_current_fields_stop(self):
        with self.assertRaises(ValueError):distribution(np.zeros(100))
        with self.assertRaises(ValueError):distribution(np.full(100,np.nan))
        score=NS(feasible=False,route=(7,))
        with self.assertRaises(ValueError):allocate((7,),score,None,None,None,None)
    def test_04_fixed_half_mixture(self):
        p=distribution(np.arange(1,101,dtype=float))
        np.testing.assert_array_equal(p,.005+.5*np.arange(1,101)/5050)
        self.assertAlmostEqual(sum(p),1.)
        self.assertTrue((p>=.005).all())
    def test_05_unique_related_and_stable_tie(self):
        # Index-only equal distance lookup, without coordinates or client instances.
        row={i:1 for i in range(1,101)}
        self.assertEqual(related(5,{5:row}),(5,1,2,3,4,6,7,8,9,10))
    def test_06_shared_u_not_shared_mask(self):
        a=np.random.default_rng(1006);b=np.random.default_rng(1006)
        p=distribution(np.arange(1,101,dtype=float))
        differences=0
        for _ in range(16):
            u,v=a.random(),b.random();self.assertEqual(u,v)
            differences+=anchor_from_u(np.full(100,.01),u)!=anchor_from_u(p,v)
        self.assertGreater(differences,0)
        self.assertEqual(anchor_from_u(p,np.nextafter(1.,0.)),100)
    def adapter(self,emit=lambda row:None):
        quota=Quota();quota.forward();quota.begin_cell('fixture')
        holder={'clock':NS(deadline=math.inf,elapsed=lambda:0.)}
        adapter=RemovalRNG(1006,'U',None,holder,quota,Meter(),emit,'fixed32')
        return adapter,holder
    def test_07_original_U_choice_prefix(self):
        adapter,_=self.adapter();original=np.random.default_rng(1006)
        namespace=numpy_removal_interface(adapter)
        for _ in range(16):
            np.testing.assert_array_equal(namespace.random.default_rng(1006).choice(np.arange(1,101),size=10,replace=False),
                original.choice(np.arange(1,101),size=10,replace=False))
        self.assertEqual(sum(r['selection_requests'] for r in adapter.records),0)
    def test_08_scope_before_instance_read(self):
        import profit_core
        from experiment_scope import Scope,restricted_scope,ScopeViolation
        policy=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='fixture',
            allowed=[dict(fold=0,role='train',case='r101')],operations=['search'],artifacts=[])
        with restricted_scope(Scope.from_dict(policy)),patch.object(profit_core,'load_original',side_effect=AssertionError('data read')) as load:
            with self.assertRaises(ScopeViolation):profit_core.ProfitTask('c101',fold=0,role='validation')
            load.assert_not_called()
    def test_09_pool_conservation_and_oneway_closing(self):
        q=Quota();q.forward();q.begin_cell('fixture');q.route(q.CELL-q.CELL_CLOSE)
        with self.assertRaises(RuntimeError):q.route()
        q.begin_closing();q.route(200)
        self.assertEqual(q.cell_requests,4000000)
        with self.assertRaises(RuntimeError):q.require_core()
        self.assertEqual(q.total,q.core+q.closing+q.post_requests)
        self.assertEqual((q.ONLINE,q.CLOSE,q.TOTAL,q.POST),(130000000,9600,132000000,1600000))
    def test_10_cutoff_record_before_no_candidate(self):
        from profit_search import BudgetExpired
        holder={}
        def late(row):holder['value']['clock'].deadline=0.
        adapter,state=self.adapter(late);holder['value']=state
        with self.assertRaises(BudgetExpired):adapter.choice(np.arange(1,101),size=10,replace=False)
        self.assertEqual(len(adapter.records),1)
        self.assertEqual(adapter.quota.forwards,1)
    def test_11_real_logger_child_environment(self):
        with tempfile.TemporaryDirectory(dir=Path(os.environ['ECONOMIC_DESTROY_TEST_SCRATCH'])) as directory:
            out=Path(directory);progress_recorder(out,time.perf_counter())('selection',selection_s=.125)
            row=json.loads((out/'progress.jsonl').read_text());self.assertIn('elapsed_s',row);self.assertEqual(row['selection_s'],.125)
            code='import os,json;print(json.dumps({k:os.environ.get(k) for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","JAX_PLATFORMS","CUDA_VISIBLE_DEVICES")}))'
            result=subprocess.run([sys.executable,'-B','-c',code],capture_output=True,text=True,check=True,timeout=15)
            env=json.loads(result.stdout)
            for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):self.assertEqual(env[k],'1')
            self.assertEqual(env['JAX_PLATFORMS'],'cpu')
            self.assertEqual(env['CUDA_VISIBLE_DEVICES'],'-1')
            # The child inherits an explicit disabled CUDA device and CPU-only JAX platform.
    def test_12_original_repair_and_request_envelope(self):
        import inspect
        import profit_search,timed_search,economic_destroy_worker
        self.assertIs(timed_search.repair,profit_search.repair)
        source=inspect.getsource(economic_destroy_worker.solve)
        self.assertIn('routes = original_repair(*args, **kwargs)',source)
        self.assertIn("index_class(search.InsertionIndex, 'B', None, meter)",source)
        self.assertNotIn('SourceReuse',source)
        self.assertEqual(sum(range(1,11))*(8*2+1)+5*100,1435)
        self.assertEqual(79999*1535+48*20600+48*200+100+100,123797065)
        self.assertLess(123797065,130000000-9600)

if __name__=='__main__':unittest.main(verbosity=2)
