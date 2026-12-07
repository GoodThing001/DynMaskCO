"""Controlled-clock quota, closing and failure-persistence interface tests."""
from collections import Counter
import datetime
from pathlib import Path
import json
import tempfile
from contextlib import ExitStack
from functools import lru_cache
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'static_profit'))
from action_calibration_quota_v2 import Quota, QuotaExceeded, close_clock, core_record, disqualify


def active():
    q=Quota();q.forward();q.begin_cell('controlled')
    return q


class QuotaTests(unittest.TestCase):
    def test_cell_core_cannot_borrow_closing(self):
        q=active();q.route(2999800)
        with self.assertRaises(QuotaExceeded):q.route()
        self.assertEqual(q.cell_requests,2999800)
        q.begin_closing();q.route(200)
        self.assertEqual(q.cell_requests,3000000)
        with self.assertRaises(QuotaExceeded):q.route()
        self.assertEqual(q.total,3000000)

    def test_online_reserve_and_total_conservation(self):
        q=active();q.core=89987200;q.cell_core=0
        with self.assertRaises(QuotaExceeded):q.route()
        q.begin_closing();q.closing=12600;q.route(200)
        self.assertEqual(q.online,90000000)
        self.assertEqual(q.online,q.core+q.closing)
        self.assertEqual(q.total,q.online+q.post_requests)

    def test_post_limit_is_not_online_slack(self):
        q=active();q.route(4);q.begin_closing();q.route(2);q.end_cell();q.begin_post()
        q.route(1600000)
        with self.assertRaises(QuotaExceeded):q.route()
        self.assertEqual(q.total,1600006)
        self.assertEqual(q.online,6)

    def test_all_process_limit_blocks_without_charging(self):
        q=active();q.begin_closing();q.end_cell();q.begin_post()
        q.core=89987200;q.closing=12800;q.post_requests=2000000
        before=q.snapshot()
        with self.assertRaises(QuotaExceeded):q.route()
        self.assertEqual(q.total,92000000)
        self.assertEqual(before['total_requests'],q.total)

    def test_closing_cannot_restart_search_or_cell(self):
        q=active();q.begin_closing()
        with self.assertRaises(QuotaExceeded):q.require_core()
        with self.assertRaises(QuotaExceeded):q.forward()
        with self.assertRaises(QuotaExceeded):q.begin_cell('other')
        self.assertEqual(q.forwards,1)

    def test_closing_pool_not_exchangeable_between_cells(self):
        q=active();q.begin_closing();q.route(199);q.end_cell();q.begin_cell('second');q.begin_closing()
        with self.assertRaises(QuotaExceeded):q.route(201)
        self.assertEqual(q.cell_closing,0)
        self.assertEqual(q.closing,199)

    def test_exactly_one_warmup_and_59999_search_forwards(self):
        q=Quota();q.forward()
        with self.assertRaises(QuotaExceeded):q.forward()
        q=active();q.forwards=59999;q.forward()
        with self.assertRaises(QuotaExceeded):q.forward()
        self.assertEqual(q.forwards,60000)

    def test_first_failure_survives_secondary_failure(self):
        q=active();q.cell_core=2999800
        with self.assertRaises(QuotaExceeded):q.route()
        reason=q.first_failure
        q.begin_closing()
        with self.assertRaises(QuotaExceeded):q.route(201)
        self.assertEqual(q.first_failure,reason)
        q.end_cell()
        with self.assertRaises(QuotaExceeded):q.begin_cell('next')

    def test_history_counts_cutoff_saved_before_closing(self):
        q=active();q.record_failure('original core failure')
        event=dict(elapsed_s=59.5,routes=[[1]],score=dict(net_benefit_U=3))
        clock=SimpleNamespace(events=[event],initial_score={'net_benefit_U':1},fallback=((1,),),
            failure='secondary text',elapsed=lambda:60.1,rejected_late=1)
        meter=SimpleNamespace(count=Counter(cache_hit=7,cache_miss=2),seconds={'online_output_s':.1})
        writes=[]
        def finish():
            self.assertEqual(writes[0][0],'core')
            self.assertEqual(q.phase,'closing')
            q.route(2)
            raise ValueError('closing mismatch')
        with self.assertRaises(ValueError):
            close_clock(clock,{'id':'controlled'},meter,q,{'attempts':[{'removed':[1]}]},
                lambda stage,data:writes.append((stage,data)),finish)
        record=writes[0][1]
        clock.events[0]['routes'][0].append(2)
        self.assertEqual(record['history'][0]['routes'],[[1]])
        self.assertEqual(record['history'][0]['elapsed_s'],59.5)
        self.assertEqual(record['counts'],{'cache_hit':7,'cache_miss':2})
        self.assertEqual(record['first_failure'],'original core failure')
        self.assertEqual(record['cutoff_qualification'],'DIAGNOSTIC_ONLY_FAILED_UNIT')
        self.assertEqual(writes[1][0],'closing_failure')
        self.assertEqual(writes[1][1]['first_failure'],'original core failure')

    def test_failed_early_result_never_becomes_valid_wall60(self):
        result=dict(final={'net_benefit_U':3},anytime={'60':{'incumbent':'old'}},history=[{'elapsed_s':10}],
                    selected_incumbent_in_budget=True,status='BUDGET_EXHAUSTED',failure=None)
        out=disqualify(result,'quota failed at 55 seconds')
        self.assertIsNone(out['final'])
        self.assertIsNone(out['anytime']['60']['incumbent'])
        self.assertEqual(out['status'],'NOT_COMPLETE')
        self.assertEqual(out['diagnostic_final']['net_benefit_U'],3)
        self.assertEqual(out['history'][0]['elapsed_s'],10)

    def test_late_audit_or_output_never_enters_history(self):
        from action_calibration_search import audited_offer
        for phase in ('audit','output'):
            now=[59.]
            def evaluate(*args,**kwargs):
                self.assertTrue(kwargs['audit'])
                if phase=='audit':now[0]=61.
                return {'net_benefit_U':3}
            clock=SimpleNamespace(task=SimpleNamespace(evaluate=evaluate),events=[],initial_score=None,
                seconds=60,elapsed=lambda:now[0],rejected_late=0,utc=datetime.datetime.now(datetime.timezone.utc))
            def emit(row):
                if phase=='output':now[0]=61.
            self.assertFalse(audited_offer(clock,[[1]],1,emit))
            self.assertEqual(clock.events,[])

    def test_worker_uses_prepared_models_and_original_loop(self):
        import inspect
        import action_calibration_mechanism_v2 as worker
        source=inspect.getsource(worker)
        self.assertIn('parameters = prepare_models(',source)
        self.assertIn('timed.guided_search(',source)
        self.assertIn('original_repair(*args, **kwargs)',source)
        self.assertNotIn('fit_one(',source)
        self.assertNotIn('.step(',source)
        self.assertNotIn('save_checkpoint(',source)

    def test_failure_record_reaches_disk_without_evaluation(self):
        from action_calibration_mechanism_v2 import save
        q=active();q.record_failure('first quota reason')
        clock=SimpleNamespace(events=[dict(elapsed_s=12.5,score={'net_benefit_U':4},routes=[[1]])],
            initial_score={'net_benefit_U':1},fallback=((1,),),failure='later reason',
            elapsed=lambda:55.,rejected_late=0)
        meter=SimpleNamespace(count=Counter(cache_hit=3),seconds={})
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]) as folder:
            def persist(stage,data):save(Path(folder)/(stage+'.json'),data)
            close_clock(clock,{'id':'mock'},meter,q,{},persist,lambda:'closed')
            stored=json.loads((Path(folder)/'core.json').read_text())
            self.assertEqual(stored['first_failure'],'first quota reason')
            self.assertEqual(stored['history'][0]['elapsed_s'],12.5)
            self.assertEqual(stored['counts']['cache_hit'],3)
            self.assertEqual(stored['cutoff_qualification'],'DIAGNOSTIC_ONLY_FAILED_UNIT')

    def test_actual_instrumentation_categories_are_disjoint(self):
        import profit_core as core
        from action_calibration_search import Meter
        from action_calibration_mechanism_v2 import instrument
        model=SimpleNamespace(route=lambda r:'controlled response')
        task=SimpleNamespace(model=model,route=lru_cache(maxsize=3)(model.route),
            evaluate=lambda *args,**kw:{'net_benefit_U':1})
        q=active();meter=Meter()
        with patch.object(core,'independent_audit',return_value=1),ExitStack() as stack:
            instrument(task,q,meter,stack)
            task.route((1,));task.route((1,));task.model.route((2,))
            core.independent_audit(model,[object()],True)
        self.assertEqual(meter.count['cache_hit'],1)
        self.assertEqual(meter.count['cache_miss'],1)
        self.assertEqual(meter.count['direct_model_requests'],1)
        self.assertEqual(meter.count['online_independent_routes'],1)
        self.assertEqual(q.total,4)
        self.assertEqual(meter.count['route_requests'],2)


if __name__=='__main__':
    unittest.main()
