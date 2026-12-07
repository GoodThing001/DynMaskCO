"""Data-free tests of sequential support, policy gradients and recorders."""
from contextlib import ExitStack
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import terminal_sequence_policy as policy
from terminal_sequence_accounting import Quota
from terminal_sequence_worker import policy_call
from action_calibration_search import Meter,audited_offer
from action_calibration_mechanism_v2 import Provider
import completion_lookahead_accounting as accounting
import profit_core
from profit_search import repair as original_repair,BudgetExpired
from timed_search import SearchClock
from experiment_scope import Scope,restricted_scope

OUT=Path(os.environ['TERMINAL_SEQUENCE_TEST_OUT'])


class TableTask:
    """Abstract score/feature rows have no coordinates or physical route solver."""
    role='train'
    def __init__(self):
        self.ins=dict(nodes=[[0,None,None,0,10,210,0],[1,None,None,100,30,170,5],
            [2,None,None,200,40,180,7],[3,None,None,300,50,190,9]])
        self.c=dict(money=dict(distance_U_per_km=1));self.model=SimpleNamespace(price=2.,route=self.direct)
        self.route=lru_cache(maxsize=100)(self.direct);self.queried=[]
    def direct(self,route):
        assert route
        self.queried.append(tuple(route))
        value=sum(2*self.ins['nodes'][i][3] for i in route)-len(route)**2
        return SimpleNamespace(feasible=True,net_benefit=value,quality_loss_value=float(len(route)),
            distance=float(len(route)),refrigeration_cost=float(len(route)**2-2*len(route)))
    def evaluate(self,routes,*,audit=False):
        return dict(net_benefit_U=sum(self.route(tuple(r)).net_benefit for r in routes),independently_audited=audit)
    def initial(self):return ((1,2,3),)
    def identity(self):return dict(data_free=True)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUT.mkdir(parents=True,exist_ok=True)
        cls.scope=Scope('data-free-terminal-policy',frozenset({(0,'train','r101')}),frozenset({'search','train','infer','initialize','warmup'}))

    def setUp(self):
        self.guard=restricted_scope(self.scope);self.guard.__enter__()

    def tearDown(self):self.guard.__exit__(None,None,None)

    def test_dynamic_support_and_feature_schema(self):
        task=TableTask();H=np.arange(16,dtype=float).reshape(4,4)/10
        actions,x=policy.support(task,[(3,)],[1,2],H,0,math.inf,{})
        self.assertEqual(x.shape,(len(actions),24));self.assertLessEqual(len(actions),4)
        self.assertEqual([(a['customer'],a['choice_rank']) for a in actions],sorted((a['customer'],a['choice_rank']) for a in actions))
        self.assertEqual(sum(a['is_B'] for a in actions),1)
        for a,row in zip(actions,x):
            self.assertEqual(row[6],a['choice_rank']);self.assertEqual(row[7],int(a['is_B']))
            self.assertAlmostEqual(row[16],(task.ins['nodes'][a['customer']][4]-10)/200)
            self.assertAlmostEqual(row[18],task.ins['nodes'][a['customer']][6]/200)
            self.assertAlmostEqual(row[0],sum(row[1:4]))
        chosen=actions[int(np.flatnonzero(x[:,7])[0])];routes=[(3,)]
        if chosen['rid']==len(routes):routes.append(chosen['new_route'])
        else:routes[chosen['rid']]=chosen['new_route']
        pending=[i for i in (1,2) if i!=chosen['customer']]
        next_actions,y=policy.support(task,routes,pending,H,1,math.inf,{})
        self.assertTrue(all(a['customer']==pending[0] for a in next_actions));self.assertTrue(np.all(y[:,14]==.1))
        self.assertNotIn((),task.queried)

    def test_singleton_and_zero_policy_equals_original_B(self):
        task=TableTask();H=np.zeros((4,4));p=policy.initialize(9100);before=np.random.default_rng(42).bit_generator.state
        for partial,removed in (([(3,)],[1,2]),([],[1,2,3])):
            with restricted_scope(self.scope):base=original_repair(task,partial,removed,heatmap=H,implementation='vectorized',fallback=False)
            record={};new,_=policy.repair(task,partial,removed,H,p,record=record)
            self.assertEqual(base,new);self.assertTrue(all(s['action']['is_B'] for s in record['steps']))
            for s in record['steps']:self.assertEqual(s['selected'],next(i for i,a in enumerate(s['support']) if a['is_B']))
        self.assertEqual(before,np.random.default_rng(42).bit_generator.state)
        self.assertNotIn((),task.queried)

    def test_analytic_gradient_and_advantage_sign(self):
        rng=np.random.default_rng(2);p=policy.initialize(9100);p['w2'][:]=rng.normal(0,.1,32)
        x=rng.normal(0,.2,(4,24));x[:,7]=[0,1,0,0];trajectory=[[dict(x=x,selected=2),dict(x=x*.9,selected=0)]]
        loss,g=policy.sequence_loss_gradient(p,trajectory,[1.3])
        for k,index in (('w1',(2,3)),('b1',(4,)),('w2',(5,)),('b2',(0,))):
            epsilon=1e-6;old=p[k][index]
            p[k][index]=old+epsilon;plus=policy.sequence_loss_gradient(p,trajectory,[1.3])[0]
            p[k][index]=old-epsilon;minus=policy.sequence_loss_gradient(p,trajectory,[1.3])[0];p[k][index]=old
            self.assertAlmostEqual(g[k][index],(plus-minus)/(2*epsilon),places=6)
        _,negative=policy.sequence_loss_gradient(p,trajectory,[-1.3])
        for k in policy.KEYS:np.testing.assert_allclose(negative[k],-g[k],atol=1e-12)
        changed={k:v-1e-5*g[k] for k,v in p.items()}
        self.assertLess(policy.sequence_loss_gradient(changed,trajectory,[1.3])[0],loss)

    def test_sampling_probabilities_and_sequence_log_probability(self):
        p=policy.initialize(9101);p['w2'][:]=np.linspace(-.1,.1,32)
        task=TableTask();record={};uniforms=np.array([.13,.81,.4])
        _,trajectory=policy.repair(task,[],[1,2,3],np.zeros((4,4)),p,training=True,uniforms=uniforms,record=record)
        for t,step in enumerate(trajectory):
            probabilities,logp,_=policy.forward(p,step['x'])
            selected=min(int(np.searchsorted(np.cumsum(probabilities),uniforms[t],side='right')),len(probabilities)-1)
            self.assertEqual(step['selected'],selected)
            self.assertAlmostEqual(record['steps'][t]['selected_log_probability'],logp[selected])
        loss,_=policy.sequence_loss_gradient(p,[trajectory],[2.])
        self.assertAlmostEqual(loss,-2*record['log_probability_sum'])

    def test_shuffle_and_rng_pairing(self):
        a=np.arange(8,dtype=float)-3;np.testing.assert_array_equal(policy.shuffled_advantages(a),[-2,-3,0,-1,2,1,4,3])
        p=policy.initialize(9100);same=policy.initialize(9100)
        for k in policy.KEYS:np.testing.assert_array_equal(p[k],same[k])
        env_a=np.random.default_rng(19100);env_b=np.random.default_rng(19100)
        action_a=np.random.default_rng(39100);action_b=np.random.default_rng(39100)
        for _ in range(3):
            np.testing.assert_array_equal(env_a.choice(256,2,False),env_b.choice(256,2,False))
            np.testing.assert_array_equal(action_a.random((8,10)),action_b.random((8,10)))

    def test_export_optimizer_and_rng_reload(self):
        p=policy.initialize(9100);state=policy.adam_state(p);rng=np.random.default_rng(22)
        gradient={k:np.ones_like(v)*.1 for k,v in p.items()};policy.adam_update(p,state,gradient)
        path=OUT/'checkpoint_fixture.npz';policy.checkpoint(path,p,state,dict(env_rng=rng.bit_generator.state))
        q,other,meta=policy.load_checkpoint(path)
        for k in policy.KEYS:
            np.testing.assert_array_equal(p[k],q[k]);np.testing.assert_array_equal(state['m'][k],other['m'][k])
        self.assertEqual(other['step'],1);restored=np.random.default_rng();restored.bit_generator.state=meta['env_rng']
        np.testing.assert_array_equal(rng.random(10),restored.random(10))

    def test_deadline_and_actual_incumbent_recorder(self):
        with self.assertRaises(BudgetExpired):policy.repair(TableTask(),[],[1],np.zeros((4,4)),policy.initialize(1),deadline=0)
        task=TableTask();now=[0.];clock=SearchClock(task,60,now=lambda:now[0]);clock.initialize()
        events=[];now[0]=61
        self.assertFalse(audited_offer(clock,((1,),(2,),(3,)),1,events.append))
        folder=OUT/'persistence';folder.mkdir(exist_ok=True);(folder/'diagnostics').mkdir(exist_ok=True)
        q=Quota({});meter=Meter();q.mode('prep')
        accounting.persist_child(folder,dict(id='fixture'),q,clock,meter,status='FAILED',error='data-free stop')
        saved=json.loads((folder/'diagnostics/fixture_child_state.json').read_text())
        self.assertEqual(saved['history'],clock.events);self.assertEqual(saved['error'],'data-free stop')

    def test_new_pools_and_actual_provider_stage(self):
        import sys
        q=Quota({});q.mode('prep');q.begin_rebuild('abstract');q.route(7)
        self.assertEqual(q.prep,7);self.assertEqual(q.core,0)
        with self.assertRaisesRegex(RuntimeError,'rebuild strict cap'):q.route(50000)
        q=Quota({});q.mode('prep');task=TableTask();meter=Meter()
        with ExitStack() as stack:
            accounting.instrument(task,q,meter,stack)
            stack.enter_context(patch.object(profit_core,'partial_batch',lambda *a:({},None)))
            stack.enter_context(patch.dict(sys.modules,{'profit_neural':SimpleNamespace(predict=lambda *a:np.zeros((3,3)))}))
            Provider('B',object(),q,meter).heatmap(task,((1,2,3),),(1,),'maskco_base',0)
        self.assertEqual(q.forwards,1);self.assertEqual(q.domain,'prep');self.assertEqual(q.phase,'core')
        q.route(9);q.mode('online');q.begin_cell('online');q.route(11);q.end_cell()
        request=q.child_request('ALNS')
        self.assertEqual(request['limits']['core_strict'],600000000-11)
        self.assertEqual(request['limits']['total'],816000000-20)
        self.assertEqual(q.snapshot()['prep_strict'],9)


if __name__=='__main__':unittest.main()
