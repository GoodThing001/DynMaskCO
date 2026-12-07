import contextlib,copy,datetime as dt,hashlib,io,json,os,shlex,shutil,subprocess,sys,tempfile,types,unittest,zipfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
PACKAGE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PACKAGE/'runtime'))
from canonical_split_runtime import *
from canonical_split_plan import validate,TOKEN
from ofs_budget import *
from ofs_accounting import instrument
import canonical_split_entry as entry
import canonical_split_bindings as binding
import dispatch
from ofs_transport import make_job,collector,package_payload


def plan():return read(PACKAGE/'plan_DISABLED.json')
def authorized():
    p=plan();p.update(enabled=True,authorization=TOKEN,runtime=dict(cpu=0,gpu_index=0,gpu_uuid='ARTIFICIAL',threads=1,shared=True),
        worker_remaining_s=38000.,transport_spent_s=0.,scope_file=p['paths']['workspace']+'/scope.json')
    for c in p['cells']:c.update(enabled=True,authorization=TOKEN)
    return p
def meter():
    return SimpleNamespace(count=Counter({k:0 for k in ('route_requests','direct_model_requests','cache_hit','cache_miss',
        'strict_actual_computation_attempts','online_independent_routes','independent_route_recomputations','forward_attempts')}),seconds=Counter(),
        timing=lambda _:contextlib.nullcontext())


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=PACKAGE/'tmp');self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()

    def test_actual_cli_external_cwd_and_disabled_rejection(self):
        command=[sys.executable,'-B','-X','utf8',str(PACKAGE/'runtime/canonical_split_entry.py'),'--plan',str(PACKAGE/'plan_DISABLED.json')]
        r=subprocess.run(command+['--check-local'],cwd=self.root,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertIn('PASS_LOCAL_OFS_PLAN',r.stdout)
        r=subprocess.run(command+['--out',str(self.root/'forbidden')],cwd=self.root,capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0);self.assertFalse((self.root/'forbidden').exists())
        script=make_job(plan(),template=True)
        self.assertNotIn('\r',script);self.assertIn('-B -X utf8',script);self.assertIn('setsid timeout',script)

    def test_counting_each_phase_and_independent_underlying_computation(self):
        for domain,phase,pool in (('prep','core','prep_strict'),('online','core','core_strict'),('online','closing','post_closing_strict'),('post','post','post_closing_strict')):
            q=Pools(GLOBAL);q.begin('synthetic',domain=domain,limits={pool:20,'independent':20});q.phase=phase;m=meter()
            model=SimpleNamespace(route=lambda r:tuple(r))
            task=SimpleNamespace(model=model,route=lru_cache(None)(model.route))
            fake=SimpleNamespace(independent_audit=lambda model,scores,*a,**kw:sum(0. for _ in scores))
            def evaluate(routes,*,audit=False):
                scores=[task.route(tuple(r)) for r in routes]
                if audit:fake.independent_audit(model,scores)
                return {}
            task.evaluate=evaluate
            with patch.dict(sys.modules,{'profit_core':fake}),contextlib.ExitStack() as stack:
                instrument(task,q,m,stack);task.route((1,));task.route((1,));task.model.route((2,))
                task.evaluate([(1,)],audit=True)
            self.assertEqual(q.values[pool],4)
            self.assertEqual(m.count['route_requests'],3);self.assertEqual(m.count['cache_hit'],2)
            self.assertEqual(m.count['cache_miss'],1);self.assertEqual(m.count['direct_model_requests'],1)
            self.assertEqual(m.count['strict_actual_computation_attempts'],2);self.assertEqual(q.values['independent'],1)

    def test_audit_midway_failure_charges_only_started_routes(self):
        q=Pools(GLOBAL);before=q.snapshot();q.begin('failure',domain='online',limits=CELL[ARMS[3]]);m=meter()
        model=SimpleNamespace(route=lambda r:tuple(r));task=SimpleNamespace(model=model,route=lru_cache(None)(model.route))
        def audit(model,scores,*a,**kw):
            for score in scores:raise AssertionError('synthetic first-route audit mismatch')
        fake=SimpleNamespace(independent_audit=audit)
        def evaluate(routes,*,audit=False):
            scores=[task.route(tuple(r)) for r in routes]
            if audit:fake.independent_audit(model,scores)
            return {}
        task.evaluate=evaluate
        with patch.dict(sys.modules,{'profit_core':fake}),contextlib.ExitStack() as stack:
            instrument(task,q,m,stack)
            with self.assertRaisesRegex(AssertionError,'first-route'):task.evaluate([(1,),(2,)],audit=True)
        self.assertEqual(m.count['independent_route_requests'],2)
        self.assertEqual(m.count['online_independent_routes'],1);self.assertEqual(q.values['independent'],1)
        entry.produce(self.root,'search','failure',before,q,m,status='FAILED',error='synthetic first-route audit mismatch')
        saved=read(self.root/'cells/failure/receipt.json')
        self.assertEqual(saved['cost']['independent'],1);self.assertEqual(saved['counts']['route_requests'],2)

    def test_parent_child_quotas_and_failure_consumption(self):
        parent=Pools(GLOBAL);child=Pools(parent.remaining(),parent.remaining_stages())
        child.begin('ALNS_fixture',domain='online',limits=CELL['ALNS']);child.route(3)
        parent.merge('ALNS_fixture',child.snapshot());self.assertEqual(parent.values['core_strict'],3)
        with self.assertRaises(ValueError):parent.merge('ALNS_fixture',child.snapshot())
        q=Pools(GLOBAL);q.begin('guard',domain='online',limits=dict(independent=2));q.independent_route(2)
        with self.assertRaises(RuntimeError):q.independent_route()
        self.assertEqual(q.values['independent'],2);self.assertIsNotNone(q.first_failure)

    def test_progress_rewrite_and_failed_producer(self):
        p=self.root/'progress.json';write(p,dict(n=1));write(p,dict(n=2));self.assertEqual(read(p)['n'],2)
        q=Pools(GLOBAL);before=q.snapshot();q.begin('cell',domain='online',limits=CELL[ARMS[3]]);q.route(2)
        entry.produce(self.root,'search','cell',before,q,meter(),status='FAILED',error='synthetic failure')
        r=read(self.root/'cells/cell/receipt.json');self.assertEqual(r['cost']['core_strict'],2);self.assertEqual(r['error'],'synthetic failure')

    def test_real_worker_failure_stops_next_unit(self):
        p=authorized();calls=[]
        class Backend:
            def load(self,cp,q,out,deadline,ledger):ledger['load_sessions']+=1;return object()
            def solve(self,c,predictors,q,out,plan):
                calls.append(c['id']);before=q.snapshot();q.begin(c['id'],domain='online',limits=CELL[c['arm']]);q.route(3)
                entry.produce(out,'search',c['id'],before,q,meter(),status='FAILED',error='injected core error');q.end()
                raise RuntimeError('injected core error')
        dummy=SimpleNamespace(thread=SimpleNamespace(start=lambda:None),close=lambda:None,failure=None)
        fake_signal=SimpleNamespace(SIGUSR1=1,SIGTERM=2,signal=lambda *args:None)
        with patch.object(entry,'signal',fake_signal),patch.object(entry,'Guard',return_value=dummy),patch.object(entry,'protection',side_effect=lambda *a:contextlib.nullcontext()):
            with self.assertRaisesRegex(RuntimeError,'injected core error'):
                entry.run(p,self.root/'outputs',backend=Backend(),qualifier=lambda p:None)
        self.assertEqual(len(calls),1);failure=read(self.root/'outputs/failure.json')
        self.assertEqual(failure['quota']['core_strict'],3);self.assertEqual(failure['ledger']['complete_cells'],0)
        self.assertEqual(read(self.root/'outputs/cells'/calls[0]/'controller_status.json')['status'],'NOT_COMPLETE')

    def test_completed_candidate_over_outer_limit_is_not_complete(self):
        p=authorized();now=[100.];calls=[]
        class Backend:
            def load(self,cp,q,out,deadline,ledger):ledger['load_sessions']+=1;return object()
            def solve(self,c,predictors,q,out,plan):
                calls.append(c['id']);now[0]+=69.
                return dict(failure=None,selected_incumbent_in_budget=True,history=[],iterations=10,
                    timing=dict(search_finished_s=60.))
        dummy=SimpleNamespace(thread=SimpleNamespace(start=lambda:None),close=lambda:None,failure=None)
        fake_signal=SimpleNamespace(SIGUSR1=1,SIGTERM=2,signal=lambda *args:None)
        with patch.object(entry,'signal',fake_signal),patch.object(entry,'Guard',return_value=dummy),\
             patch.object(entry.time,'perf_counter',side_effect=lambda:now[0]),\
             patch.object(entry,'protection',side_effect=lambda *a:contextlib.nullcontext()):
            with self.assertRaisesRegex(TimeoutError,'hard protection'):entry.run(p,self.root/'outputs',backend=Backend(),qualifier=lambda p:None)
        self.assertEqual(len(calls),1)
        self.assertEqual(read(self.root/'outputs/failure.json')['ledger']['complete_cells'],0)
        self.assertEqual(read(self.root/'outputs/cells'/calls[0]/'controller_status.json')['status'],'NOT_COMPLETE')

    def test_independent_receipt_reconstruction_detects_count_error(self):
        from canonical_split_report import reconstruct
        q=Pools(GLOBAL);before=q.snapshot();q.begin('fixture',domain='online',limits=CELL[ARMS[3]])
        q.route(4);q.independent_route(1);m=meter()
        m.count.update(route_requests=3,direct_model_requests=1,cache_hit=2,cache_miss=1,
            strict_actual_computation_attempts=2,online_independent_routes=1)
        entry.produce(self.root,'search','fixture',before,q,m,status='COMPLETE')
        self.assertEqual(reconstruct(self.root,q.snapshot())['status'],'PASS')
        f=self.root/'cells/fixture/receipt.json';r=read(f);r['counts']['route_requests']=4;write(f,r)
        result=reconstruct(self.root,q.snapshot())
        self.assertEqual(result['status'],'UNKNOWN');self.assertTrue(any('strict interface' in x for x in result['issues']))

    def test_actual_neural_binding_selects_unique_new_module(self):
        q=Pools(GLOBAL);c=authorized()['cells'][3];self.assertEqual(c['arm'],'OFS_J_BOUND')
        called=[]
        fake_profit=SimpleNamespace(ProfitTask=lambda *a,**k:object())
        fake_provider=SimpleNamespace(Provider=lambda *a:object())
        def run(factory,provider,variant,**kw):called.append(kw['mode']);factory();return dict(history=[])
        with patch.dict(sys.modules,{'profit_core':fake_profit,'action_calibration_mechanism_v2':fake_provider}),\
             patch('ofs_accounting.instrument',return_value=None),patch('ofs_search.run_online_cell',side_effect=run),\
             patch.object(entry,'meter_new',side_effect=meter),patch.object(entry,'recorder_type',return_value=lambda *a:SimpleNamespace()):
            entry.solve_neural(c,object(),q,self.root)
        self.assertEqual(called,['OFS_J_BOUND'])

    def test_alns_nonzero_merges_usage_before_propagating(self):
        p=authorized();c=next(c for c in p['cells'] if c['arm']=='ALNS');(self.root/'children').mkdir();q=Pools(GLOBAL)
        usage=Pools(q.remaining(),q.remaining_stages());usage.begin(c['id'],domain='online',limits=CELL['ALNS']);usage.route(7)
        class Process:
            returncode=9
            def wait(self,timeout=None):return 9
        def launch(*a,**k):write(self.root/'children'/(c['id']+'_usage.json'),dict(quota=usage.snapshot()),new=True);return Process()
        with patch.object(binding.subprocess,'Popen',side_effect=launch):
            with self.assertRaisesRegex(RuntimeError,'ALNS child exit: 9'):binding.launch_alns(c,q,self.root,p)
        self.assertEqual(q.values['core_strict'],7)

    def test_artificial_archive_final_state_and_failure_report(self):
        p=plan();remote=self.root/'remote';workspace=remote/'w';outputs=remote/'outputs';workspace.mkdir(parents=True);outputs.mkdir()
        (workspace/'fixture.txt').write_text('synthetic',encoding='utf-8')
        manifest={'fixture.txt':hashlib.sha256((workspace/'fixture.txt').read_bytes()).hexdigest()}
        write(workspace/'payload_manifest.json',manifest)
        write(outputs/'failure.json',dict(status='NOT_COMPLETE',raw_error='finished synthetic failure',ledger={},quota=None))
        (remote/'run.exit').write_text('1')
        p['paths'].update(root=str(remote),workspace=str(workspace),outputs=str(outputs),manifest=str(workspace/'payload_manifest.json'),
            recovery=str(remote/'recovery'),local_recovered=str(self.root/'recovered'))
        result=subprocess.run([sys.executable,'-B','-X','utf8','-c',collector(p)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        info=json.loads(result.stdout);archive=remote/'recovery/evidence.zip'
        shutil.copyfile(archive,self.root/'download.zip')
        with zipfile.ZipFile(self.root/'download.zip') as z:
            self.assertEqual(json.loads(z.read('outputs/failure.json'))['raw_error'],'finished synthetic failure')
            z.extractall(self.root/'recovered')
        p['paths']['local_recovered']=str(self.root/'finalized')
        attempt=self.root/'attempt';attempt.mkdir();shutil.copyfile(archive,attempt/'evidence.zip')
        write(attempt/'execution.json',p);write(attempt/'collection_receipt.json',info)
        final=subprocess.run([sys.executable,'-B','-X','utf8',str(PACKAGE/'runtime/finalize_delivery.py'),
            '--attempt',str(attempt),'--numerical-exit','1'],cwd=self.root,capture_output=True,text=True)
        self.assertEqual(final.returncode,1,final.stderr)
        self.assertEqual(read(attempt/'report/summary.json')['status'],'NOT_COMPLETE')
        self.assertEqual(read(attempt/'download_verification.json')['status'],'PASS')
        second=subprocess.run([sys.executable,'-B','-X','utf8','-c',collector(p)],capture_output=True,text=True)
        self.assertNotEqual(second.returncode,0)

    def test_budget_history_and_phase_boundaries(self):
        p=plan();self.assertEqual(validate(p),'PASS_LOCAL_OFS_PLAN')
        self.assertEqual(GLOBAL['independent'],88320800);self.assertEqual(sum(CELL[a]['core_strict']*76 for a in ARMS),GLOBAL['core_strict'])
        self.assertEqual(100+99*2+98*6+97*24-394,2820)
        self.assertEqual(CELL[ARMS[3]]['independent'],8000+294*8*100)
        now=[0.];a=dispatch.Activity(123.,now=lambda:now[0]);now[0]=10.
        self.assertEqual(a.remaining(),43200-133)
        with self.assertRaises(TimeoutError):a.require(43200)

if __name__=='__main__':unittest.main()
