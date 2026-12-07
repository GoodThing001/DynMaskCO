"""Original-instance isolation, counter pairing, work counters and immutable best."""
import os
from pathlib import Path
import sys
import unittest
import numpy as np
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from alns_guided_mechanism import train_task,stream,alns_run
from profit_core import partial_batch
import profit_search


class Uniform:
    calls=0;forward_seconds=0
    def sync(self):pass
    def heatmap(self,task,routes,removed,variant,step):
        # Exercise the REAL batch coverage boundary, not only a dummy provider.
        partial_batch(task,routes,removed,variant)
        self.calls+=1
        return np.zeros((101,101),np.float32)


class Mechanism(unittest.TestCase):
    def test_real_probe_json_roundtrip_preserves_tuple_routes(self):
        root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'tools'))
        from replay_alns_mechanism_probes import normalize_probe_state
        import json
        data=json.loads((root/'results/static_delivery/alns_mechanism_20261021/remote/r2/outputs/mechanism/r101_1000_fixed_trained_alns.json').read_text(encoding='utf-8'))
        before,partial,removed=normalize_probe_state(data['trace'][0])
        self.assertTrue(all(isinstance(r,tuple) for r in partial))
        task=train_task('r101');stats={}
        routes=profit_search.repair(task,partial,removed,heatmap=np.zeros((101,101),np.float32),topk=8,
            regret=True,implementation='vectorized',fallback=False,stats=stats)
        self.assertTrue(task.evaluate(routes,audit=True)['independently_audited'])
        self.assertEqual(stats['exact_positions'],440)

    def test_no_validation_or_foreign_fold_entry(self):
        with self.assertRaises(ValueError):train_task('c205')
        self.assertEqual(train_task('rc201').role,'train')

    def test_tagged_streams_do_not_depend_on_control_shuffle_calls(self):
        expected=stream(1000,20,3).integers(1,101,10)
        for i in range(9):stream(1000,40,i).permutation(100)
        np.testing.assert_array_equal(expected,stream(1000,20,3).integers(1,101,10))
        self.assertFalse(np.array_equal(expected,stream(1001,20,3).integers(1,101,10)))

    def test_real_original_instance_candidate_quota_and_best(self):
        process=psutil.Process();old=process.cpu_affinity();env={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}
        try:
            process.cpu_affinity(old[:1])
            for k in env:os.environ[k]='1'
            result=alns_run(train_task('r101'),'trained_alns',provider=Uniform(),seconds=15,iterations=4,seed=1000,regime='fixed')
            self.assertTrue(result['fixed_work_complete'],result['failure'])
            self.assertEqual(result['operator_counts']['exact_positions'],4*440)
            self.assertEqual(result['operator_counts']['singleton_checks'],4*55)
            self.assertEqual(result['iterations'],4)
            for event in result['trace']:
                self.assertLessEqual(event['candidate_audit_completed_s'],event['completed_s'])
            values=[e['score']['net_benefit_U'] for e in result['history']]
            self.assertEqual(values,sorted(values));self.assertEqual(result['final']['net_benefit_U'],max(values))
            self.assertTrue(result['final']['independently_audited'])
        finally:
            process.cpu_affinity(old)
            for k,v in env.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v


if __name__=='__main__':unittest.main()
