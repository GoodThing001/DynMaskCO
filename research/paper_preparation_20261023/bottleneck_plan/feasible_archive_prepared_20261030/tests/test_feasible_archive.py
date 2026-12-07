"""Symbolic-state regression of the actual archive and persistence interfaces."""
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

PREP = Path(__file__).resolve().parents[1]
PROJECT = PREP.parents[3]
sys.path.insert(0, str(PREP/'src'))
sys.path.insert(0, str(PROJECT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
sys.path.insert(0, str(PREP/'dependencies'))
from feasible_archive import Archive, member, canonical, distance, dense_ranks
from feasible_archive_io import CellJournal, read, write, append, binding, checked
from feasible_archive_execute import collector, job, stages
from feasible_archive_worker import matrix, quota_type


def score(value):
    return dict(net_benefit_U=value, independently_audited=True)


class Regression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=PREP/'regression')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def pool(self, arm='M', capacity=4):
        return Archive(arm, member(((1, 2), (3,)), score(10)), capacity)

    def test_capacity_one_trajectory_and_rng(self):
        import numpy as np
        for arm in ('Q', 'M'):
            a = self.pool(arm, 1); rng = np.random.default_rng(5100); expected = np.random.default_rng(5100)
            source_rng = np.random.default_rng(105100); state = copy.deepcopy(source_rng.bit_generator.state)
            best = 10; routes = ((1, 2), (3,))
            for candidate, value in [(((2, 1), (3,)), 9), (((1,), (2, 3)), 11), (((3, 2), (1,)), 11+1e-8)]:
                self.assertEqual(a.choose(source_rng).routes, routes)
                self.assertEqual(list(rng.choice(100,10,replace=False)),list(expected.choice(100,10,replace=False)))
                a.submit(candidate,score(value),audit=lambda _,v=value:score(v),deadline=1,now=lambda:0)
                if value>best+1e-7:best=value;routes=candidate
                self.assertEqual(a.best.value,best);self.assertEqual(a.members[0].routes,routes)
            self.assertEqual(state, source_rng.bit_generator.state)

    def test_vehicle_permutation_and_direction(self):
        self.assertEqual(canonical(((1,2),(3,))),canonical(((3,),(1,2))))
        self.assertNotEqual(canonical(((1,2),(3,))),canonical(((2,1),(3,))))
        self.assertEqual(distance(canonical(((1,2),(3,))),canonical(((3,),(1,2)))),0)
        self.assertGreater(distance(canonical(((1,2),(3,))),canonical(((2,1),(3,)))),0)

    def test_best_protection_and_under_capacity(self):
        a=self.pool(capacity=2)
        for route,value in [(((2,1),(3,)),9),(((1,3),(2,)),8),(((3,1),(2,)),7)]:
            a.submit(route,score(value),audit=lambda _,v=value:score(v),deadline=1,now=lambda:0)
            self.assertLessEqual(len(a.members),2);self.assertIn(a.best,a.members);self.assertEqual(a.best.value,10)
        b=self.pool(capacity=4);b.submit(((2,1),(3,)),score(1),audit=lambda _:score(1),deadline=1,now=lambda:0)
        self.assertEqual(len(b.members),2)

    def test_M_equal_distance_and_quality_tie(self):
        a=Archive('M',member(((1,2,3),),score(10)),2)
        for routes in (((2,3,1),),((3,1,2),)):
            a.submit(routes,score(9),audit=lambda _:score(9),deadline=1,now=lambda:0)
        self.assertEqual(sorted(m.routes for m in a.members),[ ((1,2,3),),((2,3,1),) ])

    def test_actual_fixed_execution_config(self):
        from feasible_archive_worker import check_config
        plan=read(PREP/'execution_DRAFT.json')
        self.assertEqual(check_config(plan),'PASS_FEASIBLE_ARCHIVE_CONFIG')
        plan['numerical']['topk']=9
        with self.assertRaises(ValueError):check_config(plan)

    def test_ties_and_fixed_order(self):
        self.assertEqual(dense_ranks([4,4,1]),[0,0,1])
        a=self.pool('Q',2)
        for routes in [((3,1),(2,)),((1,3),(2,)),((2,3),(1,))]:
            a.submit(routes,score(10),audit=lambda _:score(10),deadline=1,now=lambda:0)
        self.assertEqual([m.key for m in a.members], sorted(m.key for m in a.members))
        self.assertEqual([m.key for m in a.members],sorted([canonical(((1,2),(3,))),canonical(((3,1),(2,))),canonical(((1,3),(2,))),canonical(((2,3),(1,)))])[:2])

    def test_shared_audit_policy_current_member_only(self):
        for arm in ('Q','M','M-D'):
            a=self.pool(arm,2);calls=[]
            def audit(routes):calls.append(routes);return score(9)
            a.submit(((3,),(1,2)),score(10),audit=audit,deadline=1,now=lambda:0)
            self.assertEqual(calls,[])
            a.submit(((2,1),(3,)),score(9),audit=audit,deadline=1,now=lambda:0)
            self.assertEqual(len(calls),1)

    def test_late_audit_and_output_never_commit(self):
        for late_stage in ('audit','output'):
            a=self.pool();t=[0]
            def audit(_):
                if late_stage=='audit':t[0]=2
                return score(100)
            def emit(_):
                if late_stage=='output':t[0]=2
            r=a.submit(((2,1),(3,)),score(100),audit=audit,deadline=1,now=lambda:t[0],emit=emit)
            self.assertEqual(r['status'],'LATE');self.assertEqual(a.best.value,10);self.assertEqual(len(a.members),1)

    def test_untrusted_score_rejected(self):
        with self.assertRaises(ValueError):member(((1,),),dict(net_benefit_U=1))
        a=self.pool()
        with self.assertRaises(ValueError):a.submit(((2,1),(3,)),score(20),audit=lambda _:score(21),deadline=1,now=lambda:0)
        self.assertEqual(a.best.value,10)

    def test_real_writes_progress_append_and_no_overwrite(self):
        out=self.root/'outputs';j=CellJournal(out);cell=matrix()[0]
        j.begin(cell);j.complete(cell,dict(status='COMPLETE'))
        with self.assertRaises(ValueError):j.begin(cell)
        with self.assertRaises(FileExistsError):CellJournal(out)
        self.assertEqual(len((out/'progress.jsonl').read_text().splitlines()),2)
        self.assertEqual(read(out/'state.json')['completed'],[cell['id']])

    def test_failure_persisted_no_next_start(self):
        j=CellJournal(self.root/'outputs');j.begin(matrix()[0]);j.fail('symbolic failure')
        with self.assertRaises(ValueError):j.begin(matrix()[1])
        self.assertEqual(read(self.root/'outputs/state.json')['status'],'NOT_COMPLETE')

    def test_actual_quota_strict_independent_and_remaining_child(self):
        limits=dict(prep_strict=10,core_strict=20,post_closing_strict=10,independent=30,total=70,cell_core_strict=6,rebuild_strict=10,forward_attempts=2)
        q=quota_type()({},limits=limits);q.mode('prep');q.route(3);q.mode('online');q.begin_cell('x')
        q.route(4);q.independent_route(9)
        self.assertEqual(q.cell_requests,4);self.assertEqual(q.snapshot()['independent'],9)
        q.end_cell();allocation=q.child_request('y');self.assertEqual(allocation['limits']['core_strict'],16)
        self.assertEqual(allocation['limits']['independent'],21);self.assertEqual(allocation['limits']['total'],54)
        q.merge_child('y',dict(core_strict=2,post_closing_strict=1,independent=3,total=6,logical_cells={'y':2},operations={}))
        with self.assertRaises(ValueError):q.merge_child('y',dict())
        self.assertEqual(q.snapshot()['total'],22)

    def test_nonzero_real_subprocess_blocks_pack_download_report(self):
        calls=[]
        with self.assertRaises(subprocess.CalledProcessError):
            stages(lambda: checked([sys.executable,'-B','-c','raise SystemExit(19)']),
                lambda:calls.append('pack'),lambda:calls.append('download'),lambda:calls.append('report'))
        self.assertEqual(calls,[])

    def test_real_collector_w_and_matching_manifest(self):
        root=self.root;w=root/'w';o=root/'outputs';w.mkdir();o.mkdir()
        (w/'module.py').write_text('symbolic source\n');(o/'history.json').write_text('["symbolic"]')
        write(w/'payload_manifest.json',{'module.py':hashlib.sha256((w/'module.py').read_bytes()).hexdigest()},new=True)
        plan=dict(paths={k:str(v).replace('\\','/') for k,v in dict(root=root,workspace=w,outputs=o,manifest=w/'payload_manifest.json',recovery=root/'recovery').items()})
        code=collector(plan)
        result=checked([sys.executable,'-B','-c',code],capture_output=True,text=True)
        self.assertEqual(json.loads(result.stdout)['status'],'PASS')
        with zipfile.ZipFile(root/'recovery/evidence.zip') as z:self.assertIn('outputs/history.json',z.namelist())

    def test_binding_and_lf_job(self):
        p=dict(paths=dict(root='/r',workspace='/r/w',outputs='/r/outputs',manifest='/r/w/payload_manifest.json',recovery='/r/recovery'),
            runtime=dict(cpu=2,gpu_index=1),worker_deadline_utc=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat())
        self.assertEqual(binding(p)['manifest'],'/r/w/payload_manifest.json')
        script=job(p,'/server/python');self.assertNotIn('\r',script);self.assertTrue(script.endswith('\n'))
        self.assertIn('exit "$rc"',script);self.assertIn('/r/w/',script);self.assertNotIn('/r/workspace/',script)

    def test_actual_json_list_dict_optional_runtime(self):
        write(self.root/'list.json',matrix(),new=True);write(self.root/'object.json',dict(runtime=None),new=True)
        self.assertIsInstance(read(self.root/'list.json'),list)
        self.assertIsNone(read(self.root/'object.json')['runtime'])
        self.assertEqual(len(read(self.root/'list.json')),60)

    def test_locked_matrix_pairing_rotation_and_no_formal_seeds(self):
        rows=matrix();self.assertEqual(len({r['id'] for r in rows}),60)
        self.assertEqual({r['seed'] for r in rows},{5100,5101,5102})
        for block in range(12):
            selected=[r for r in rows if r['block']==block]
            self.assertEqual(len(selected),5);self.assertEqual({r['arm'] for r in selected},{'B','Q','M','M-D','ALNS'})

    def test_report_uses_cells_and_reconstructs_receipts(self):
        from feasible_archive_report import report
        raw=self.root/'raw';raw.mkdir();(raw/'cells').mkdir()
        totals=dict(prep_strict=2,core_strict=3,post_closing_strict=4,independent=5,forward_attempts=1)
        zero={k:0 for k in totals};contexts=[]
        for i,case in enumerate(('r101','r201','rc101','rc201')):
            cost=dict(zero,prep_strict=2 if i==0 else 0)
            append(raw/'receipts.jsonl',dict(kind='integration',case=case,cost=cost))
            contexts.append(dict(case=case,counts=dict(route_requests=cost['prep_strict'],direct_model_requests=0,online_independent_routes=0,forward_attempts=0)))
        write(raw/'integration.json',dict(status='PASS_4_CONTEXTS_8_REBUILDS',contexts=contexts),new=True)
        write(raw/'independent_verification.json',dict(status='PASS_REQUIRED_STATES',routes=3),new=True)
        for i in range(3):append(raw/'independent_verification_routes.jsonl',dict(max_absolute_error=0))
        append(raw/'receipts.jsonl',dict(kind='post',cost=dict(zero,post_closing_strict=3,independent=3)))
        write(raw/'completion.json',dict(status='NUMERICAL_COMPLETE_PENDING_DELIVERY',quota=totals,
            ledger=dict(offline_rebuilds_complete=8),audit=dict(status='PASS_REQUIRED_STATES')),new=True)
        write(raw/'state.json',dict(starts=60,completed=[c['id'] for c in matrix()]),new=True)
        for i,cell in enumerate(matrix()):
            value=100+(30 if cell['arm']=='M' else 10 if cell['arm']=='Q' else 0)
            final=dict(net_benefit_U=value,quality_loss_value_U=2,distance_km=3,
                refrigeration_cost_U=4,used_vehicles=1,equivalent_loss_cost_U=9,independently_audited=True)
            cost=dict(zero,core_strict=3,post_closing_strict=1,independent=2,forward_attempts=1) if i==0 else dict(zero)
            append(raw/'receipts.jsonl',dict(kind='cell',id=cell['id'],cost=cost))
            counts=dict(route_requests=4 if i==0 else 0,direct_model_requests=0,online_independent_routes=2 if i==0 else 0,forward_attempts=1 if i==0 else 0)
            write(raw/'cells'/(cell['id']+'.json'),dict(cell,final=final,failure=None,selected_incumbent_in_budget=True,
                history=[dict(elapsed_s=0.1,score=final)],counts=counts,quota=dict(cell_core_strict=3 if i==0 else 0),cost=cost,timing={}),new=True)
        plan=read(PREP/'execution_DRAFT.json')
        result=report(raw,self.root/'report',identities_passed=True,within_budget=True,plan=plan)
        self.assertEqual(result['decision'],'PASS_FEASIBLE_ARCHIVE_RULE');self.assertEqual(result['means']['M-B'],30)
        self.assertTrue(result['accounting_closed'])
        late=report(raw,self.root/'late_report',identities_passed=True,within_budget=True,plan=plan,budget_check=lambda:False)
        self.assertEqual(late['status'],'NOT_COMPLETE')
        (raw/'diagnostics').mkdir();write(raw/'diagnostics/cell_unknown_usage.json',dict(status='UNKNOWN'),new=True)
        unknown=report(raw,self.root/'unknown_report',identities_passed=True,within_budget=True,plan=plan)
        self.assertFalse(unknown['accounting_closed']);self.assertEqual(unknown['status'],'NOT_COMPLETE')

    def test_actual_cli_unauthorized_stops_before_any_creation(self):
        target=self.root/'attempt'
        result=subprocess.run([sys.executable,'-B',str(PREP/'src/feasible_archive_execute.py'),
            '--prepared',str(PREP),'--project',str(PROJECT),'--attempt',str(target),
            '--short',str(self.root/'short'),'--authorized','DRAFT'],capture_output=True)
        self.assertNotEqual(result.returncode,0);self.assertFalse(target.exists())


if __name__=='__main__':unittest.main(verbosity=2)
