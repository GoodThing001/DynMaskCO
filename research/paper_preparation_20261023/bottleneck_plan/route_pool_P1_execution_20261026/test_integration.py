"""Data-free checks for the route-pool worker's new accounting and audit gate."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import ast
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import psutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'payload/source'))
from runtime import Ledger,aggregate,read
from incumbent_adapter import inspect_adoption_log
from returned_endpoint_gate import require_consistent_return


class Integration(unittest.TestCase):
    def test_01_separate_request_and_state_quotas(self):
        ledger=Ledger();ledger.take('strict',800)
        with self.assertRaises(RuntimeError):ledger.take('strict')
        self.assertEqual(ledger.count['independent'],0)
        ledger.take('independent',800);ledger.take('states_started',8)
        with self.assertRaises(RuntimeError):ledger.take('states_started')
        self.assertEqual(ledger.count['strict']+ledger.count['independent'],1600)

    def test_02_deadline_before_request(self):
        now=[0.];ledger=Ledger(now=lambda:now[0]);ledger.begin('solve_raw_return',10)
        now[0]=10.
        with self.assertRaises(TimeoutError):ledger.take('strict')
        self.assertEqual(ledger.count['strict'],0)

    def test_03_incomplete_never_claims_primary(self):
        result=aggregate([],list(range(8)))
        self.assertEqual(result['status'],'NOT_COMPLETE')
        self.assertIsNone(result['primary_mean_R30_minus_B60_U'])

    def test_04_case_mean_and_all_thresholds(self):
        ids=[];rows=[]
        for case,gain in zip(('r101','r201','rc101','rc201'),(2.,2.,2.,-1.)):
            for seed in (1006,1007):
                ident=case+str(seed);ids.append(ident)
                rows.append(dict(id=ident,case=case,R30_minus_B60_U=gain,R30_minus_B30_U=0.))
        result=aggregate(rows,ids)
        self.assertEqual(result['primary_mean_R30_minus_B60_U'],1.25)
        self.assertEqual(result['decision'],'ELIGIBLE_TO_REQUEST_P2_ONLY')
        rows[0]['R30_minus_B30_U']=-.01
        self.assertEqual(aggregate(rows,ids)['decision'],'STOP_FIXED_30S_ROUTE_POOL_RULE')

    def test_05_actual_gate_persists_rejection(self):
        log='MIP start solution is feasible, objective value is 4\nSolving report\n Primal bound 4\n'
        adoption=inspect_adoption_log(log,4.)
        self.assertTrue(adoption['native_start_messages'][0]['objective_matches_1e_7'])
        with tempfile.TemporaryDirectory(dir=HERE) as temp:
            path=Path(temp)
            with self.assertRaises(RuntimeError):require_consistent_return(path,[4.],[0.],4.,True,True,4.,log)
            record=read(path/'returned_consistency.json')
            self.assertFalse(record['replacement_performed'])
            self.assertFalse(record['qualified_for_business_audit'])

    def test_06_actual_worker_gate_order_and_single_run_site(self):
        tree=ast.parse((HERE/'payload/source/pool_worker.py').read_text(encoding='utf-8'))
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)]
        def names(name):return sorted(n.lineno for n in calls if isinstance(n.func,ast.Name) and n.func.id==name)
        self.assertLess(names('require_consistent_return')[0],names('audit_endpoint')[0])
        self.assertLess(names('decode_selection')[0],names('audit_endpoint')[0])
        runs=[n for n in calls if isinstance(n.func,ast.Attribute) and n.func.attr=='run']
        self.assertEqual(len(runs),1)
        raw=[n.lineno for n in calls if isinstance(n.func,ast.Name) and n.func.id=='save' and
             n.args and isinstance(n.args[0],ast.BinOp) and isinstance(n.args[0].right,ast.Constant) and n.args[0].right.value=='returned_vector.json']
        self.assertLess(raw[0],names('require_consistent_return')[0])
        audit_tree=ast.parse((HERE/'payload/source/runtime.py').read_text(encoding='utf-8'))
        audit=next(n for n in audit_tree.body if isinstance(n,ast.FunctionDef) and n.name=='audit_endpoint')
        self.assertNotIn('structural_membership',ast.unparse(audit))
        self.assertIn('exact_cover(routes, 100)',ast.unparse(audit))


if __name__=='__main__':
    process=psutil.Process();process.cpu_affinity([process.cpu_affinity()[0]])
    start=time.perf_counter();suite=unittest.defaultTestLoader.loadTestsFromTestCase(Integration)
    with (HERE/'integration_tests.log').open('x',encoding='utf-8') as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        errors=len(result.errors),failures=len(result.failures),elapsed_s=time.perf_counter()-start,
        affinity=process.cpu_affinity(),GPU=False,original_instance_reads=0,native_loads=0,solver_calls=0,route_evaluations=0)
    (HERE/'integration_tests.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record));raise SystemExit(0 if result.wasSuccessful() else 1)
