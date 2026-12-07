"""Only new entry, archive-field and progress integration checks; no fits."""
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import run_archival_removal_ranking_v1 as worker

HERE=Path(__file__).resolve().parent

class IntegrationChecks(unittest.TestCase):
    def test_01_actual_monetary_adapter_rejects_conflict_and_missing(self):
        row=dict(delta_U='3',quality_gain_U='1',distance_gain_U='1',refrigeration_gain_U='1',
            source_U='10',source_quality_loss_U='4',source_distance_cost_U='3',source_refrigeration_cost_U='2',
            candidate_U='13',candidate_quality_loss_U='3',candidate_distance_cost_U='2',candidate_refrigeration_cost_U='1')
        self.assertEqual(worker.validate_money(row)[0],[3.,1.,1.,1.])
        with self.assertRaises(worker.NotReady):worker.validate_money(dict(row,delta_U='4'))
        with self.assertRaises(worker.NotReady):worker.validate_money(dict(row,quality_gain_U=''))

    def test_02_actual_duplicate_adapter_does_not_choose_conflicting_label(self):
        original=dict(endpoint=(('a','b'),),labels=[3.,1.,1.,1.],target=[13.,3.,2.,1.],refs=['original'])
        worker.check_same_input(original,dict(original,refs=['repeat']))
        with self.assertRaises(worker.NotReady):worker.check_same_input(original,dict(original,endpoint=(('b','a'),)))
        with self.assertRaises(worker.NotReady):worker.check_same_input(original,dict(original,labels=[4.,2.,1.,1.]))

    def test_03_actual_child_blocks_all_fits_and_persists_not_ready(self):
        out=HERE.parent/'scratch'/'test_03'
        out.mkdir(parents=True,exist_ok=False)
        request=out/'request.json';request.write_text('{}',encoding='utf-8')
        report=dict(status='NOT_READY',splits=[dict(heldout_case='r101',evaluation_groups=19,
            training_groups={'r201':20,'rc101':20,'rc201':20},pass_support=False)],
            qualified_observations=0,unique_candidates=0,source_groups=0,supported_groups=0,
            identity_money_and_duplicate_checks='PASS')
        with patch.object(worker,'load_admission',return_value=(report,[])),patch.object(worker,'fit_and_score',side_effect=AssertionError('fit forbidden')) as fit:
            self.assertEqual(worker.child(request,out),0);fit.assert_not_called()
        result=json.loads((out/'result.json').read_text(encoding='utf-8'))
        events=[json.loads(line) for line in (out/'progress.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(result['status'],'NOT_READY');self.assertIsNone(result['primary_U'])
        self.assertEqual(result['counts']['fits_started'],0)
        self.assertEqual(events[-1]['event'],'finished');self.assertIn('elapsed_s',events[-1])
        self.assertIn('NOT_READY',(out/'RESULTS.md').read_text(encoding='utf-8'))

    def test_04_entry_and_reference_sections_are_explicit(self):
        args=worker.parser().parse_args(['--request','request.json','--output','a01'])
        self.assertFalse(args.worker)
        path=Path('D:/archive/cell.json')
        self.assertEqual(worker.reference_index(path.as_posix()+'#history/3;iteration=7',path,'history'),3)
        with self.assertRaises(worker.NotReady):worker.reference_index(path.as_posix()+'#attempts/3',path,'history')

    def test_05_metric_ties_and_accept_components_use_same_candidates(self):
        items=[dict(labels=[3.,1.,1.,1.],vehicles=2,observations=[dict(audit_level='ORIGINAL_STRICT_ONLY')]),
               dict(labels=[-3.,-1.,-1.,-1.],vehicles=3,observations=[dict(audit_level='ORIGINAL_STRICT_ONLY')])]
        self.assertEqual(worker.select_indices([1.,1.]),[0,1])
        measured=worker.metrics(items,[0,1])
        self.assertEqual(measured['delta_U'],0.);self.assertEqual(measured['accept_opportunity_U'],1.5)
        self.assertEqual(sum(measured['accepted_'+key] for key in ('quality_gain_U','distance_gain_U','refrigeration_gain_U')),1.5)

if __name__=='__main__':
    worker.bind_cpu();started=time.perf_counter()
    with (HERE.parent/'test_03.log').open('x',encoding='utf-8') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite([IntegrationChecks('test_03_actual_child_blocks_all_fits_and_persists_not_ready')]))
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),elapsed_s=time.perf_counter()-started,
        inherited_tests=10,inherited_tests_rerun=0,real_archival_reads=0,real_features=0,fits=0,
        weights=0,neural_forwards=0,route_evaluations=0,searches=0)
    worker.write_json(HERE.parent/'test_03.json',record)
    print(json.dumps(record));raise SystemExit(0 if result.wasSuccessful() else 1)
