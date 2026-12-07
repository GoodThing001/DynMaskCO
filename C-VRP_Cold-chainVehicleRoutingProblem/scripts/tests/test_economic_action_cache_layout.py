"""The supported run01 layout: workspace configuration and outputs/P1 caches."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from economic_action_cached_p1 import verify_cache_source


class CacheLayoutRegression(unittest.TestCase):
    def test_workspace_config_and_output_caches_use_same_run_root(self):
        plan = json.loads(Path(os.environ['READOUT_LAYOUT_PLAN']).read_text(encoding='utf-8'))
        source = Path(os.environ['READOUT_LAYOUT_SOURCE'])
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2] / 'results') as directory:
            root = Path(directory) / 'run01'; root.mkdir()
            for name in plan['cache_reuse']['files']:
                target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
                origin = source / ('execution.json' if name == 'workspace/execution.json' else name)
                shutil.copyfile(origin, target)
            self.assertFalse((root / 'execution.json').exists())
            self.assertTrue((root / 'workspace/execution.json').is_file())
            self.assertEqual(len(list((root / 'outputs/P1/cache').glob('*.npz'))), 16)
            plan['cache_reuse']['path'] = str(root)
            arrays, proof = verify_cache_source(plan)
            self.assertEqual(proof['status'], 'PASS_READONLY_CACHE_REUSE')
            self.assertEqual(set(arrays), {c['id'] for c in plan['contexts']})
            self.assertEqual(proof['new_backbone_forwards'], 0)
            self.assertEqual(proof['new_route_evaluations'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2, failfast=True)
