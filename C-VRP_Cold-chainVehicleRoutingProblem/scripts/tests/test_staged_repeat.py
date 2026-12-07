"""Explicit data-free repeat02 phase, update and failure checks."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch,mock_open
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import staged_repeat as s


class StagedTraining(unittest.TestCase):
    def test_phase_clock_and_late_completion(self):
        now=[10.0];p=Mock()
        with patch('os.sched_getaffinity',return_value={9},create=True):phase=s.Phase('load',p,now=lambda:now[0])
        now[0]=310.;phase.check();now[0]=310.001
        with self.assertRaises(TimeoutError):phase.finish()
        self.assertEqual(p.emit.call_count,1)

    def test_supervisor_phase_boundaries(self):
        self.assertEqual(s.supervised_deadline('prepare',10,[]),(1810,'prepare'))
        self.assertEqual(s.supervised_deadline('train',10,[]),(310,'load_process_startup'))
        events=[dict(stage='load_start',phase_start_monotonic=11)]
        self.assertEqual(s.supervised_deadline('train',10,events),(311,'load'))
        events.append(dict(stage='training_start',phase_start_monotonic=100))
        self.assertEqual(s.supervised_deadline('train',10,events),(1900,'training'))
        events.append(dict(stage='export_start',phase_start_monotonic=1800))
        self.assertEqual(s.supervised_deadline('train',10,events),(2100,'export'))

    def test_missing_actual_cache_hit_cannot_bind(self):
        t=Mock(steps=0);original=t._step
        with self.assertRaises(ValueError):s.bind_precompiled(t,Mock(),{'actual_target_hit':False})
        self.assertIs(t._step,original)
        t.steps=1
        with self.assertRaises(ValueError):s.bind_precompiled(t,Mock(),{'actual_target_hit':True})

    def test_original_trainer_step_dispatches_exact_precompiled_function(self):
        import numpy as np
        import profit_neural as neural
        t=neural.Trainer.__new__(neural.Trainer);t.steps=0;t.state=np.array([1.],np.float32);t.opt_state=object();t.model=Mock()
        old=t.state;opt=t.opt_state;new=np.array([2.],np.float32)
        compiled=Mock(return_value=(new,opt,1.0,.5));old_jit=Mock(side_effect=AssertionError('JIT dispatch forbidden'));t._step=old_jit
        s.bind_precompiled(t,compiled,{'actual_target_hit':True})
        fake_jax=Mock();fake_jax.tree_util.tree_leaves.side_effect=lambda a:[a]
        with patch.object(neural,'jax',fake_jax),patch.object(neural.jnp,'asarray',side_effect=np.asarray),\
             patch.object(neural,'require_operation'),patch.object(neural.nnx,'update'):
            row=t.step({'features':np.array([3.],np.float32)})
        old_jit.assert_not_called();compiled.assert_called_once()
        self.assertIs(compiled.call_args.args[0],old);self.assertIs(compiled.call_args.args[1],opt)
        self.assertEqual(row['step'],1);self.assertEqual(row['updated_parameter_leaves'],1)

    def loop_objects(self):
        trainer=Mock(steps=0,state=object(),opt_state=object());task=Mock();task.ins={'name':'mock'}
        def update(batch):
            trainer.steps+=1;return dict(step=trainer.steps,updated_parameter_leaves=1)
        trainer.step.side_effect=update
        return trainer,task,Mock(),Mock(),Mock(return_value=({},()))

    def test_exact_1440_updates_and_first_every120_progress(self):
        trainer,task,progress,phase,batch=self.loop_objects();phase.now.return_value=1;phase.start=0
        compiled=Mock();s.bind_precompiled(trainer,compiled,{'actual_target_hit':True});compiled.assert_not_called()
        with patch.object(Path,'open',mock_open()),patch('os.fsync'):
            metrics=s.update_loop(trainer,[(task,())],[0]*1440,[()]*1440,progress,phase,batch_fn=batch,sync=Mock(),metrics_file=Path('mock'))
        self.assertEqual(trainer.steps,1440);self.assertEqual(len(metrics),1440);self.assertEqual(batch.call_count,1440)
        self.assertEqual([c.args[0] for c in progress.emit.call_args_list],['step_1']+['step_'+str(i) for i in range(120,1441,120)])

    def test_late_first_update_cannot_be_reported_as_valid_progress(self):
        trainer,task,progress,phase,batch=self.loop_objects();phase.check.side_effect=[None,TimeoutError('late')]
        with patch.object(Path,'open',mock_open()),patch('os.fsync'),self.assertRaises(TimeoutError):
            s.update_loop(trainer,[(task,())],[0]*1440,[()]*1440,progress,phase,batch_fn=batch,sync=Mock(),metrics_file=Path('mock'))
        self.assertEqual(trainer.steps,1);progress.emit.assert_not_called()

    def test_nonzero_initial_count_rejected(self):
        trainer,task,progress,phase,batch=self.loop_objects();trainer.steps=1
        with self.assertRaises(ValueError):s.update_loop(trainer,[],[0]*1440,[()]*1440,progress,phase,batch_fn=batch,sync=Mock(),metrics_file=Path('mock'))
        trainer.step.assert_not_called()

    def test_late_1440th_update_does_not_finish_or_export(self):
        trainer,task,progress,phase,batch=self.loop_objects();phase.now.return_value=1;phase.start=0
        phase.check.side_effect=[None]*2879+[TimeoutError('last update late')]
        with patch.object(Path,'open',mock_open()),patch('os.fsync'),self.assertRaises(TimeoutError):
            s.update_loop(trainer,[(task,())],[0]*1440,[()]*1440,progress,phase,batch_fn=batch,sync=Mock(),metrics_file=Path('mock'))
        self.assertEqual(trainer.steps,1440);phase.finish.assert_not_called()
        self.assertNotIn('step_1440',[c.args[0] for c in progress.emit.call_args_list])

    def test_first_stage_failure_stops_all_later_stages(self):
        import profit_core
        specs=[dict(id='f0_r0',fold=0,repeat=0),dict(id='f0_r1',fold=0,repeat=1)]
        with patch.object(profit_core,'verify_research_freeze',return_value={}),patch.object(s,'save'),\
             patch.object(s,'compile_resources',return_value=[1,2,3,4]),patch.object(s,'run_once',side_effect=RuntimeError('failed')) as run:
            with self.assertRaises(RuntimeError):s.orchestrate({'training':specs},Path('plan'),Path('out'))
        self.assertEqual(run.call_count,1)


if __name__=='__main__':unittest.main()
