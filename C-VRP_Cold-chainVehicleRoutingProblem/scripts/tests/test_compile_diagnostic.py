"""Data-free checks of compile-only execution and first-batch access."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from compile_diagnostic import lower_compile,CacheObserver


class CompileOnly(unittest.TestCase):
    def objects(self):
        trainer=Mock(steps=0);trainer.step.side_effect=AssertionError('no step')
        compiled=Mock(side_effect=AssertionError('no executable call'))
        lowered=trainer._step.lower.return_value;lowered.as_text.return_value='mock HLO';lowered.compile.return_value=compiled
        stages=Mock(out=Path('mock_output'));observer=CacheObserver()
        return trainer,compiled,stages,observer

    def test_lower_compile_without_update_or_execution(self):
        trainer,compiled,stages,observer=self.objects();args=(object(),object(),{})
        with patch.object(Path,'write_text'):result=lower_compile(trainer,args,stages,observer)
        self.assertIs(result,compiled);trainer._step.lower.assert_called_once_with(*args)
        trainer._step.assert_not_called();trainer.step.assert_not_called();compiled.assert_not_called()
        self.assertEqual([r.args[0] for r in stages.emit.call_args_list],['lower_start','lower_end','compile_start','compile_end'])
        self.assertFalse(observer.active)

    def test_compile_failure_stops_without_completion_marker(self):
        trainer,compiled,stages,observer=self.objects();trainer._step.lower.return_value.compile.side_effect=RuntimeError('mock compiler failure')
        with patch.object(Path,'write_text'),self.assertRaises(RuntimeError):lower_compile(trainer,(object(),),stages,observer)
        self.assertNotIn('compile_end',[r.args[0] for r in stages.emit.call_args_list]);self.assertFalse(observer.active)
        trainer.step.assert_not_called();compiled.assert_not_called()

    def test_nonzero_update_state_rejected_before_lower(self):
        trainer,compiled,stages,observer=self.objects();trainer.steps=1
        with self.assertRaises(ValueError):lower_compile(trainer,(),stages,observer)
        trainer._step.lower.assert_not_called()

    def test_cache_events_only_count_active_compile(self):
        observer=CacheObserver();observer.event('/jax/compilation_cache/cache_hits');self.assertFalse(observer.events)
        observer.active=True;observer.event('/jax/compilation_cache/cache_hits');self.assertEqual(observer.events['/jax/compilation_cache/cache_hits'],1)

    def test_other_case_or_validation_rejected_before_original_read(self):
        import profit_core
        from experiment_scope import Scope,restricted_scope,ScopeViolation
        scope=Scope.from_dict(dict(schema='static-profit-scope-v1',scope_id='compile-only-mock',status='ACTIVE_ACCESS_POLICY',
            allowed=[dict(case='rc108',fold=0,role='train')],operations=[]))
        with restricted_scope(scope),patch.object(profit_core,'load_original',side_effect=AssertionError('no raw data')) as reader:
            for case,role in [('r101','train'),('c205','validation')]:
                with self.assertRaises(ScopeViolation):profit_core.ProfitTask(case,fold=0,role=role)
            reader.assert_not_called()


if __name__=='__main__':unittest.main()
