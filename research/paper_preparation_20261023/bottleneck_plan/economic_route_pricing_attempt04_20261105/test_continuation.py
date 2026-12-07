"""Artificial checks for attempt identity and cumulative-budget handoff."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dispatch
import entry
import real_worker


class Continuation(unittest.TestCase):
    def test_budget_handoff_and_worker_receipt(self):
        matrix, cp = dispatch.fixed_inputs()
        zero = dispatch.plan_for(matrix, cp, dispatch.REMOTE_OUT/'scope.json', 9, 0, 689.429, 0)
        ten = dispatch.plan_for(matrix, cp, dispatch.REMOTE_OUT/'scope.json', 9, 10, 689.429, 10)
        self.assertAlmostEqual(zero['numeric_remaining_s_at_worker_start'], 32546.882)
        self.assertAlmostEqual(ten['numeric_remaining_s_at_worker_start'], 32536.882)
        self.assertEqual(ten['historical_debit_s'], 7017.93)
        self.assertEqual(ten['limits_s']['qualification'], 689.429)
        with tempfile.TemporaryDirectory(dir=dispatch.HERE) as raw:
            root = Path(raw)
            scope = root/'artificial_scope.json'
            scope.write_text('{}', encoding='utf-8')
            receipt = root/'receipt.json'
            receipt.write_text('{"status":"PASS"}', encoding='utf-8')
            plan = dict(ten, scope_file=str(scope), qualification_receipt=str(receipt))
            binding = real_worker.RealBindings(plan, matrix)
            with patch.dict(os.environ):
                self.assertEqual(binding.qualify(entry.output_paths(root/'out'))['status'], 'PASS')
            self.assertAlmostEqual(binding.deadline-binding.started, 32536.882-1800, places=5)
        with self.assertRaises(ValueError):
            dispatch.plan_for(matrix, cp, dispatch.REMOTE_OUT/'scope.json', 9, 601, 600, 601)

    def test_same_scientific_recipe_and_new_paths(self):
        old = dispatch.HERE.parent/'economic_route_pricing_execution_v3_20261104'
        for name in ('matrix_380_DISABLED.csv', 'recipe_DISABLED.json', 'decision.py',
                     'pricing.py', 'master.py', 'control.py', 'remote_recover.py',
                     'timing.py', 'qualify_remote.py'):
            self.assertEqual((old/name).read_bytes(), (dispatch.HERE/name).read_bytes(), name)
        self.assertEqual(dispatch.AUTHORIZATION, 'AUTHORIZED_ECONOMIC_ROUTE_PRICING_ATTEMPT04_ONCE')
        self.assertEqual(dispatch.REMOTE_OUT.name, 'attempt04')
        self.assertEqual(dispatch.LOCAL_OUT.name, 'attempt04')
        self.assertNotIn('\\', str(dispatch.REMOTE_PACKAGE))
        self.assertFalse((dispatch.HERE/'authorization_attempt04_PENDING.json').exists())
        self.assertFalse((dispatch.HERE/'execution_activity_attempt04.json').exists())

    def test_command_requires_tool_approval(self):
        request = json.loads((dispatch.HERE/'EXEC_TOOL_REQUEST_DISABLED.json').read_text(encoding='utf-8'))
        self.assertEqual(request['sandbox_permissions'], 'require_escalated')
        self.assertEqual(Path(request['workdir']).resolve(), entry.ROOT.resolve())
        self.assertIn('D:\\AA_Py\\A_Anaconda\\python.exe', request['cmd'])
        self.assertIn('ATTEMPT04_ONCE', request['cmd'])
        self.assertNotIn('prefix_rule', request)
        self.assertTrue(request['justification'])


if __name__ == '__main__':
    unittest.main()
