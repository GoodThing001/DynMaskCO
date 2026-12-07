"""Data-free checks for the actual development entry and preparation barrier."""
import contextlib
import copy
import datetime as dt
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import terminal_sequence_development_support as support
import terminal_sequence_development_worker as worker

PLAN_DIR = Path(__file__).resolve().parent
SCRATCH = Path(sys.argv.pop(1)).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=SCRATCH))

    def test_absolute_root_from_two_cwds(self):
        target = self.root / 'workspace'
        target.mkdir()
        for cwd in (self.root, target):
            code = 'from terminal_sequence_development_support import absolute_workspace;print(absolute_workspace(' + repr(str(target)) + '))'
            result = subprocess.run([sys.executable, '-B', '-c', code], cwd=cwd, capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.strip(), str(target))
        with self.assertRaises(ValueError):
            support.absolute_workspace('_ts05')

    def test_native_failure_blocks_tests_and_preserves_code(self):
        adapt = self.root / 'adapt.py'; tests = self.root / 'tests.py'
        adapt.write_text('raise SystemExit(19)\n', encoding='utf-8')
        tests.write_text('from pathlib import Path\nPath(' + repr(str(self.root / 'unexpected_test')) + ').write_text("bad")\n', encoding='utf-8')
        shell = shutil.which('pwsh') or shutil.which('powershell')
        self.assertIsNotNone(shell)
        command = [shell, '-NoProfile', '-File', str(PLAN_DIR / 'attempt05_checked_prepare.ps1'), '-Python', sys.executable,
                   '-Workspace', str(self.root), '-Adapt', str(adapt), '-Tests', str(tests)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual((self.root / 'regression/adapt.exit').read_text(), '19')
        self.assertFalse((self.root / 'regression/test.exit').exists())
        self.assertFalse((self.root / 'unexpected_test').exists())

    def fixture(self):
        b = support.Development.__new__(support.Development)
        b.workspace = self.root; b.origin = self.root / 'inherited'
        old_limits = dict(implementation_s=10800,training_s=10800,post_s=5400,search_starts=144,online_s=8640)
        b.oldplan = {key: None for key in support.NUMERICAL_KEYS}
        b.oldplan['limits'] = old_limits
        matrices = dict(development512=worker.matrix(512),final1024=worker.matrix(1024))
        b.oldplan['locked_matrices'] = matrices
        plan = copy.deepcopy(b.oldplan)
        plan.update(authorization='AUTHORIZED_TERMINAL_SEQUENCE_DEVELOPMENT_CONTINUATION',
                    runtime=dict(cpu=1,gpu_index=0,threads=1,shared=True),
                    limits=dict(old_limits,training_s=10200,post_s=6000,search_starts=145,online_s=8700),
                    development_resume=dict(inherited_valid_ids=[c['id'] for c in worker.matrix(512)[:13]]))
        start = dt.datetime(2026,10,29,tzinfo=dt.timezone.utc)
        support.bind_deadlines(plan,start)
        b.plan = plan; b.spec = plan['development_resume']
        b.initial = dict(training_runs_started=4,parameter_updates_complete=2048,parameter_update_attempts=2048,
                         training_sequences_started=16384,training_sequences_audited=16384,training_policy_calls=163840,
                         integration_policy_calls=50,environments_complete=1024,offline_rebuilds_complete=17418,
                         offline_rebuilds_started=17418,search_units_started=14,search_units_complete=13)
        b.old = dict(status='NOT_COMPLETE',phase='development512',quota=dict(support.HISTORICAL,first_failure=None,
                     rebuild_active=False,logical_cells={support.RETRY:1329103}))
        def read(path):
            if path.name == 'integration_equivalence.json':
                return dict(status='PASS_4_CONTEXTS_10_CUMULATIVE_REBUILDS',cumulative_rebuilds=10)
            if path.stem == support.RETRY:
                return dict(failure='old external stop',timing=dict(search_finished_s=47.641672489000484))
            return dict(id=path.stem,failure=None,selected_incumbent_in_budget=True,timing=dict(budget_s=60))
        return b,start,read

    def test_current_budget_identity_and_deadlines(self):
        b,start,reader = self.fixture()
        self.assertAlmostEqual(support.HISTORY_TIME['end_to_end_s'],10453.853287)
        self.assertAlmostEqual(support.HISTORY_TIME['implementation_s'],9711.962104)
        self.assertAlmostEqual(support.HISTORY_TIME['post_s'],4854.853287)
        self.assertAlmostEqual(support.CONTINUATION_WINDOW_S,12069.159569)
        self.assertAlmostEqual(10800-support.HISTORY_TIME['implementation_s'],1088.037896)
        self.assertAlmostEqual(6000-support.HISTORY_TIME['post_s'],1145.146713)
        with patch.object(support,'read',reader),patch.object(support,'load_environments',return_value=([None]*1024,None)), \
             patch.object(support,'restore_head',return_value={}),patch.object(support,'read_checkpoint_name',side_effect=lambda p,_:p.stem):
            result = b.validate(worker.matrix,None,now=start)
            self.assertEqual(result['next_update'],513)
            self.assertEqual(result['remaining_development'],59)
            self.assertEqual(result['remaining_final'],72)
            for kind in ('old_window','old_phase_caps','wrong_attempt','wrong_history','expired'):
                candidate = copy.deepcopy(b.plan)
                if kind=='old_window': candidate['deadline_utc']=(start+dt.timedelta(seconds=14400)).isoformat()
                elif kind=='old_phase_caps':candidate['limits'].update(training_s=10800,post_s=5400)
                elif kind=='wrong_attempt':candidate['development_resume']['attempt']='attempt03'
                elif kind=='wrong_history':candidate['development_resume']['historical_time']['implementation_s']-=600
                testnow=start+dt.timedelta(seconds=1089) if kind=='expired' else start
                b.plan=candidate;b.spec=candidate['development_resume']
                with self.assertRaises((ValueError,TimeoutError)):
                    b.validate(worker.matrix,None,now=testnow)

    def test_real_check_only_entry_emits_json_without_run(self):
        out=self.root/'numeric_outputs'
        fake=types.SimpleNamespace(validate=lambda *a,**kw:dict(status='PASS_DEVELOPMENT_ENTRY',next_update=513))
        capture=io.StringIO()
        with patch.object(sys,'argv',['worker','--plan',str(self.root/'execution.json'),'--out',str(out),'--check-only']), \
             patch.object(worker,'read',return_value={}),patch.object(worker,'Development',return_value=fake), \
             patch.object(worker,'run',side_effect=AssertionError('numeric run called')),contextlib.redirect_stdout(capture):
            worker.main()
        self.assertEqual(json.loads(capture.getvalue())['status'],'PASS_DEVELOPMENT_ENTRY')
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
