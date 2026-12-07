"""Data-free scope tests. Never construct an actual instance or run a search."""
import ast
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import experiment_scope as g
import profit_core as core
import training_data


def policy(cases=('r101',),operations=()):
    return g.Scope('unit-metadata-only',frozenset((0,'train',c) for c in cases),frozenset(operations))


class ScopeGuards(unittest.TestCase):
    def test_foreign_case_fold_role_rejected_before_any_instance_io(self):
        examples=[('c105',1,'train'),('c205',3,'train'),('c205',0,'validation'),
                  ('r102',0,'train'),('r101',1,'train'),('r101',0,'validation'),('r101',0,'test')]
        for case,fold,role in examples:
            with self.subTest(case=case,fold=fold,role=role),ExitStack() as stack:
                stack.enter_context(patch.object(g,'current_scope',return_value=policy()))
                spies=[stack.enter_context(patch.object(core,n,side_effect=AssertionError('forbidden I/O'))) for n in ('fold_definition','load_config','load_original','PublicationModel')]
                with self.assertRaises(g.ScopeViolation):core.ProfitTask(case,fold=fold,role=role)
                for spy in spies:spy.assert_not_called()

    def test_missing_scope_fails_closed_before_original_reader(self):
        token=g._ACTIVE.set(None)
        try:
            with patch.dict(os.environ,{},clear=True),patch.object(core,'load_original') as reader:
                with self.assertRaises(g.ScopeViolation):core.ProfitTask('r101',fold=0,role='train')
                reader.assert_not_called()
        finally:g._ACTIVE.reset(token)

    def test_allowed_case_still_obeys_frozen_fold_gate_without_reading_instance(self):
        with patch.object(g,'current_scope',return_value=policy()),patch.object(core,'fold_definition',return_value={'train':[]}),patch.object(core,'load_original') as reader:
            with self.assertRaisesRegex(ValueError,'declared fold/role'):core.ProfitTask('r101',fold=0,role='train')
            reader.assert_not_called()

    def test_allowed_gate_passes_without_constructing_problem(self):
        with patch.object(g,'current_scope',return_value=policy()):self.assertEqual(g.require_case('R101',0,'train'),(0,'train','r101'))

    def test_teacher_request_rejected_before_teacher_file_read(self):
        with patch.object(g,'current_scope',return_value=policy()),patch.object(Path,'read_bytes') as reader,patch.object(training_data,'ProfitTask') as constructor:
            with self.assertRaises(g.ScopeViolation):training_data.load_teachers(Path('never-open-teachers.json'),0,['c205'])
            reader.assert_not_called();constructor.assert_not_called()

    def test_unregistered_teacher_file_rejected_before_read(self):
        with patch.object(g,'current_scope',return_value=policy()),patch.object(Path,'read_bytes') as reader:
            with self.assertRaises(g.ScopeViolation):training_data.load_teachers(Path('never-open-teachers.json'),0,['r101'])
            reader.assert_not_called()

    def test_teacher_policy_cannot_override_frozen_train_split(self):
        with patch.object(g,'current_scope',return_value=policy(('c205',))),patch.object(training_data,'fold_definition',return_value={'train':['r101']}),patch.object(Path,'read_bytes') as reader:
            with self.assertRaisesRegex(ValueError,'non-training teachers'):training_data.load_teachers(Path('never-open'),0,['c205'])
            reader.assert_not_called()

    def _artifact(self,data,kind,tasks=None):
        raw=json.dumps(data).encode();name=Path('mock-only-'+kind+'.json')
        row=(str(name.resolve()),kind,hashlib.sha256(raw).hexdigest(),frozenset(tasks or {(0,'train','r101')}))
        return name,raw,g.Scope('mock-content-permission',policy().allowed,artifacts=(row,))

    def test_teacher_content_sha_checked_before_json_or_task_loading(self):
        name,raw,s=self._artifact([], 'teachers')
        with patch.object(g,'current_scope',return_value=s),patch.object(Path,'read_bytes',return_value=b'wrong'),patch.object(g.json,'loads') as parser,patch.object(training_data,'ProfitTask') as constructor:
            with self.assertRaisesRegex(g.ScopeViolation,'SHA mismatch'):g.artifact_json(name,'teachers')
            parser.assert_not_called();constructor.assert_not_called()

    def test_foreign_teacher_metadata_rejected_without_instance_construction(self):
        data=[{'task':{'case':'c205','fold':0,'role':'validation'}}]
        name,raw,s=self._artifact(data,'teachers')
        with patch.object(g,'current_scope',return_value=s),patch.object(Path,'read_bytes',return_value=raw),patch.object(training_data,'ProfitTask') as constructor:
            with self.assertRaises(g.ScopeViolation):training_data.load_teachers(name,0,['r101'])
            constructor.assert_not_called()

    def test_checkpoint_denied_before_metadata_or_weights_read(self):
        with patch.object(g,'current_scope',return_value=policy()),patch.object(Path,'read_bytes') as reader:
            with self.assertRaises(g.ScopeViolation):g.checkpoint_metadata(Path('never-open-checkpoint'))
            reader.assert_not_called()

    def test_checkpoint_foreign_provenance_denied_before_weight_read(self):
        data={'metadata':{'training_tasks':[{'case':'c205','fold':0,'role':'validation'}]}}
        name,raw,s=self._artifact(data,'checkpoint')
        with patch.object(g,'current_scope',return_value=s),patch.object(Path,'read_bytes',return_value=raw) as reader:
            with self.assertRaises(g.ScopeViolation):g.artifact_json(name,'checkpoint')
            self.assertEqual(reader.call_count,1)  # ONLY mocked authorized metadata.

    def test_checkpoint_policy_cannot_override_frozen_train_split(self):
        data={'metadata':{'training_tasks':[dict(case='c205',fold=0,role='train')]}}
        with patch.object(g,'artifact_json',return_value=data),patch.object(core,'fold_definition',return_value={'train':['r101']}),patch.object(Path,'read_bytes') as reader:
            with self.assertRaisesRegex(g.ScopeViolation,'frozen split'):g.checkpoint_metadata(Path('never-open'))
            reader.assert_not_called()

    def test_warmup_uses_only_authorized_train_case_without_instance_read(self):
        with patch.object(g,'current_scope',return_value=policy(('r201',),('warmup',))),patch.object(core,'load_original') as reader:
            self.assertEqual(g.warmup_case(0,['c105','r101','r201']),'r201')
            with self.assertRaises(g.ScopeViolation):g.warmup_case(1,['c105'])
            reader.assert_not_called()

    def test_metadata_only_policy_blocks_all_execution(self):
        with patch.object(g,'current_scope',return_value=policy()):
            for operation in ('initialize','search','train','infer','warmup'):
                with self.subTest(operation=operation),self.assertRaises(g.ScopeViolation):g.require_operation(operation)

    def test_initialization_denied_before_nearest_neighbour(self):
        fake=Mock(ins={'name':'r101'},fold=0,role='train')
        with patch.object(g,'current_scope',return_value=policy()),patch.object(core,'nearest_neighbour_witness') as initialize:
            with self.assertRaises(g.ScopeViolation):core.ProfitTask.initial(fake)
            initialize.assert_not_called()

    def test_search_entrypoints_deny_before_task_or_operator_use(self):
        import profit_search as s
        import timed_search as t
        fake=Mock()
        with patch.object(g,'current_scope',return_value=policy()):
            for fn,args,kwargs in [(s.repair,(fake,(),()),{}),(s.vns_search,(fake,),dict(seconds=1,iterations=1,seed=1000)),
                 (s.alns_search,(fake,),dict(seconds=1,iterations=1,seed=1000)),
                 (s.neural_search,(fake,None,'maskco_base'),dict(seconds=1,iterations=1,seed=1000)),
                 (t.guided_search,(fake,None,'maskco_base'),dict(seconds=1,iterations=1,seed=1000)),
                 (t.classical_search,(fake,'vns'),dict(seconds=1,iterations=1,seed=1000))]:
                with self.subTest(function=fn.__name__),self.assertRaises(g.ScopeViolation):fn(*args,**kwargs)
        self.assertEqual(fake.mock_calls,[])

    def test_nested_scope_cannot_widen_and_context_restores(self):
        # Isolate the policy environment only; all values are metadata, no dataset.
        token=g._ACTIVE.set(None)
        try:
            with patch.dict(os.environ,{},clear=True),g.restricted_scope(policy()):
                with self.assertRaises(g.ScopeViolation):
                    with g.restricted_scope(policy(('r101','r201'))):pass
                self.assertEqual(g.current_scope().allowed,policy().allowed)
            self.assertIsNone(g._ACTIVE.get())
        finally:g._ACTIVE.reset(token)

    def test_draft_is_not_an_active_policy_and_formal_role_never_allowed(self):
        for data in [dict(schema='static-profit-scope-v1',status='DRAFT'),
                     dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='x',allowed=[dict(case='c105',fold=0,role='test')])]:
            with self.assertRaises(g.ScopeViolation):g.Scope.from_dict(data)

    def test_neural_guards_precede_any_forward_update_or_checkpoint_file(self):
        # Static verification: importing a neural module would initialize a backend.
        source=Path(__file__).resolve().parents[1]/'static_profit/profit_neural.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
        self.assertEqual(ast.unparse(functions['predict'].body[0]),"require_operation('infer')")
        trainer=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Trainer')
        step=next(n for n in trainer.body if isinstance(n,ast.FunctionDef) and n.name=='step')
        self.assertEqual(ast.unparse(step.body[0]),"require_operation('train')")
        load=functions['load_checkpoint'];self.assertEqual(ast.unparse(load.body[1]),'record = checkpoint_metadata(path)')

    def test_generic_crossfold_finalizer_cannot_discover_tests(self):
        source=Path(__file__).resolve().parents[2]/'tools/finalize_static_profit_crossfold.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.Call):
                self.assertNotIn('discover',ast.unparse(node.func))
            if isinstance(node,ast.Constant):self.assertNotEqual(node.value,'discover')

    def test_live_test_entry_is_explicit_whitelist_and_not_discovery(self):
        source=Path(__file__).resolve().parents[2]/'tools/run_static_profit_train_tests.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        self.assertFalse(any(isinstance(n,ast.Call) and 'discover' in ast.unparse(n.func) for n in ast.walk(tree)))
        assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='MODULES' for v in n.targets))
        self.assertEqual(ast.literal_eval(assignment.value),('test_static_profit_scope',))

    def test_scoped_launcher_excludes_m1_and_historical_recovery(self):
        source=Path(__file__).resolve().parents[2]/'tools/run_static_profit_scoped.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='ENTRIES' for v in n.targets))
        self.assertEqual(ast.literal_eval(assignment.value),{'run':'run.py','crossfold':'crossfold.py'})


if __name__=='__main__':unittest.main()
