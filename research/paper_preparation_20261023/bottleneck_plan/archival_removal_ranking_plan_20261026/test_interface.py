"""Data-free interface checks only; no archival features, fitting or evaluation."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import ctypes
import json
from pathlib import Path
import time
import unittest
from removal_features import FeatureInput,topology_features,fixed_case_split,GroupProvenance,purge_overlapping_train_groups,CASES


class InterfaceChecks(unittest.TestCase):
    def test_01_predecision_feature_counts(self):
        sample=FeatureInput.from_mapping(dict(source_routes=(('a','b','c'),('d','e')),removed=('b','c')))
        self.assertEqual(topology_features(sample),(.5,1.,0.,1.))

    def test_02_postdecision_fields_and_IDs_rejected(self):
        base=dict(source_routes=(('a','b'),('c','d')),removed=('a','c'))
        for key in ('candidate_routes','candidate_U','accepted','completed_s','iteration','branch_index','case','seed','group_size'):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):FeatureInput.from_mapping(dict(base,**{key:'forbidden'}))

    def test_03_customer_relabel_and_removed_permutation(self):
        one=FeatureInput.from_mapping(dict(source_routes=(('a','b','c'),('d','e')),removed=('b','c')))
        two=FeatureInput.from_mapping(dict(source_routes=(('u','v','w'),('x','y')),removed=('w','v')))
        self.assertEqual(topology_features(one),topology_features(two))

    def test_04_invalid_join_tokens_rejected(self):
        for source,removed in (((('a','b'),('a','c')),('a','b')),((('a','b'),),('a','x'))):
            with self.assertRaises(ValueError):FeatureInput.from_mapping(dict(source_routes=source,removed=removed))

    def test_05_four_case_holdouts(self):
        for case in CASES:
            training,evaluation=fixed_case_split(case)
            self.assertEqual(evaluation,(case,));self.assertEqual(len(training),3)
            self.assertNotIn(case,training)

    def test_06_duplicate_output_purges_the_entire_training_group(self):
        training=(GroupProvenance('train_a','r201',('source_a',),frozenset(('output_a','overlap'))),
                  GroupProvenance('train_b','rc101',('source_b',),frozenset(('output_b',))))
        evaluation=(GroupProvenance('eval','r101',('source_c',),frozenset(('overlap',))),)
        self.assertEqual(purge_overlapping_train_groups(training,evaluation),('train_a',))


if __name__=='__main__':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetProcessAffinityMask.argtypes=(ctypes.c_void_p,ctypes.c_size_t)
    if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(),1):raise ctypes.WinError(ctypes.get_last_error())
    here=Path(__file__).resolve().parent;start=time.perf_counter()
    with (here/'interface_tests.log').open('x',encoding='utf-8') as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InterfaceChecks))
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
        elapsed_s=time.perf_counter()-start,CPU_affinity_mask=1,numeric_threads=1,GPU=False,
        fixture='abstract route tokens only; no customers, coordinates or physical parameters',
        archived_record_reads=0,real_feature_extractions=0,model_fits=0,weight_loads=0,neural_forwards=0,
        route_evaluations=0,solver_calls=0,searches=0,remote_calls=0)
    (here/'interface_tests.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record));raise SystemExit(0 if result.wasSuccessful() else 1)
