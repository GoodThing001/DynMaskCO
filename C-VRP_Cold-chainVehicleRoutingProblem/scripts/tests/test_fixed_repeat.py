"""Data-free seed plumbing, registration and fixed-solver dispatch checks."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch,Mock,mock_open
import types
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from fixed_repeat import root_seed,training_streams,schedule
from crossfold import training_command,solve_fixed_case
import profit_core
import timed_search


class SeedPlumbing(unittest.TestCase):
    def test_twelve_unique_declared_roots(self):
        roots=[root_seed(f,r) for f in range(4) for r in range(3)]
        self.assertEqual(roots,[2000,2010,2020,2100,2110,2120,2200,2210,2220,2300,2310,2320])
        self.assertEqual(len(set(roots)),12)

    def test_training_and_shuffle_rng_are_explicit(self):
        original=np.random.default_rng;used=[]
        def rng(seed):used.append(seed);return original(seed)
        with patch('numpy.random.default_rng',side_effect=rng):
            a,m=training_streams(12,24,2310,2311)
        self.assertEqual(used,[2310,2311]);self.assertEqual(len(m),24)
        self.assertTrue(all(len(set(v))==20 for v in m))
        b,n=training_streams(12,24,2310,2311)
        self.assertEqual((a,m),(b,n))
        self.assertNotEqual((a,m),training_streams(12,24,2320,2321))

    def test_bad_shuffle_rejected(self):
        with self.assertRaises(ValueError):training_streams(12,24,2310,1001)

    def test_actual_training_argv(self):
        with patch.object(profit_core,'fold_definition',return_value={'train':['r101']}):
            argv=training_command(0,Path('out'),Path('teachers'),train_seed=2010,shuffle_seed=2011,threads=1)
        self.assertEqual(argv[argv.index('--seed')+1],'2010')
        self.assertEqual(argv[argv.index('--shuffle-seed')+1],'2011')
        self.assertEqual(argv[argv.index('--steps')+1],'1440')
        self.assertEqual(argv[argv.index('--threads')+1],'1')
        self.assertEqual(argv[argv.index('--matmul-precision')+1],'default')

    def test_neural_dispatch_uses_search_seed_and_fixed_recipe(self):
        with patch.object(profit_core,'ProfitTask',return_value=Mock()),patch.object(timed_search,'guided_search',return_value={}) as solve:
            result=solve_fixed_case(0,'r101','maskco_base',3002,predictor=Mock())
        self.assertEqual(solve.call_args.kwargs,dict(seconds=60,iterations=1000000,seed=3002,remove_count=10,topk=8))
        self.assertEqual(result['search_seed'],3002)

    def test_both_classical_dispatches_use_search_seed(self):
        for method in ('alns','vns'):
            with patch.object(profit_core,'ProfitTask',return_value=Mock()),patch.object(timed_search,'classical_search',return_value={}) as solve:
                solve_fixed_case(2,'rc101',method,3001)
            self.assertEqual(solve.call_args.kwargs,dict(seconds=60,iterations=1000000,seed=3001))

    def test_matrix_has_no_classical_replication_by_weights(self):
        p=Path(__file__).resolve().parents[2]/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json'
        folds=json.loads(p.read_text(encoding='utf-8'))['folds'];cells=schedule(folds)
        self.assertEqual(len(cells),705)
        self.assertEqual(sum(r['method']=='maskco_base' for r in cells),423)
        for method in ('alns','vns'):
            rows=[r for r in cells if r['method']==method]
            self.assertEqual(len(rows),141)
            self.assertEqual(len({(r['fold'],r['case'],r['search_seed']) for r in rows}),141)
        self.assertFalse(any(r['search_seed'] in range(101,111) for r in cells))

    def test_scope_rejects_before_actual_instance_read(self):
        from experiment_scope import Scope,restricted_scope,ScopeViolation
        scope=Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='mock',
            allowed=[dict(fold=0,role='validation',case='c205')],operations=['search']))
        with restricted_scope(scope),patch.object(profit_core,'load_original',side_effect=AssertionError('must not read')) as reader:
            with self.assertRaises(ScopeViolation):profit_core.ProfitTask('r101',fold=0,role='validation')
            reader.assert_not_called()

    def test_actual_training_loop_uses_root_and_only_1440_updates(self):
        import fixed_repeat
        fake_model=Mock();fake_trainer=Mock(steps=0,state=object())
        def update(batch):
            fake_trainer.steps+=1
            return dict(step=fake_trainer.steps,updated_parameter_leaves=1)
        fake_trainer.step.side_effect=update
        neural=types.ModuleType('profit_neural')
        neural.ProfitMaskCO=Mock(return_value=fake_model)
        neural.Trainer=Mock(return_value=fake_trainer)
        neural.save_checkpoint=Mock()
        neural.parameter_digest=Mock(side_effect=['before','after'])
        neural.parameter_count=Mock(return_value=19127808)
        jax=types.ModuleType('jax');jax.config=Mock();jax.block_until_ready=Mock()
        task=Mock();task.ins={'name':'r101'};task.identity.return_value={'fold':0,'role':'train','case':'r101'}
        spec=dict(id='f0_r1',fold=0,repeat=1,train_seed=2010,mask_seed=2010,shuffle_seed=2011,cases=['r101'])
        records={}
        def save(path,value):records[Path(path).name]=value
        with patch.dict(sys.modules,{'profit_neural':neural,'jax':jax}),\
             patch('training_data.load_teachers',return_value=[(task,((1,),))]),\
             patch.object(profit_core,'partial_batch',return_value=({},())),patch.object(profit_core,'digest',return_value='metadata'),\
             patch.object(fixed_repeat,'save',side_effect=save),patch('builtins.print'):
            fixed_repeat.train_one(spec,Path('teachers'),Path('mock_output'))
            self.assertEqual(records['completion.json']['steps'],1440)
        neural.ProfitMaskCO.assert_called_once_with('maskco_base','maskco_256',2010)
        self.assertEqual(fake_trainer.step.call_count,1440)
        jax.config.update.assert_called_once_with('jax_default_matmul_precision','default')

    def test_failed_child_is_not_retried(self):
        from fixed_repeat import child
        with patch('pathlib.Path.open',mock_open()),patch('fixed_repeat.save'),patch('subprocess.run',return_value=Mock(returncode=1)) as run:
            with self.assertRaises(RuntimeError):child(['--phase','train'],1800,Path('mock_output/job.log'))
            self.assertEqual(run.call_count,1)


if __name__=='__main__':unittest.main()
