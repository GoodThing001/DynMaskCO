"""Abstract logits/labels only; no customer instances or physical parameters."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from training_signal import metrics, diagnostic_batch
from experiment_scope import Scope, restricted_scope, require_operation, ScopeViolation


class SignalTests(unittest.TestCase):
    def test_forbidden_operations(self):
        s=Scope('signal-test',frozenset({(0,'train','r101')}),frozenset({'infer'}))
        with restricted_scope(s):
            require_operation('infer')
            for op in ('initialize','search','train','warmup'):
                with self.assertRaises(ScopeViolation):require_operation(op)

    def test_out_of_scope_rejected_before_reader(self):
        from profit_core import ProfitTask
        s=Scope('signal-test',frozenset({(0,'train','r101')}),frozenset({'infer'}))
        with restricted_scope(s),patch('profit_core.load_original') as reader:
            with self.assertRaises(ScopeViolation):ProfitTask('c205',fold=0,role='validation')
            reader.assert_not_called()

    def test_uniform_logits_and_additive_contribution(self):
        targets = np.eye(6, dtype=np.float32); weights = np.array([0,1,1,1,1,1.])
        groups = {'masked':np.array([0,1,1,0,0,0], bool),
                  'visible_boundary':np.array([0,0,0,1,0,0], bool),
                  'visible_internal':np.array([0,0,0,0,1,1], bool)}
        r = metrics(np.zeros((6,6)), targets, weights, groups)
        self.assertAlmostEqual(r['total_loss'], np.log(6))
        self.assertAlmostEqual(sum(g['loss_share'] for g in r['groups']), 1)
        self.assertAlmostEqual(r['groups'][0]['loss_share'], .4)

    def test_singleton_two_edges_share_one_neighbor_recall(self):
        targets = np.zeros((4,4)); targets[1,0]=1
        g = {'masked':np.array([0,1,0,0],bool)}
        r=metrics(np.zeros((4,4)),targets,np.array([0,1,0,0]),g)
        self.assertEqual(r['groups'][0]['recall_at2'],1)
        self.assertEqual(r['groups'][0]['recall_at8'],1)

    def test_groups_partition_and_labels_never_forwarded(self):
        target=np.zeros((6,6),np.float32)
        for a,b in ((0,1),(1,2),(2,3),(3,4),(4,5),(5,0)):
            target[a,b]=1;target[b,a]=1
        target/=target.sum(1,keepdims=True)
        adj=(target>0).astype(np.float32);adj[2,:]=0;adj[:,2]=0
        f=np.zeros((1,6,16),np.float32);f[0,:,10]=1;f[0,2,10]=0
        batch=dict(features=f,adjacency=adj[None],timestep=np.zeros(1),targets=target[None],row_weights=np.array([[0,1,1,1,1,1.]]))
        with patch('training_signal.partial_batch',return_value=(batch,())):
            inp,targets,weights,g=diagnostic_batch(SimpleNamespace(),(),[2])
        self.assertEqual(set(inp),{'features','adjacency','timestep'})
        self.assertEqual(np.where(g['masked'])[0].tolist(),[2])
        self.assertEqual(np.where(g['visible_boundary'])[0].tolist(),[1,3])
        self.assertEqual(np.where(g['visible_internal'])[0].tolist(),[4,5])

    def test_empty_group(self):
        r=metrics(np.zeros((2,2)),np.eye(2),np.array([0,1]),{'empty':np.zeros(2,bool),'masked':np.array([0,1],bool)})
        self.assertIsNone(r['groups'][0]['mean_ce'])

    def test_large_logits_stable(self):
        r=metrics(np.array([[10000.,9999.],[9999.,10000.]]),np.eye(2),np.array([0,1]),{'masked':np.array([0,1],bool)})
        self.assertAlmostEqual(r['total_loss'],np.log1p(np.exp(-1)))

    def test_uniform_shift_invariance(self):
        args=(np.eye(3),np.array([0,1,1]),{'masked':np.array([0,1,1],bool)})
        x=np.arange(9).reshape(3,3)
        self.assertEqual(metrics(x,*args),metrics(x+1000,*args))
