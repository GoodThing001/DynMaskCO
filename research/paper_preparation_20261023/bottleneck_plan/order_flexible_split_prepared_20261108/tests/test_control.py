import contextlib,copy,hashlib,io,json,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
PACKAGE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PACKAGE/'runtime'))
from canonical_split_runtime import read,write
from canonical_split_plan import TOKEN
from ofs_budget import ARMS
import dispatch
from canonical_split_report import development_decision


class ControllerTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory(dir=PACKAGE/'tmp');self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()

    def fixture(self):
        p=read(PACKAGE/'plan_DISABLED.json');p['paths']['local_attempt']=str(self.root/'result')
        prepared=self.root/'prepared';prepared.mkdir();(prepared/'runtime').mkdir()
        write(prepared/'plan_DISABLED.json',p);write(prepared/'scope_DISABLED.json',dict(status='DRAFT_NOT_AUTHORIZED',artificial_fixture=True))
        write(prepared/'authorization_once.json',dict(authorization=TOKEN,status='AUTHORIZED',artificial_fixture=True))
        write(prepared/'activity.json',dict(cumulative_activity_s=100.))
        return p,prepared

    def dispatch_fixture(self,recovery):
        p,prepared=self.fixture();commands=[];connections=[]
        class SFTP:
            def stat(self,path):raise FileNotFoundError(path)
            def put(self,*a):pass
            def close(self):pass
        sftp=SFTP();connection=SimpleNamespace(close=lambda:None,get_transport=lambda:SimpleNamespace(is_active=lambda:True))
        def command(c,cmd):
            commands.append(cmd)
            return 'PASS_OFS_ENTRY' if 'qualification' in cmd else ''
        shared=SimpleNamespace(connect=lambda:connections.append(1) or connection,
            transport=SimpleNamespace(bounded=lambda f,s,close:f(),open_sftp=lambda c:sftp,remote_exec=command))
        def activate(draft,scope,**kw):
            x=copy.deepcopy(draft);x.update(enabled=True,authorization=TOKEN,runtime=kw['runtime'],worker_remaining_s=38000.,transport_spent_s=0.,scope_file=draft['paths']['workspace']+'/scope.json')
            for c in x['cells']:c.update(enabled=True,authorization=TOKEN)
            # A fixture never writes an ACTIVE scope.
            return x,scope
        def payload(plan,scope,project,runtime,destination):Path(destination).write_bytes(b'synthetic payload')
        with patch.dict(sys.modules,{'static_rrp_remote':SimpleNamespace(parents=lambda *a:None)}),\
             patch.object(dispatch,'verify_acceptance',return_value=None),patch.object(dispatch,'activate',side_effect=activate),\
             patch.object(dispatch,'admission',return_value=({},dict(cpu=0,gpu_index=0,gpu_uuid='FIXTURE',threads=1,shared=True))),\
             patch.object(dispatch,'package_payload',side_effect=payload),patch.object(dispatch,'preflight_command',return_value='qualification'),\
             patch.object(dispatch,'remote_exit',return_value=9),patch.object(dispatch,'recover',side_effect=recovery):
            code=dispatch.execute(prepared,TOKEN,transport_factory=lambda *a:shared)
        self.assertEqual(code,1);self.assertEqual(len(connections),1)
        self.assertEqual(sum('tmux new-session' in c for c in commands),1)
        closed=read(Path(p['paths']['local_attempt'])/'activity_close.json')
        self.assertEqual(closed['numerical_exit'],9);self.assertEqual(closed['status'],'NOT_COMPLETE')
        self.assertEqual(read(Path(p['paths']['local_attempt'])/'scope.json')['status'],'DRAFT_NOT_AUTHORIZED')
        return closed

    def test_actual_dispatch_nonzero_exit_and_single_launch(self):
        def recovery(plan,attempt,*a):
            write(attempt/'recovery_receipt.json',dict(status='PASS',artificial_fixture=True))
            return dict(status='NOT_COMPLETE',decision='NOT_COMPLETE')
        self.assertEqual(self.dispatch_fixture(recovery)['recovery'],'PASS')

    def test_worker_failure_and_recovery_error_are_distinct(self):
        def recovery(plan,attempt,*a):
            write(attempt/'recovery_once.json',dict(artificial_fixture=True),new=True)
            raise OSError('synthetic download failure')
        closed=self.dispatch_fixture(recovery)
        self.assertIn('Worker exit 9',closed['first_error'])
        self.assertIn('synthetic download failure',closed['recovery_error'])
        self.assertEqual(closed['recovery'],'NOT_COMPLETE')

    def test_dispatch_first_failure_and_recovery_failure_separate(self):
        p,prepared=self.fixture()
        with patch.object(dispatch,'verify_acceptance',side_effect=ValueError('synthetic preparation failure')):
            self.assertEqual(dispatch.execute(prepared,TOKEN),1)
        x=read(Path(p['paths']['local_attempt'])/'activity_close.json')
        self.assertIn('synthetic preparation failure',x['first_error']);self.assertEqual(x['recovery'],'NOT_APPLICABLE')

    def test_malformed_plan_keeps_activity_before_output_creation(self):
        p,prepared=self.fixture();(prepared/'plan_DISABLED.json').write_text('{invalid synthetic json')
        self.assertEqual(dispatch.execute(prepared,TOKEN,transport_factory=lambda *_:self.fail('network boundary called')),1)
        x=read(prepared/'execution_activity_once.json')
        self.assertEqual(x['status'],'NOT_COMPLETE');self.assertIn('JSONDecodeError',x['first_error'])
        self.assertGreater(x['execution_activity_s'],0);self.assertEqual(x['recovery'],'NOT_APPLICABLE')
        self.assertFalse(Path(p['paths']['local_attempt']).exists())

    def test_qualification_deadline_blocks_next_connection(self):
        p,prepared=self.fixture();now=[0.];activity=dispatch.Activity(100.,now=lambda:now[0]);connected=[]
        def transport(*args):
            now[0]=7801.
            return SimpleNamespace(connect=lambda:connected.append(1),transport=SimpleNamespace(bounded=lambda f,*a:f()))
        with patch.object(dispatch,'Activity',return_value=activity),patch.object(dispatch,'verify_acceptance',return_value=None):
            self.assertEqual(dispatch.execute(prepared,TOKEN,transport_factory=transport),1)
        self.assertFalse(connected)
        self.assertIn('phase deadline',read(prepared/'execution_activity_once.json')['first_error'])

    def test_actual_recovery_shared_deadline_and_finalizer(self):
        p=read(PACKAGE/'plan_DISABLED.json');remote=self.root/'remote';w=remote/'w';o=remote/'outputs'
        w.mkdir(parents=True);o.mkdir();(w/'fixture.txt').write_text('artificial')
        write(w/'payload_manifest.json',{'fixture.txt':hashlib.sha256((w/'fixture.txt').read_bytes()).hexdigest()})
        write(o/'failure.json',dict(status='NOT_COMPLETE',raw_error='synthetic final worker failure',ledger=dict(post_seconds=7.,shared_used_s=3.),quota=None))
        write(o/'campaign_state.json',dict(ledger=dict(post_seconds=7.,shared_used_s=3.)))
        (remote/'run.exit').write_text('9')
        p['paths'].update(root=str(remote),workspace=str(w),outputs=str(o),manifest=str(w/'payload_manifest.json'),
            recovery=str(remote/'recovery'),local_recovered=str(self.root/'recovered'))
        p['runtime']=dict(cpu=0);attempt=self.root/'attempt';attempt.mkdir();write(attempt/'execution.json',p)
        class SFTP:
            def open(self,path):return open(path,'rb')
            def get(self,source,destination):shutil.copyfile(source,destination)
        def command(connection,cmd):
            completed=subprocess.run([sys.executable,'-B','-X','utf8','-c',dispatch.collector(p)],capture_output=True,text=True)
            self.assertEqual(completed.returncode,0,completed.stderr);return completed.stdout
        shared=SimpleNamespace(transport=SimpleNamespace(remote_exec=command));caps=[]
        def call(action,limit=150):caps.append(limit);return action()
        result=dispatch.recover(p,attempt,shared,None,SFTP(),dispatch.Activity(100.),9,call)
        self.assertEqual(result['status'],'NOT_COMPLETE')
        self.assertEqual(read(attempt/'recovery_receipt.json')['status'],'PASS')
        self.assertEqual(read(attempt/'report/summary.json')['failure']['raw_error'],'synthetic final worker failure')
        self.assertTrue(all(0<c<13200 for c in caps));self.assertEqual(len(list((remote/'recovery').glob('evidence.zip'))),1)

    def test_fixed_gate_has_no_efficiency_gate(self):
        p=read(PACKAGE/'plan_DISABLED.json');cells=p['cells'];byid={c['id']:c for c in cells}
        scores={ARMS[0]:0.,ARMS[1]:5.,ARMS[2]:10.,ARMS[3]:50.,'ALNS':20.}
        records=[dict(id=c['id'],status='COMPLETE',audit_complete=True,credited_seconds=60,accepted_after_deadline=0,U=scores[c['arm']]) for c in cells]
        def terminal(path):
            c=byid[Path(path).parent.name]
            return dict(final=dict(net_benefit_U=scores[c['arm']],quality_loss_value_U=1.,refrigeration_cost_U=2.,used_vehicles=10),
                distance_decomposition=dict(roundtrip_depot_km=3.,customer_internal_km=4.),iterations=1,history=[],
                split=dict(module=c['arm'],events=[],triggered=0,final_new_orders=[]))
        with patch('canonical_split_report.read',side_effect=terminal):
            result=development_decision(cells,records,accounting_closed=True,out=self.root)
            self.assertEqual(result['decision'],'DEVELOPMENT_CANDIDATE');self.assertFalse(result['efficiency_gate'])
            self.assertEqual(result['comparisons']['J_minus_C']['RC_positive_cases'],15)
            self.assertEqual(development_decision(cells,records[:-1],accounting_closed=True,out=self.root)['status'],'NOT_COMPLETE')
            scores[ARMS[3]]=0.
            for r in records:r['U']=scores[byid[r['id']]['arm']]
            self.assertEqual(development_decision(cells,records,accounting_closed=True,out=self.root)['decision'],'STOP_FIXED_RECIPE')

    def test_bounded_subprocess_timeout_is_not_success(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            subprocess.run([sys.executable,'-B','-X','utf8','-c','import time; time.sleep(1)'],timeout=.05,capture_output=True)

if __name__=='__main__':unittest.main()
