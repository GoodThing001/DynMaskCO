"""Pure decision, deadline and logging checks; no customer instance is constructed."""
from pathlib import Path
import sys
import os
import unittest
from unittest.mock import patch,Mock
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import completion_lookahead_repair as new
from completion_lookahead_worker import Quota,matrix,alns_environment

class Check(unittest.TestCase):
    def prefix(self,step,gap=1.,position=2.):
        return new.Prefix(step,((9,),),(1,2,3),1,(4.,0,0,(1,9)),2,(3.,0,1,(9,2)),gap,(2.,1,0,(1,)),position)
    def test_01_customer_min_gap_earliest(self):
        p=[self.prefix(0,2),self.prefix(1,.5),self.prefix(2,.5)]
        self.assertEqual(new.choose_prefix(p,'customer').step,1)
    def test_02_position_gap_independent(self):
        p=[self.prefix(0,1,3),self.prefix(1,2,.1)]
        self.assertEqual(new.choose_prefix(p,'position').step,1)
    def test_03_apply_preserves_prefix_and_no_alias(self):
        p=self.prefix(0);routes,pending=new.apply(p.routes,p.pending,2,p.second_customer_option)
        self.assertEqual(routes,((9,2),));self.assertEqual(pending,(1,3));self.assertEqual(p.routes,((9,),))
    def test_04_append_singleton(self):
        p=self.prefix(0);r,pending=new.apply(p.routes,p.pending,1,p.second_position)
        self.assertEqual(r,((9,),(1,)));self.assertEqual(pending,(2,3))
    def test_05_base_improvement_skips_all_branches(self):
        task=Mock();task.evaluate.return_value={'net_benefit_U':0.}
        with patch.object(new,'trace_repair',return_value=(((1,),),[self.prefix(0)],{'net_benefit_U':2.})),patch.object(new,'complete_alternative') as branch:
            result,count=new.repair_with_completion_lookahead(task,((9,),),(),(),None,1e10,'R2',(None,None),now=lambda:1.)
            branch.assert_not_called();self.assertEqual(count['base_improves'],1)
    def test_06_branches_from_original_prefix_and_complete_U_ties(self):
        task=Mock();task.evaluate.side_effect=[{'net_benefit_U':10.},{'net_benefit_U':11.},{'net_benefit_U':11.+.5e-7}]
        p=self.prefix(0);base=((1,),);calls=[]
        def branch(task,prefix,kind,*args):calls.append((prefix,kind));return ((2,),) if kind=='customer' else ((3,),)
        with patch.object(new,'trace_repair',return_value=(base,[p],{'net_benefit_U':9.})),patch.object(new,'complete_alternative',side_effect=branch):
            r,count=new.repair_with_completion_lookahead(task,((9,),),(),(),None,1e10,'R2',(None,None),now=lambda:1.)
        self.assertEqual(r,((2,),));self.assertEqual([v[0] for v in calls],[p,p]);self.assertEqual(count['branch_beats_source'],1)
    def test_07_unfinished_never_gets_score(self):
        from profit_search import BudgetExpired
        task=Mock();task.evaluate.return_value={'net_benefit_U':10.};events=[]
        with patch.object(new,'trace_repair',return_value=(((1,),),[self.prefix(0)],{'net_benefit_U':9.})),patch.object(new,'complete_alternative',side_effect=BudgetExpired()):
            r,count=new.repair_with_completion_lookahead(task,((9,),),(),(),None,1e10,'R1',(None,None),emit=events.append,now=lambda:1.)
        self.assertEqual(r,((1,),));self.assertEqual(count['unfinished_branches'],1);self.assertIsNone(events[-2]['score'])
    def test_08_late_complete_cannot_win(self):
        from profit_search import BudgetExpired
        task=Mock();task.evaluate.side_effect=[{'net_benefit_U':10.},{'net_benefit_U':100.}]
        clock=[1.]
        def branch(*args):clock[0]=3.;return ((2,),)
        with patch.object(new,'trace_repair',return_value=(((1,),),[self.prefix(0)],{'net_benefit_U':9.})),patch.object(new,'complete_alternative',side_effect=branch),patch('profit_search.check_time',lambda _:None):
            r,count=new.repair_with_completion_lookahead(task,((9,),),(),(),None,2.,'R1',(None,None),now=lambda:clock[0])
        self.assertEqual(r,((1,),))
    def test_09_Q_rng_does_not_touch_removed_stream(self):
        removed=np.random.default_rng(4300);same=np.random.default_rng(4300)
        p=[self.prefix(i,i+.1) for i in range(4)]
        new.choose_prefix(p,'customer',True,np.random.default_rng(14300))
        np.testing.assert_array_equal(removed.choice(100,10,False),same.choice(100,10,False))
    def test_10_quota_no_borrow(self):
        q=Quota({});q.core=400000000
        with self.assertRaises(RuntimeError):q.route()
        q.phase='closing';q.route();self.assertEqual(q.post_requests,1)
        with self.assertRaises(RuntimeError):q.require_core()
    def test_11_matrix_identity(self):
        a=matrix('R1');b=matrix('R2');f=matrix('R1',True)
        self.assertEqual([len(a),len(b),len(f)],[48,48,36]);self.assertEqual([r['arm'] for r in a[:4]],['B','Q','R','ALNS'])
        self.assertEqual([r['arm'] for r in b[:4]],['R','ALNS','B','Q']);self.assertEqual({r['seed'] for r in f},{4400,4401,4402})
    def test_12_real_json_logger_preserves_path_and_null(self):
        from contextual_removal_worker import jsonl,read
        out=Path(os.environ['COMPLETION_TEST_SCRATCH']);out.mkdir(parents=True,exist_ok=True)
        path=out/'paths.jsonl';path.write_text('',encoding='utf-8');jsonl(path,dict(kind='unfinished',score=None))
        import json
        self.assertIsNone(json.loads(path.read_text())['score'])
    def test_13_actual_child_receives_scope_before_instance_IO(self):
        import subprocess,json
        out=Path(os.environ['COMPLETION_TEST_SCRATCH']);out.mkdir(parents=True,exist_ok=True)
        (out/'scope.json').write_text(json.dumps(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='data-free-child',
            allowed=[dict(fold=0,role='train',case='r101')],operations=['search'])),encoding='utf-8')
        env=alns_environment(dict(workspace=str(out)))
        code="import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parents[1]/'static_profit'))+");from experiment_scope import require_case,require_operation;require_case('r101',0,'train');require_operation('search');print('PASS_SCOPE_BEFORE_INSTANCE_READ')"
        done=subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True,timeout=10)
        self.assertEqual(done.returncode,0,done.stderr);self.assertIn('PASS_SCOPE_BEFORE_INSTANCE_READ',done.stdout)
        self.assertEqual(env['CUDA_VISIBLE_DEVICES'],'');self.assertEqual(env['JAX_PLATFORMS'],'cpu')

if __name__=='__main__':unittest.main()
