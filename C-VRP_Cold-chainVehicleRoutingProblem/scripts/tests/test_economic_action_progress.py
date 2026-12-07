"""One data-free regression through the actual head event and progress writer."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from economic_action_runtime import report_head_update
from economic_action_study_worker import progress_recorder


class ProgressRegression(unittest.TestCase):
    def test_head_update_real_recorder_persists_both_clocks(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2] / 'results') as folder:
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured), patch('economic_action_study_worker.time.perf_counter', return_value=108.0):
                progress = progress_recorder(Path(folder), 100.0)
                report_head_update(progress, 'Q_fit_R_step600', 120, 3.5)
            row = json.loads((Path(folder) / 'progress.jsonl').read_text())
            self.assertEqual(row, json.loads(captured.getvalue()))
            self.assertEqual(row['phase'], 'head_update')
            self.assertEqual(row['head'], 'Q_fit_R_step600')
            self.assertEqual(row['step'], 120)
            self.assertEqual(row['elapsed_s'], 8.0)
            self.assertEqual(row['head_elapsed_s'], 3.5)


if __name__ == '__main__':
    unittest.main(verbosity=2, failfast=True)
