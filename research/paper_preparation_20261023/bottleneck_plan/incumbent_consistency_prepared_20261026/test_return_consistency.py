"""Explicit no-solve tests of audit admission, including archived p06 evidence."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'

import json
from pathlib import Path
import time
import unittest
from return_consistency import check_returned_incumbent

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
RESULTS=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026'


def saved_case(ident):
    import numpy as np
    old=RESULTS/'p05_5090/download/outputs/contexts'/ident
    case=RESULTS/'p06_5090/download/outputs/contexts'/ident
    with np.load(old/'model_arrays.npz',allow_pickle=False) as saved:cost=saved['c']
    with np.load(case/'returned_endpoint.npz',allow_pickle=False) as saved:vector=saved['x']
    info=json.loads((case/'solver_result.json').read_text())
    start=json.loads((case/'start_submission.json').read_text())
    log=(case/'native_highs.log').read_text()
    return cost,vector,info,start,log


class ReturnChecks(unittest.TestCase):
    def simple(self, vector=8., info=8., bound=8., B=10., valid=True, adopted=True):
        return check_returned_incumbent([1.],[vector],info,valid,adopted,B,
            'Solving report\n  Primal bound      '+str(bound)+'\n')

    def test_01_actual_p06_anomaly_is_rejected_without_substitution(self):
        cost,vector,info,start,log=saved_case('rc101_1006_wall60_U_iteration1112')
        before=vector.copy()
        result=check_returned_incumbent(cost,vector,info['fun'],info['info_valid'],True,start['B_minimization_objective'],log)
        self.assertFalse(result['qualified_for_business_audit'])
        self.assertEqual(result['status'],'NATIVE_RETURNED_INCUMBENT_INCONSISTENT')
        self.assertEqual(result['reasons'],['FINAL_PRIMAL_BOUND_VECTOR_MISMATCH','RETURN_WORSE_THAN_CONFIRMED_START'])
        self.assertEqual(result['vector_minus_info_objective'],0.)
        self.assertGreater(result['vector_minus_confirmed_B'],213.)
        self.assertTrue((vector==before).all())
        self.assertFalse(result['replacement_performed'])

    def test_02_actual_p06_consistent_control_passes(self):
        cost,vector,info,start,log=saved_case('r101_1006_wall60_U_iteration1071')
        result=check_returned_incumbent(cost,vector,info['fun'],info['info_valid'],True,start['B_minimization_objective'],log)
        self.assertTrue(result['qualified_for_business_audit'])
        self.assertEqual(result['reasons'],[])

    def test_03_info_mismatch_is_not_masked_by_correct_bound(self):
        result=self.simple(info=9.)
        self.assertEqual(result['reasons'],['VECTOR_INFO_OBJECTIVE_MISMATCH'])

    def test_04_bound_mismatch_is_rejected_even_if_return_beats_B(self):
        result=self.simple(bound=7.)
        self.assertEqual(result['reasons'],['FINAL_PRIMAL_BOUND_VECTOR_MISMATCH'])

    def test_05_worse_start_is_rejected_even_if_info_and_bound_agree(self):
        result=self.simple(vector=11.,info=11.,bound=11.)
        self.assertEqual(result['reasons'],['RETURN_WORSE_THAN_CONFIRMED_START'])

    def test_06_missing_runtime_evidence_stays_unverified(self):
        for kwargs in (dict(valid=False),dict(adopted=False)):
            result=self.simple(**kwargs)
            self.assertFalse(result['qualified_for_business_audit'])
            self.assertEqual(result['status'],'NATIVE_RETURN_UNVERIFIED')

    def test_07_missing_final_bound_is_not_filled_with_zero_or_B(self):
        result=check_returned_incumbent([1.],[8.],8.,True,True,10.,'MIP start solution is feasible, objective value is 10')
        self.assertIsNone(result['final_primal_bound'])
        self.assertEqual(result['status'],'NATIVE_RETURN_UNVERIFIED')

    def test_08_incomplete_vector_is_not_replaced(self):
        result=check_returned_incumbent([1.,1.],[8.],8.,True,True,10.,'Solving report\n Primal bound 8\n')
        self.assertFalse(result['qualified_for_business_audit'])
        self.assertFalse(result['replacement_performed'])

    def test_09_fixed_tolerance_is_not_relaxed(self):
        self.assertTrue(self.simple(info=8.+.5e-7,bound=8.+.5e-7)['qualified_for_business_audit'])
        self.assertFalse(self.simple(info=8.+1.1e-7)['qualified_for_business_audit'])


if __name__=='__main__':
    start=time.perf_counter()
    names=['test_01_actual_p06_anomaly_is_rejected_without_substitution',
           'test_02_actual_p06_consistent_control_passes',
           'test_03_info_mismatch_is_not_masked_by_correct_bound',
           'test_04_bound_mismatch_is_rejected_even_if_return_beats_B',
           'test_05_worse_start_is_rejected_even_if_info_and_bound_agree',
           'test_06_missing_runtime_evidence_stays_unverified',
           'test_07_missing_final_bound_is_not_filled_with_zero_or_B',
           'test_08_incomplete_vector_is_not_replaced',
           'test_09_fixed_tolerance_is_not_relaxed']
    suite=unittest.TestSuite(ReturnChecks(name) for name in names)
    with (HERE/'return_tests.log').open('x',encoding='utf-8') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),elapsed_s=time.perf_counter()-start,
        explicit_whitelist=names,solver_calls=0,native_model_loads=0,route_evaluations=0,
        customer_TXT_reads=0,weight_loads=0,forwards=0,
        fixtures='two existing p06 archive vectors and controlled scalar state inputs',
        environment={key:os.environ.get(key) for key in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')})
    with (HERE/'return_tests.json').open('x',encoding='utf-8') as stream:json.dump(record,stream,indent=2)
    print(json.dumps(record))
    raise SystemExit(0 if result.wasSuccessful() else 1)
