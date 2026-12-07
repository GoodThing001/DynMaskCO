"""Filesystem, checkpoint and continuation regressions without numerical work."""
import ast
import contextlib
import copy
import datetime as dt
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(HERE/'prepared'))
import terminal_sequence_resume_worker as worker
import terminal_sequence_resume_support as support
import terminal_sequence_resume_report as reporting
from terminal_sequence_resume_accounting import Quota
import terminal_sequence_policy as policy
from economic_shortlist_phaseB import save

ORIGIN = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt01'
OUT = HERE/'regression'
OUT.mkdir(exist_ok=True)


def put(path, value):
    Path(path).write_text(json.dumps(value), encoding='utf-8')


class StopBeforeNumerics(Exception):
    pass


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.workspace = self.folder/'workspace'; self.workspace.mkdir()
        for src, dest in (('remote/outputs/completion.json', 'history.json'),
                          ('delivery_accounting.json', 'delivery.json'),
                          ('remote/outputs/integration_equivalence.json', 'integration.json')):
            (self.workspace/dest).write_bytes((ORIGIN/src).read_bytes())
        plan = support.read(ORIGIN/'execution.json')
        # Named fixtures provide only paths; no checkpoint is deserialized here.
        cp = self.workspace/'synthetic_checkpoint'; cp.mkdir()
        for name in plan['checkpoint_reference']['files']:
            (cp/name).write_bytes(b'data-free path fixture; never loaded')
        plan['checkpoint_reference']['remote_directory'] = str(cp)
        fixture_source = self.workspace/'archived_source_fixture.json'
        put(fixture_source, dict(data_free=True))
        for source in plan['source_files']:
            source['remote_path'] = str(fixture_source)
        put(self.workspace/'original_plan.json', plan)
        for name in ('scope.json', 'sources.json', 'environment_plan.json'):
            (self.workspace/name).write_bytes((ORIGIN/name).read_bytes())
        start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
        delivery = support.read(self.workspace/'delivery.json')
        plan.update(workspace=str(self.workspace), authorization='PREPARED_NOT_AUTHORIZED',
            limits=dict(support.EXPECTED_LIMITS),
            deadline_utc=(start+dt.timedelta(seconds=43200-delivery['end_to_end_s']-support.ENGINEERING_REVIEW_UPPER_S)).isoformat(),
            worker_deadline_utc=(start+dt.timedelta(seconds=43200-delivery['end_to_end_s']-support.ENGINEERING_REVIEW_UPPER_S-600)).isoformat(),
            implementation_deadline_utc=(start+dt.timedelta(seconds=10800-delivery['implementation_integration_upper_s']-support.ENGINEERING_REVIEW_UPPER_S)).isoformat(),
            continuation=dict(completion_file='history.json', delivery_file='delivery.json',
                integration_file='integration.json', original_plan_file='original_plan.json',
                active_start_utc=start.isoformat(),
                engineering_review_upper_s=support.ENGINEERING_REVIEW_UPPER_S,
                prelaunch_seconds={k:0. for k in ('load','wait','environment','training','post','GPU')}))
        self.plan = plan; self.resume = support.Continuation(plan)

    def test_actual_progress_writer_four_contexts_and_final_once(self):
        records = support.IntegrationProofs(self.folder, self.resume.integration['contexts'], save)
        for case in support.CASES[1:]:
            records.record(dict(case=case, status='PASS_ROUTES_AMOUNTS_RNG', data_free=True))
        ledger = self.resume.ledger()
        ledger.update(offline_rebuilds_started=10, offline_rebuilds_complete=10)
        records.finish(ledger)
        self.assertEqual(len(list(self.folder.glob('integration_equivalence*.json'))), 5)
        self.assertEqual(support.read(self.folder/'integration_equivalence.json')['cumulative_rebuilds'], 10)
        with self.assertRaisesRegex(ValueError, 'already recorded'):
            records.record(dict(case='r201'))

    def test_mid_progress_failure_retains_records_and_summary_writable(self):
        records = support.IntegrationProofs(self.folder, self.resume.integration['contexts'], save)
        records.record(dict(case='r201', data_free=True))
        with self.assertRaisesRegex(ValueError, 'not complete'):
            records.finish(self.resume.ledger())
        support.write_completion(self.folder/'completion.json', dict(status='COMPLETE'))
        support.write_completion(self.folder/'completion.json', dict(status='NOT_COMPLETE', error='fixture'))
        self.assertEqual(support.read(self.folder/'completion.json')['error'], 'fixture')
        self.assertTrue((self.folder/'integration_equivalence_r201.json').is_file())

    def fixture_head(self, name, step):
        shapes = dict(w1=(24,32), b1=(32,), w2=(32,), b2=(1,))
        p = {k:np.full(shape, index/10., np.float64) for index,(k,shape) in enumerate(shapes.items())}
        state = dict(step=step, m={k:np.full_like(v, .25) for k,v in p.items()},
                     v={k:np.full_like(v, .5) for k,v in p.items()})
        return dict(p=p, optimizer=state, env_rng=np.random.default_rng(int(name[1:])+10000),
                    action_rng=np.random.default_rng(int(name[1:])+30000))

    def test_latest_overwrite_endpoints_and_rng_reload_without_updates(self):
        latest = self.folder/'latest.npz'
        endpoints = self.folder/'checkpoints'; endpoints.mkdir()
        for step in (512,1024):
            head = self.fixture_head('F9100',step)
            head['p']['b2'][0] = step/1000.
            meta = worker.head_metadata('F9100',head)
            policy.checkpoint(latest,head['p'],head['optimizer'],meta)
            stage = endpoints/str(step); stage.mkdir()
            policy.checkpoint(stage/'F9100.npz',head['p'],head['optimizer'],meta)
            p,state,metadata = policy.load_checkpoint(latest)
            for key in policy.KEYS:
                np.testing.assert_array_equal(p[key],head['p'][key])
                for part in ('m','v'):
                    np.testing.assert_array_equal(state[part][key],head['optimizer'][part][key])
            self.assertEqual(state['step'],step)
            for stream in ('env_rng','action_rng'):
                restored = np.random.default_rng()
                restored.bit_generator.state = metadata[stream]
                np.testing.assert_array_equal(restored.integers(0,100,8),head[stream].integers(0,100,8))
        self.assertEqual(policy.load_checkpoint(endpoints/'512/F9100.npz')[1]['step'],512)
        self.assertEqual(policy.load_checkpoint(latest)[1]['step'],1024)

    def test_actual_panel_loads_all_four_checkpoints_before_any_search(self):
        heads = {name:self.fixture_head(name,512) for name in worker.HEADS}
        folder = self.folder/'checkpoints/512'; folder.mkdir(parents=True)
        for name,head in heads.items():
            policy.checkpoint(folder/(name+'.npz'),head['p'],head['optimizer'],worker.head_metadata(name,head))
        class Telemetry:
            def check(self):
                raise StopBeforeNumerics()
        ledger = self.resume.ledger(); quota = Quota(ledger); self.resume.restore_quota(quota)
        with self.assertRaises(StopBeforeNumerics):
            worker.panel(512,None,heads,quota,self.folder,ledger,0,None,Telemetry(),self.plan,{},self.resume)
        self.assertEqual(ledger['search_units_started'],0)

    def test_restore_aggregate_counters_and_amended_rebuild_guard(self):
        ledger = self.resume.ledger(); quota = Quota(ledger); self.resume.restore_quota(quota)
        snap = quota.snapshot()
        self.assertEqual((snap['prep_strict'],snap['independent'],snap['total'],snap['forward_attempts']), (3543,180,3723,2))
        self.assertEqual((ledger['offline_rebuilds_started'],ledger['integration_policy_calls']), (4,20))
        self.assertEqual(quota.remaining()['total'],815996277)
        self.assertEqual(quota.__class__.__module__,'terminal_sequence_resume_accounting')
        ledger['offline_rebuilds_started'] = 33801
        quota.begin_rebuild('data-free-last'); quota.end_rebuild()
        with self.assertRaisesRegex(RuntimeError,'33802'):
            quota.begin_rebuild('data-free-rejected')

    def test_phase_upper_bounds_and_no_time_reset(self):
        ledger = self.resume.ledger()
        self.assertAlmostEqual(self.resume.remaining('post',ledger),3168.147568)
        self.assertAlmostEqual(self.resume.remaining('load',ledger),1785.417287236778)
        self.assertEqual(self.resume.gpu_remaining(),28781.)
        ledger['post_seconds'] += 10
        self.assertAlmostEqual(self.resume.remaining('post',ledger),3158.147568)
        self.plan['worker_deadline_utc'] = '2026-01-01T00:00:00+00:00'
        with self.assertRaises(ValueError):
            self.resume.validate(worker.matrix)

    def test_actual_wait_failure_persists_new_time_and_old_costs(self):
        class Guard:
            failure = None
            thread = type('Thread',(),{'start':lambda self:None})()
            def __init__(self,*args):pass
            def close(self):pass
        run_out = self.folder/'failed_wait'; run_out.mkdir()
        with (patch.object(worker,'CapacityGuard',Guard),
              patch.object(worker,'protection',side_effect=lambda *args:contextlib.nullcontext()),
              patch.object(worker.signal,'SIGUSR1',1,create=True),
              patch.object(worker.signal,'signal'),
              patch.object(worker,'resource_probe',return_value={'data_free':True}),
              patch.object(worker,'resource_admitted',return_value=False),
              patch.object(worker.time,'sleep',side_effect=RuntimeError('data-free admission stop')),
              self.assertRaisesRegex(RuntimeError,'data-free admission stop')):
            worker.run(self.plan,run_out)
        completed = support.read(run_out/'completion.json')
        self.assertEqual(completed['status'],'NOT_COMPLETE')
        self.assertGreater(completed['ledger']['resource_wait_seconds'],self.resume.initial_ledger['resource_wait_seconds'])
        self.assertEqual(completed['quota']['total'],3723)
        self.assertEqual(completed['ledger']['offline_rebuilds_started'],4)

    def test_actual_alns_entry_receives_remaining_pools_and_merges_once(self):
        ledger = self.resume.ledger(); parent = Quota(ledger); self.resume.restore_quota(parent)
        cell = dict(id='data_free_ALNS',case='r101',seed=1,arm='ALNS')
        request = self.folder/'request.json'
        put(request,dict(cell=cell,allocation=parent.child_request(cell['id'])))
        (self.folder/'cells').mkdir(); (self.folder/'diagnostics').mkdir()
        observed = {}
        def fixture(cell,quota,out):
            observed.update(limits=quota.limits,prep=quota.prep)
            quota.begin_cell(cell['id']);quota.route(3);quota.independent_route(2);quota.end_cell()
            return dict(data_free=True)
        argv = ['worker','--alns',str(request),'--out',str(self.folder)]
        with patch.object(sys,'argv',argv), patch.object(worker,'solve_classical',side_effect=fixture):
            worker.main()
        self.assertEqual(observed['limits']['independent'],7999820)
        self.assertEqual(observed['limits']['total'],815996277)
        self.assertEqual(observed['prep'],0)
        usage = support.read(self.folder/'diagnostics/data_free_ALNS_usage.json')['quota']
        parent.merge_child(cell['id'],usage)
        self.assertEqual((parent.prep,parent.core,parent.independent,parent.snapshot()['total']), (3543,3,182,3728))
        with self.assertRaisesRegex(ValueError,'already merged'):
            parent.merge_child(cell['id'],usage)

    def test_actual_entry_check_only_no_output_or_numerical_calls(self):
        plan_path = self.folder/'plan.json'; put(plan_path,self.plan)
        numerical_out = self.folder/'must_not_exist'
        argv = ['worker','--plan',str(plan_path),'--out',str(numerical_out),'--check-only']
        with (patch.object(sys,'argv',argv),
              patch.object(worker,'run',side_effect=AssertionError('numeric run')),
              patch.object(worker,'bind_cpu',side_effect=AssertionError('CPU admission')),
              contextlib.redirect_stdout(io.StringIO()) as stream):
            worker.main()
        self.assertEqual(json.loads(stream.getvalue())['status'],'PASS_CONTINUATION_ENTRY')
        self.assertFalse(numerical_out.exists())
        with patch.object(sys,'argv',argv[:-1]), self.assertRaisesRegex(ValueError,'authorization'):
            worker.main()

    def test_contract_drift_missing_paths_and_reset_deadlines_rejected(self):
        self.plan['limits']['offline_rebuilds'] = 33800
        with self.assertRaises(ValueError):self.resume.validate(worker.matrix)
        self.plan['limits']['offline_rebuilds'] = 33802
        self.plan['training']['batch'] = 16
        with self.assertRaisesRegex(ValueError,'numerical contract'):
            self.resume.validate(worker.matrix)
        self.plan['training']['batch'] = 8
        (self.workspace/'synthetic_checkpoint/weights.npz').unlink()
        with self.assertRaisesRegex(ValueError,'checkpoint path missing'):
            self.resume.validate_server_paths()

    def test_plan_builder_charges_history_and_never_copies_stale_deadlines(self):
        original = support.read(ORIGIN/'execution.json')
        delivery = support.read(ORIGIN/'delivery_accounting.json')
        start = dt.datetime.now(dt.timezone.utc)
        plan = support.make_plan(original,delivery,'/new/continuation/workspace',start.isoformat(),
            {k:0. for k in ('load','wait','environment','training','post','GPU')},original['runtime'])
        self.assertEqual(plan['authorization'],'PREPARED_NOT_AUTHORIZED')
        self.assertEqual(plan['limits']['offline_rebuilds'],33802)
        self.assertEqual(plan['limits']['integration_rebuilds'],10)
        self.assertAlmostEqual((support.utc(plan['deadline_utc'])-start).total_seconds(),37368.147568)
        self.assertEqual(plan['continuation']['original_plan_file'],'inherited/execution.json')
        self.assertNotEqual(plan['worker_deadline_utc'],original['worker_deadline_utc'])
        self.assertEqual(plan['training'],original['training'])
        self.assertEqual(plan['locked_matrices'],original['locked_matrices'])

    def test_prelaunch_phase_costs_are_counted_once(self):
        self.plan['continuation']['prelaunch_seconds'].update(load=1.5,post=2.,GPU=3.)
        resume = support.Continuation(self.plan);ledger = resume.ledger()
        self.assertAlmostEqual(ledger['load_seconds'],self.resume.initial_ledger['load_seconds']+1.5)
        self.assertAlmostEqual(resume.remaining('load',ledger),1785.417287236778-1.5)
        self.assertAlmostEqual(resume.remaining('post',ledger),3168.147568-2.)
        self.assertEqual(resume.gpu_remaining(),28778.)

    def test_report_handles_stopped_and_complete_without_old_failure_assertions(self):
        attempt = self.folder/'report_fixture';raw = attempt/'remote/outputs';raw.mkdir(parents=True)
        put(attempt/'execution.json',self.plan)
        put(raw/'continuation_origin.json',dict(historical_quota=self.resume.old['quota'],historical_budget=self.resume.delivery))
        completion = copy.deepcopy(self.resume.old)
        put(raw/'completion.json',completion)
        stopped = reporting.report(attempt)
        self.assertEqual(stopped['status'],'NOT_COMPLETE');self.assertEqual(stopped['valid_cells'],0)
        self.assertEqual(stopped['accounting_level'],'SAVED_AGGREGATE_ONLY')
        online_costs = []
        zero = {k:0 for k in reporting.POOLS if k!='total'}
        proofs = [dict(case=case,baseline_cost=zero,policy_cost=zero) for case in support.CASES]
        put(raw/'integration_equivalence.json',dict(cumulative_rebuilds=10,contexts=proofs))
        (raw/'environments.jsonl').write_text(json.dumps(dict(cost=zero))+'\n',encoding='utf-8')
        (raw/'training').mkdir()
        for head in worker.HEADS:
            with gzip.open(raw/'training'/(head+'.jsonl.gz'),'wt',encoding='utf-8') as stream:
                stream.write(json.dumps(dict(cost=zero))+'\n')
        for stage,cells in self.plan['locked_matrices'].items():
            folder = raw/stage/'cells';folder.mkdir(parents=True)
            for cell in cells:
                counts = dict(route_requests=3,direct_model_requests=1,online_independent_routes=2)
                record = dict(id=cell['id'],failure=None,selected_incumbent_in_budget=True,
                    timing=dict(budget_s=60),final=dict(net_benefit_U=1.),counts=counts,quota=dict(cell_core_strict=3))
                put(folder/(cell['id']+'.json'),record)
                online_costs.append(dict(prep_strict=0,core_strict=3,post_closing_strict=1,independent=2,forward_attempts=0))
            put(raw/stage/'summary.json',dict(means=dict(F_B=0.,F_S=0.,F_ALNS=0.),audit=dict(status='PASS_REQUIRED_STATES',routes=1)))
        delta = dict(prep_strict=0,core_strict=432,post_closing_strict=146,independent=290,total=868,forward_attempts=0)
        for key,value in delta.items():completion['quota'][key]+=value
        completion.update(status='COMPLETE',decision='STOP_TERMINAL_SEQUENCE_POLICY_RULE')
        completion['ledger'].update(search_units_complete=144,parameter_updates_complete=4096,environments_complete=1024)
        put(raw/'completion.json',completion)
        with patch.object(reporting,'ENVIRONMENT_RECEIPTS',1),patch.object(reporting,'TRAINING_RECEIPTS_PER_HEAD',1):
            completed = reporting.report(attempt)
        self.assertEqual(completed['valid_cells'],144)
        self.assertEqual(completed['accounting_level'],'PASS_EXACT_NEW_POOLS')
        self.assertEqual(completed['independently_reconstructed_new_pools'],delta)

    def test_sources_parse_lf_and_numeric_functions_unchanged(self):
        for path in (HERE/'prepared').glob('*.py'):
            raw = path.read_bytes()
            self.assertNotIn(b'\r',raw);self.assertTrue(raw.endswith(b'\n'));ast.parse(raw)
        prepared = (HERE/'prepared/terminal_sequence_resume_worker.py').read_bytes()
        old = ast.parse((BASE/'terminal_sequence_worker.py').read_text(encoding='utf-8'))
        new = ast.parse(prepared)
        functions = lambda tree:{node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,ast.FunctionDef)}
        for name in ('matrix','policy_call','cost_delta','prepare_environments','head_metadata','train_head','solve_neural','aggregate'):
            self.assertEqual(functions(old)[name],functions(new)[name],name)
        with zipfile.ZipFile(ORIGIN/'payload.zip') as archive:
            for name in ('terminal_sequence_worker.py','terminal_sequence_accounting.py','terminal_sequence_policy.py'):
                self.assertEqual((BASE/name).read_bytes(),archive.read('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+name))


if __name__ == '__main__':
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    (OUT/'test.log').write_text(log.getvalue(),encoding='utf-8')
    put(OUT/'summary.json',dict(status='PASS' if result.wasSuccessful() else 'FAIL',
        tests=result.testsRun, failures=len(result.failures),errors=len(result.errors),
        real_instances=0, real_checkpoint_weights_loaded=0,
        synthetic_checkpoint_io=True, backbone_forwards=0,
        policy_decisions=0, parameter_updates=0, route_evaluations=0, searches=0))
    print(log.getvalue())
    raise SystemExit(0 if result.wasSuccessful() else 1)
