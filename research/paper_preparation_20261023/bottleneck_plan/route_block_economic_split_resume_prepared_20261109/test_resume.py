"""Local-only continuation acceptance with fake transport, operations and clocks."""
import contextlib
import copy
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

PACKAGE = Path(__file__).resolve().parent
sys.path.insert(0,str(PACKAGE/'runtime'))
import resume_dispatch as dispatch
import resume_worker as worker
import resume_delivery as delivery
from canonical_split_runtime import KEYS, Pools, append, read, write
from canonical_split_report import report as make_report
from resume_contract import BROKEN, checked_history, combined_accounting, seed_quota

PLAN = read(PACKAGE/'plan_DISABLED.json')
OLD = Path(PLAN['project'])/'_rbs01'/'recovered'/'outputs'
OLD_COST, INHERITED, PENDING, FILES = checked_history(PLAN,OLD,check_terminals=False)
BUDGET = PLAN['resume']['request_budget']


class Clock:
    t = 100.
    def __call__(self):
        return self.t
    def step(self,seconds):
        self.t += seconds


class GuardStub:
    def __init__(self,*args):
        self.thread = self
        self.failure = None
    def start(self): pass
    def close(self): pass


def producer(out,quota,kind,rid,*,source_attempt=None):
    stage = dict(load='prep',search='online',post='post')[kind]
    key = dict(load='prep_strict',search='core_strict',post='post_closing_strict')[kind]
    before = dict(quota.values)
    quota.begin(rid,domain=stage,limits={key:1})
    quota.charge(key,1)
    cost = {k:quota.values[k]-before[k] for k in KEYS}
    quota.end()
    counts = dict(route_requests=1,direct_model_requests=0,cache_hit=1,cache_miss=0,
        strict_actual_computation_attempts=0,forward_attempts=0,independent_route_recomputations=0,
        online_independent_routes=0)
    file = {'load':out/'loads'/f'{rid}.json',
            'search':out/'cells'/rid/'receipt.json',
            'post':out/'audit'/f'{rid}_receipt.json'}[kind]
    record = dict(status='COMPLETE',cost=cost,counts=counts,source_attempt=source_attempt)
    write(file,record,new=True)
    append(out/'receipts.jsonl',dict(kind=kind,id=rid,cost=cost))


class FakeBackend:
    def __init__(self,clock,fail_audit=False,fail_search=False):
        self.clock = clock
        self.fail_audit = fail_audit
        self.fail_search = fail_search
        self.loads = 0
        self.searches = []
        self.audits = []

    def load(self,cp,quota,out,deadline,ledger):
        assert quota.values==BUDGET['historical']
        self.loads += 1
        ledger['load_sessions'] += 1
        self.clock.step(5)
        ledger['load_seconds'] += 5
        producer(out,quota,'load','f0_r0')
        return object()

    def solve(self,cell,predictors,quota,out,plan):
        rid = cell['id']
        assert not (out/'cells'/rid).exists()
        assert quota.cells.get(rid) is None
        self.searches.append(rid)
        if self.fail_search:
            quota.begin(rid,domain='online',limits={'core_strict':1})
            quota.charge('core_strict',2)
        producer(out,quota,'search',rid)
        self.clock.step(60)
        return dict(failure=None,selected_incumbent_in_budget=True,
                    timing=dict(budget_s=60,search_finished_s=60),history=[dict(elapsed_s=59)],
                    split=dict(events=[dict(truncated=True)]))

    def audit(self,cell,t,quota,out,*,source_attempt):
        rid = cell['id']
        self.audits.append((source_attempt,rid))
        self.clock.step(.5)
        if self.fail_audit:
            raise RuntimeError('synthetic independent audit mismatch')
        producer(out,quota,'post',rid,source_attempt=source_attempt)
        return dict(id=rid,audit_complete=True)

    def release(self,predictors):
        predictors.clear()


class FakeTransport:
    def __init__(self,draft,*,lose_submit=False,lose_observe=False,visible=True):
        self.job = draft['session']
        self.lose_submit = lose_submit
        self.lose_observe = lose_observe
        self.visible = visible
        self.launches = self.stops = self.observations = self.completed = 0
        self.transport = self
    def connect(self):
        return self
    def close(self): pass
    def bounded(self,action,seconds,close):
        assert seconds>0
        return action()
    def open_sftp(self,conn):
        return self
    def mkdir(self,path): pass
    def put(self,local,remote): pass
    def remote_exec(self,conn,cmd):
        assert 'import resume_worker' in cmd
        return 'PASS_RBS_ENTRY'
    def execute(self,conn,code):
        if 'new-session' in code:
            self.launches += 1
            assert "submit_intent.json').open('x')" in code
            if self.lose_submit:
                raise OSError('synthetic lost submit response')
            return json.dumps(dict(job=self.job,supervisor_pid=101))
        if 'names=' in code:
            assert all(s not in code for s in ('killpg','SIGTERM','new-session','.write','subprocess'))
            self.observations += 1
            if self.lose_observe:
                self.lose_observe = False
                self.completed += 1
                raise OSError('synthetic lost observer')
            result = dict(job=self.job,status='UNKNOWN',progress=dict(completed=self.completed))
            if self.visible and self.launches:
                result.update(status='LAUNCHED',launch=dict(job=self.job,supervisor_pid=101))
            return json.dumps(result)
        return json.dumps(dict(now=1000.,boot_id='fake-remote-boot'))


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rbs02_test_',dir=PACKAGE/'tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = copy.deepcopy(PLAN)
        self.plan['paths']['local_attempt'] = str(self.root/'attempt02_fixture')
        self.plan['paths']['local_recovered'] = str(self.root/'recovered')
        self.plan['runtime'] = dict(cpu=1,threads=1,gpu_index=1)
        self.plan['resume']['remote_clock'] = dict(numerical_deadline=20000,qualification_deadline=1500)
        self.clock = Clock()

    def run_fixture(self,backend,gap=False):
        guards = []
        @contextlib.contextmanager
        def protect(seconds,deadline):
            guards.append(seconds)
            if seconds<=0:
                raise TimeoutError('synthetic hard deadline')
            yield
        self.guards = guards
        history = (OLD_COST,INHERITED,PENDING,FILES)
        fail = ValueError('missing historical terminal') if gap else None
        with patch.object(worker,'checked_history',return_value=history,side_effect=fail), \
             patch.object(worker,'validate_terminal',return_value={}):
            worker.run(self.plan,self.root/'out',backend=backend,clock=self.clock,
                protect=protect,guard_type=GuardStub,qualify=lambda _:None,signal_setup=False)

    def test_187_then_117_then_new_audit_and_disjoint_producers(self):
        backend = FakeBackend(self.clock)
        self.run_fixture(backend)
        self.assertEqual(backend.loads,1)
        self.assertEqual(backend.searches,PENDING)
        self.assertEqual(188+len(backend.searches),305)
        self.assertEqual(backend.searches[0],BROKEN)
        self.assertEqual(backend.audits,[('attempt01',r) for r in INHERITED]+[('attempt02',r) for r in PENDING])
        self.assertIn(3600,self.guards)
        self.assertIn(3600-187*.5,self.guards)
        out = self.root/'out'
        completion = read(out/'completion.json')
        accounting = combined_accounting(out,completion['quota'],self.plan,OLD_COST)
        self.assertEqual(accounting['status'],'PASS')
        self.assertEqual(len(accounting['records']),611)
        for phase,rid,old_status in (('search',BROKEN,'FAILED'),('load','f0_r0','PASS')):
            found = [r for r in accounting['records'] if (r['phase'],r['id'])==(phase,rid)]
            self.assertEqual([(r['attempt'],r['status']) for r in found],[('attempt01',old_status),('attempt02','COMPLETE')])
        self.assertEqual(completion['decision'],'PENDING_RECOVERY')
        self.assertEqual(completion['quota']['core_strict'],BUDGET['historical']['core_strict']+117)

    def test_missing_evidence_and_audit_failure_do_not_start_search(self):
        backend = FakeBackend(self.clock,fail_audit=True)
        with self.assertRaisesRegex(ValueError,'missing historical'):
            self.run_fixture(backend,gap=True)
        self.assertFalse(backend.searches)
        self.assertEqual(backend.loads,0)
        with tempfile.TemporaryDirectory(dir=self.root) as new_root:
            self.root = Path(new_root)
            with self.assertRaisesRegex(RuntimeError,'independent audit mismatch'):
                self.run_fixture(backend)
            self.assertFalse(backend.searches)
            saved = read(self.root/'out'/'failure.json')
            self.assertIn('synthetic independent audit mismatch',saved['raw_error'])
            self.assertEqual(saved['quota']['prep_strict'],1956)

    def test_hard_protection_stops_next_unit(self):
        backend = FakeBackend(self.clock,fail_search=True)
        with self.assertRaisesRegex(RuntimeError,'ticket protection'):
            self.run_fixture(backend)
        self.assertEqual(backend.searches,[BROKEN])
        saved = read(self.root/'out'/'failure.json')
        self.assertIn('ticket protection',saved['raw_error'])
        self.assertEqual(saved['ledger']['inherited_audited'],187)
        self.assertEqual(saved['ledger']['complete_cells'],0)

    def test_history_debit_seeded_once_and_stage_remaining(self):
        quota = Pools(self.plan['limits'],self.plan['stage_limits'])
        seed_quota(quota,BUDGET)
        self.assertEqual(quota.remaining_stages(),BUDGET['remaining_stages'])
        with self.assertRaisesRegex(ValueError,'already charged'):
            seed_quota(quota,BUDGET)
        quota.domain = 'online'
        with self.assertRaisesRegex(RuntimeError,'stage protection'):
            quota.charge('independent',BUDGET['remaining_stages']['online']['independent']+1)

    def fake_submit(self,transport):
        write(self.root/'LOCAL_ACCEPTANCE.json',dict(status='LOCAL_ACCEPTANCE',locked_files={}))
        write(self.root/'activity.json',dict(cumulative_activity_s=15000))
        write(self.root/'scope_DISABLED.json',dict(status='DRAFT_NOT_AUTHORIZED'))
        plan = copy.deepcopy(self.plan)
        with patch.object(dispatch,'activate',return_value=(plan,{})), \
             patch.object(dispatch,'resources',return_value=({},plan['runtime'])), \
             patch.object(dispatch,'build_payload',return_value=None):
            return dispatch.submit(self.root,self.plan,dispatch.TOKEN,
                     transport_factory=lambda *_:transport,clock=self.clock)

    def test_lost_submit_only_queries_existing_launch(self):
        transport = FakeTransport(self.plan,lose_submit=True)
        result = self.fake_submit(transport)
        self.assertEqual(result['status'],'LAUNCHED')
        self.assertEqual((transport.launches,transport.observations,transport.stops),(1,1,0))
        with self.assertRaises(FileExistsError):
            self.fake_submit(transport)
        self.assertEqual(transport.launches,1)

    def test_unconfirmed_submit_stays_unknown_and_observer_reconnects(self):
        transport = FakeTransport(self.plan,lose_submit=True,visible=False)
        self.assertEqual(self.fake_submit(transport)['status'],'UNKNOWN')
        transport.visible = True
        transport.lose_observe = True
        def observe():
            return dispatch.attached(self.plan,'observe-existing',transport_factory=lambda *_:transport,clock=self.clock)
        self.assertEqual(observe()['status'],'UNKNOWN')
        state = observe()
        self.assertEqual((state['status'],state['progress']['completed']),('LAUNCHED',1))
        self.assertEqual((transport.launches,transport.stops),(1,0))
        waiting = dispatch.attached(self.plan,'recover-existing',transport_factory=lambda *_:transport,clock=self.clock)
        self.assertEqual(waiting['status'],'UNKNOWN')
        self.assertEqual((transport.launches,transport.stops),(1,0))

    def test_final_recovery_read_has_no_remote_action(self):
        a = Path(self.plan['paths']['local_attempt'])
        write(a/'local_submit_intent.json',dict(job=self.plan['session']))
        stored = dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',worker_exit=125)
        write(a/'delivery_close.json',stored)
        def forbidden(*_):
            self.fail('completed recovery should only read original local receipt')
        self.assertEqual(dispatch.attached(self.plan,'recover-existing',transport_factory=forbidden),stored)

    def test_detached_supervisor_waits_for_exit_before_archiving_once(self):
        remote = self.root/'simulated_remote'
        remote.mkdir()
        self.plan['paths']['root'] = str(remote)
        self.plan['paths']['workspace'] = str(remote)
        write(remote/'submit_intent.json',dict(job=self.plan['session']))
        now = worker.time.perf_counter()
        self.plan['resume']['remote_clock'] = dict(boot_id='fake',numerical_deadline=now+120,
                                                  qualification_deadline=now+30,global_deadline=now+140)
        archive_calls = []
        def archive(*args,**kwargs):
            exit_receipt = read(remote/'exit_receipt.json')
            self.assertEqual(exit_receipt['worker_exit'],7)
            archive_calls.append(args)
            return subprocess.CompletedProcess(args[0],0,stdout=json.dumps(dict(identity_passed=True,files=1)))
        with patch.object(worker,'boot_id',return_value='fake'), \
             patch.object(worker.os,'sched_setaffinity',create=True),patch.object(worker.signal,'signal'), \
             patch.object(worker.subprocess,'Popen') as launch,patch.object(worker.subprocess,'run',side_effect=archive):
            launch.return_value.wait.return_value = 7
            code = worker.supervise(self.plan,remote/'execution.json',remote/'outputs')
            self.assertEqual(code,1)
            self.assertEqual(read(remote/'archive_receipt.json')['worker_exit'],7)
            self.assertTrue(launch.call_args.kwargs['start_new_session'])
            with self.assertRaises(FileExistsError):
                worker.supervise(self.plan,remote/'execution.json',remote/'outputs')
            self.assertEqual(launch.call_count,1)
            self.assertEqual(len(archive_calls),1)

    def test_archived_failure_recovers_same_bytes_and_retains_original_error(self):
        a = Path(self.plan['paths']['local_attempt'])
        job = self.plan['session']
        write(a/'local_submit_intent.json',dict(job=job,prior_wall_s=15000,started_monotonic=95,
                                               local_boot_s=dispatch.local_boot()))
        self.plan['resume']['remote_clock'].update(boot_id='fake',intake_upper_s=5,anchor=1000)
        write(a/'execution.json',self.plan)
        failure = dict(raw_error='first synthetic worker error')
        evidence = {'root/exit_receipt.json':json.dumps(dict(worker_exit=7)),
                    'outputs/failure.json':json.dumps(failure)}
        old = self.root/'owned.zip'
        with zipfile.ZipFile(old,'x') as z:
            for n,data in evidence.items():
                z.writestr(n,data)
            z.writestr('output_manifest.json',json.dumps({
                n:hashlib.sha256(data.encode()).hexdigest() for n,data in evidence.items()}))
        state = dict(job=job,status='ARCHIVED',exit=dict(exited_monotonic=1090,worker_exit=7),
                     clock=dict(now=1100,boot_id='fake'),
                     archive=dict(job=job,worker_exit=7,identity_passed=True,files=2,
                                  archive_sha256=hashlib.sha256(old.read_bytes()).hexdigest()))
        transport = FakeTransport(self.plan)
        downloads = []
        def get(remote,local):
            downloads.append(remote)
            shutil.copyfile(old,local)
        transport.get = get
        def report(plan,recovered,out,**kwargs):
            self.assertEqual(read(recovered/'outputs'/'failure.json'),failure)
            self.assertEqual(kwargs['numerical_exit'],7)
            result = dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',valid_cells=0,
                          accounting=dict(status='UNKNOWN'),failure=failure)
            write(out/'summary.json',result)
            return result
        def finalize(*args,**kwargs):
            closed = delivery.finalize(a,clock=self.clock)
            return subprocess.CompletedProcess(args[0],int(closed['status']!='COMPLETE'))
        with patch.object(dispatch,'query',return_value=state),patch.object(dispatch.subprocess,'run',side_effect=finalize), \
             patch.object(delivery,'report',side_effect=report):
            result = dispatch.attached(self.plan,'recover-existing',transport_factory=lambda *_:transport,clock=self.clock)
            again = dispatch.attached(self.plan,'recover-existing',transport_factory=lambda *_:transport,clock=self.clock)
        self.assertEqual(result,again)
        self.assertEqual(result['failure'],failure)
        self.assertEqual(result['worker_exit'],7)
        self.assertEqual(downloads,[self.plan['paths']['recovery']+'/evidence.zip'])

    def test_supervisor_hard_deadline_stops_owned_group(self):
        remote = self.root/'deadline_remote'
        remote.mkdir()
        self.plan['paths']['root'] = str(remote)
        self.plan['paths']['workspace'] = str(remote)
        write(remote/'submit_intent.json',dict(job=self.plan['session']))
        now = worker.time.perf_counter()
        self.plan['resume']['remote_clock'] = dict(boot_id='fake',numerical_deadline=now+120,
                                                  qualification_deadline=now+30,global_deadline=now+140)
        archive = subprocess.CompletedProcess([],0,stdout=json.dumps(dict(identity_passed=True,files=1)))
        with patch.object(worker,'boot_id',return_value='fake'), \
             patch.object(worker.os,'sched_setaffinity',create=True),patch.object(worker.signal,'signal'), \
             patch.object(worker.os,'killpg',create=True) as stop, \
             patch.object(worker.subprocess,'Popen') as launch,patch.object(worker.subprocess,'run',return_value=archive):
            launch.return_value.pid = 101
            launch.return_value.wait.side_effect = [subprocess.TimeoutExpired('owned worker',120),-15]
            self.assertEqual(worker.supervise(self.plan,remote/'execution.json',remote/'outputs'),1)
            stop.assert_called_once_with(101,worker.signal.SIGTERM)
            self.assertEqual(read(remote/'exit_receipt.json')['worker_exit'],124)
            self.assertEqual(read(remote/'supervisor_failure.json')['raw_error'],'remote numerical hard deadline')

    def test_payload_accepts_archived_input_and_rejects_drift(self):
        prior = self.root/'history.zip'
        key = 'fixture_input.txt'
        baseline = hashlib.sha256(b'fixture').hexdigest()
        with zipfile.ZipFile(prior,'x') as z:
            z.writestr('output_manifest.json',json.dumps({'source/'+key:baseline}))
            z.writestr('outputs/receipts.jsonl','synthetic receipt')
        self.plan['resume'].update(archive=str(prior),archive_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
                                   files=['receipts.jsonl'])
        def synthetic_payload(plan,scope,project,runtime,dest):
            with zipfile.ZipFile(dest,'x') as z:
                z.writestr(key,content)
                z.writestr('payload_manifest.json',json.dumps({key:hashlib.sha256(content).hexdigest()}))
        content = b'fixture'
        target = self.root/'same.zip'
        with patch.object(dispatch,'package_payload',side_effect=synthetic_payload):
            dispatch.build_payload(self.plan,{},self.root,target)
            with zipfile.ZipFile(target) as z:
                self.assertEqual(z.read('history/outputs/receipts.jsonl'),b'synthetic receipt')
            content = b'changed'
            with self.assertRaisesRegex(ValueError,'frozen input differs'):
                dispatch.build_payload(self.plan,{},self.root,self.root/'changed.zip')

    def test_real_entry_paths_and_disabled_authorization(self):
        entry = PACKAGE/'runtime'/'resume_dispatch.py'
        for command,tail in [('submit-once',[]),('observe-existing',['--job','wrong_job'])]:
            result = subprocess.run([sys.executable,'-B','-X','utf8',str(entry),command,
                                     '--prepared',str(PACKAGE),*tail],cwd=self.root,capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertIn('authorization' if command=='submit-once' else 'existing job identity',result.stderr)
        for name in ('SUBMIT','OBSERVE','RECOVER'):
            data = read(PACKAGE/f'EXEC_TOOL_{name}_DISABLED.json')
            self.assertEqual(data['sandbox_permissions'],'require_escalated')
            self.assertEqual(Path(data['workdir']),Path(PLAN['project']))
            self.assertIn(str(entry),data['cmd'])
        self.assertFalse(Path(PLAN['paths']['local_attempt']).exists())

    def test_report_uses_only_source_bound_audits(self):
        recovered = self.root/'recovered'
        outputs = recovered/'outputs'
        history = recovered/'source'/'history'/'outputs'
        for rid,source,folder,audited_source in (
                (INHERITED[0],'attempt01',history,'attempt01'),
                (BROKEN,'attempt02',outputs,'attempt01')):
            cell = folder/'cells'/rid
            write(cell/'receipt.json',dict(status='COMPLETE'))
            write(cell/'controller_status.json',dict(status='COMPLETE',elapsed_s=60))
            score = dict(net_benefit_U=123,quality_loss_value_U=1,distance_km=2,
                         refrigeration_cost_U=3,used_vehicles=4)
            h = dict(elapsed_s=59,score=score)
            write(cell/'terminal.json.gz',dict(final=score,history=[h],iterations=1,failure=None,
                selected_incumbent_in_budget=True,timing=dict(budget_s=60,search_finished_s=60),
                anytime={n:dict(incumbent=h) for n in ('1','10','30','60')},
                distance_decomposition=dict(roundtrip_depot_km=1,customer_internal_km=1)))
            write(outputs/'audit'/f'{rid}_receipt.json',dict(status='COMPLETE',slot_id=rid,
                  source_attempt=audited_source,audited_U=123))
        with patch('resume_contract.checked_history',return_value=(OLD_COST,INHERITED,PENDING,FILES)):
            result = make_report(self.plan,recovered,self.root/'report',identity_passed=True,numerical_exit=1)
        self.assertEqual(result['status'],'NOT_COMPLETE')
        self.assertEqual(result['valid_cells'],1)
        with (self.root/'report'/'matrix_status_304.csv').open(encoding='utf-8-sig',newline='') as f:
            rows = {r['id']:r for r in csv.DictReader(f)}
        self.assertEqual(rows[INHERITED[0]]['U'],'123')
        self.assertEqual(rows[BROKEN]['status'],'NOT_COMPLETE')
        self.assertEqual(rows[BROKEN]['U'],'')


if __name__=='__main__':
    unittest.main(verbosity=2)

