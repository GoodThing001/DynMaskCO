"""Only the new numerical-worker integration contracts; all data are mocks."""
import inspect
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

import jax
import jax.numpy as jnp
import numpy as np

import economic_action_runtime as runtime
import economic_action_study_worker as worker
from economic_action_readout import identity_parameters, build_pair_targets, action_loss
from action_calibration_search import Meter


def cases_for_admission():
    return {c: {a: dict(action_regret_U={'B':10.,'Q':6.,'T':2.,'S':8.}[a], no_feasible_shortlist=0)
                for a in runtime.ARMS} for c in runtime.CASES}


class IntegrationTests(unittest.TestCase):
    def test_weight_loader_never_restores_old_optimizer(self):
        import profit_core as core
        import profit_neural as neural
        import experiment_scope
        from flax import nnx
        record = dict(steps=1440, model=dict(seed=2000,variant='maskco_base'),
            files={'weights.npz':'weights','optimizer.npz':'not_read'}, feature_schema=core.SCHEMA,
            model_sha256='config', research_lock_sha256='freeze')
        cp = dict(remote_directory='mock_checkpoint',metadata_sha256='metadata',files=record['files'])
        seen=[]
        def digest(path):
            path=Path(path);seen.append(path.name)
            if path.name=='checkpoint.json':return 'metadata'
            if path.name=='weights.npz':return 'weights'
            return 'config' if path==core.CONFIG else 'freeze'
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]/'results') as directory, patch.object(core,'digest',side_effect=digest), \
             patch.object(experiment_scope,'checkpoint_metadata',return_value=record), \
             patch.object(neural,'ProfitMaskCO',return_value=SimpleNamespace()) as constructor, \
             patch.object(nnx,'state',return_value={}), patch.object(nnx,'update'), \
             patch.object(neural,'load_tree',return_value={}) as loader, \
             patch.object(neural,'parameter_digest',return_value='frozen'), \
             patch.object(neural,'load_checkpoint',side_effect=AssertionError('optimizer restore')):
            runtime.load_frozen({'checkpoint_reference':cp},Path(directory))
            self.assertEqual(loader.call_args.args[0].name,'weights.npz')
            self.assertNotIn('optimizer.npz',seen)
            constructor.assert_called_once()

    def test_padding_keeps_the_actual_pair_loss(self):
        rows=[dict(kind='existing',feasible=True,delta_U=u,customer=2,route_id=0,position=j,a=a,b=b)
              for j,(a,b,u) in enumerate(((0,1,20.),(1,0,5.)))]
        pairs=build_pair_targets(rows,context_index=0)
        z=jnp.array([[1.,0.],[0.,1.],[1.,2.]])
        from economic_action_readout import logits_from_cache
        logits=logits_from_cache(z,identity_parameters(2))
        self.assertAlmostEqual(float(action_loss(logits,pairs)),float(action_loss(logits,runtime.padded_pairs(pairs,7))),places=6)

    def test_p1_requires_every_gate_not_only_positive_mean(self):
        values=cases_for_admission()
        self.assertTrue(runtime.p1_admission(values,True)['passed'])
        values['r101']['T']['action_regret_U']=11.
        self.assertFalse(runtime.p1_admission(values,True)['passed'])
        self.assertFalse(runtime.p1_admission(cases_for_admission(),False)['passed'])

    def test_provider_keeps_B_and_selects_only_the_other_label_group(self):
        import profit_core as core
        calls=[]
        class Inference:
            def forward(self,inputs,parameters=None):
                calls.append(parameters);return np.zeros((3,3),np.float32)
            def sync(self):pass
        quota=SimpleNamespace(require_core=lambda:None,forward=lambda:None)
        heads={(a,g):a+'_'+g for a in ('Q','T','S') for g in ('R','RC')}
        task=SimpleNamespace(ins={'name':'r101'})
        with patch.object(core,'partial_batch',return_value=({},())):
            for arm in runtime.ARMS:
                provider=worker.ReadoutProvider(arm,dict(inference=Inference(),heads=heads),quota,Meter())
                provider.heatmap(task,(),(),'maskco_base',0)
        self.assertEqual(calls,[None,'Q_RC','T_RC','S_RC'])
        source=inspect.getsource(worker.solve)
        self.assertIn("index_class(original, 'B', None, meter)",source)

    def test_p2_summary_keeps_cost_and_stability_gates(self):
        results=[]
        for regime in ('fixed32','wall60'):
            for case in runtime.CASES:
                for arm in runtime.ARMS:
                    for seed in (1004,1005):
                        results.append(dict(regime=regime,case=case,arm=arm,seed=seed,failure=None,
                            final=dict(net_benefit_U={'B':100.,'Q':101.,'T':103.,'S':99.}[arm],quality_loss_value_U=1.,distance_km=2.,refrigeration_cost_U=3.,used_vehicles=2),
                            completed_reconstructions_in_budget=32,phase_seconds=dict(feature_summary_score_sort_s=1.,forward_sync_logprob_s=1.),counts=dict(forward_attempts=32)))
        self.assertEqual(worker.p2_summary(results,True,True)['decision'],'PASS_TRAIN_MECHANISM_ONLY')
        for r in results:
            if r['arm']=='T' and r['regime']=='wall60':r['completed_reconstructions_in_budget']=20
        self.assertEqual(worker.p2_summary(results,True,True)['decision'],'STOP_ECONOMIC_ACTION_READOUT_P2_RULE')

    def test_failed_p1_never_calls_P2(self):
        plan=dict(cells=[],runtime=dict(cpu=0,gpu_index=0,gpu_uuid='token'))
        scope=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='abstract',
            allowed=[dict(fold=0,role='train',case=c) for c in runtime.CASES],operations=['infer','train'],artifacts=[])
        telemetry=MagicMock()
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]/'results') as directory,patch.object(worker,'validate'), \
             patch.object(worker,'resource_probe',return_value=dict(gpu_uuid='token',gpu_name='5090')), \
             patch.object(worker,'resource_admitted',return_value=True),patch.object(worker,'Telemetry',return_value=telemetry), \
             patch.object(worker,'run_p1',return_value=dict(passed=False,macro={})), \
             patch.object(worker,'solve',side_effect=AssertionError('P2 after failed P1')) as solve:
            worker.run(plan,{'P1':scope},Path(directory))
            result=json.loads((Path(directory)/'completion.json').read_text())
            self.assertEqual(result['status'],'COMPLETE_P1_STOP')
            self.assertFalse(result['P2_started']);solve.assert_not_called()


if __name__=='__main__':
    unittest.main(verbosity=2,failfast=True)
