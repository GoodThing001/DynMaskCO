"""Local postprocessing tests using copies of archived observations; no solver execution."""
import copy
import unittest
from statistics import mean

import pipeline as p


class AggregationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a=p.Archive();p.load_crossfold(a)
        cls.actual=a.rows

    def repeated(self):
        # Reshape nine actual archived scores into a test-only nested design.
        rows=[]
        for i,source in enumerate(self.actual[:9]):
            r=copy.deepcopy(self.actual[0])
            for metric in p.METRICS:r[metric]=source[metric]
            r.update(panel='test_only',training_seed=i%3,training_repeat=i%3,search_seed=i//3)
            rows.append(r)
        return rows

    def test_equal_weight_geometry_differs_from_pooled_instances(self):
        rows=[r for r in self.actual if r['method']=='MASKCO-base']
        _,_,macro=p.hierarchical(rows)
        expect=mean(mean(r['net_benefit_U'] for r in rows if r['fold']==fold) for fold in range(4))
        self.assertAlmostEqual(macro[0]['net_benefit_U'],expect)
        self.assertNotAlmostEqual(expect,mean(r['net_benefit_U'] for r in rows))

    def test_classical_control_not_replicated_per_training_seed(self):
        rows=self.repeated()
        for seed in range(3):
            r=copy.deepcopy(self.actual[1]);r.update(panel='test_only',method='ALNS',search_seed=seed,
                 training_seed=None,training_repeat=None)
            rows.append(r)
        seedpairs,casepairs=p.paired(rows)
        self.assertEqual(len(seedpairs),3)
        self.assertEqual(len(casepairs),1)
        self.assertTrue(all((r['left_cells'],r['right_cells'])==(3,1) for r in seedpairs))
        self.assertEqual(casepairs[0]['n_search_seeds'],3)

    def test_missing_cell_produces_null_not_partial_primary(self):
        rows=self.repeated()
        rows[0].update(record_present=False,completion_status='MISSING',hard_feasible=None,valid_budget_result=False)
        for metric in p.METRICS:rows[0][metric]=None
        instances,_,macro=p.hierarchical(rows)
        self.assertIsNone(instances[0]['net_benefit_U'])
        self.assertIsNone(macro[0]['net_benefit_U'])
        summary=p.summaries(rows,p.STRATA)[0]
        self.assertEqual(summary['missing_cells'],1)
        self.assertIsNone(summary['net_benefit_U'])
        self.assertIsNotNone(summary['available_mean_net_benefit_U'])

    def test_budgets_hardware_objectives_batches_never_pool(self):
        originals=self.repeated();rows=[]
        for field,value in [('budget_s',10),('hardware','other_device'),('objective','other_target'),('panel','other_batch')]:
            r=copy.deepcopy(originals[0]);r[field]=value;rows.append(r)
        _,_,macro=p.hierarchical(originals+rows)
        self.assertEqual(len(macro),5)

    def test_variance_levels_are_distinct(self):
        data=p.variability(self.repeated())
        self.assertEqual(len([r for r in data if r['level']=='search_within_fixed_model']),3)
        between=[r for r in data if r['level']=='between_training_seed_means']
        self.assertEqual(len(between),1)
        self.assertEqual(between[0]['n_training_seeds'],3)

    def test_failed_runtime_is_not_a_hard_constraint_violation(self):
        r=copy.deepcopy(self.actual[0]);r.update(hard_feasible=None,failed=True,valid_budget_result=False)
        for m in p.METRICS:r[m]=None
        result=p.summaries([r],p.STRATA)[0]
        self.assertEqual(result['failed_cells'],1)
        self.assertEqual(result['infeasible_cells'],0)
        self.assertIsNone(result['feasible_rate_known'])

    def test_missing_record_keeps_all_three_missing_endpoints(self):
        a=p.Archive()
        task=p.read(p.ROOT/self.actual[0]['raw_path'])['task']
        missing=p.HERE/'test_only_missing_record.json'
        self.assertFalse(missing.exists())
        a.add(missing,'test_only','maskco_base','test_only','fixed_recipe','test_device',
              task=task,training_seed=1000)
        self.assertEqual(len(a.endpoints),3)
        self.assertTrue(all(r['net_benefit_U'] is None for r in a.endpoints))
        _,_,macro=p.hierarchical(a.endpoints[:1])
        self.assertIsNone(macro[0]['net_benefit_U'])


if __name__=='__main__':unittest.main()
