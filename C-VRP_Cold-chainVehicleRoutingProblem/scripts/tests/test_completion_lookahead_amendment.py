"""Data-free regressions for amended pools and the actual ALNS child entry."""
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'static_profit'))
from completion_lookahead_accounting import Quota, launch_child, POOLS
from completion_lookahead_amended_worker import alns_environment


class Check(unittest.TestCase):
    def test_01_core_closing_independent_are_separate(self):
        q = Quota({}, limits=dict(core_strict=2, post_closing_strict=2,
            independent=2, total=6, cell_core_strict=2))
        q.begin_cell('separation'); q.route(2); q.independent_route(2)
        self.assertEqual(q.cell_requests, 2)
        q.phase = 'closing'; q.route(2)
        self.assertEqual(q.snapshot()['total'], 6)
        self.assertEqual(q.cell_requests, 2)
        with self.assertRaisesRegex(RuntimeError, 'no core'): q.require_core()

    def test_02_actual_entry_scope_remaining_persistence_and_once_merge(self):
        root = Path(os.environ['COMPLETION_AMENDMENT_TEST_SCRATCH'])
        root.mkdir(parents=True, exist_ok=True)
        scope = dict(schema='static-profit-scope-v1', status='ACTIVE_ACCESS_POLICY',
            scope_id='amendment-data-free-child', allowed=[dict(fold=0,role='train',case='r101')],
            operations=['search'])
        (root/'scope.json').write_text(json.dumps(scope),encoding='utf-8')
        env = alns_environment(dict(workspace=str(root)))
        worker = Path(__file__).resolve().parents[1]/'static_profit/completion_lookahead_amended_worker.py'
        for mode in ('normal', 'cap', 'cell', 'exception', 'parent'):
            with self.subTest(mode=mode):
                out=root/mode; out.mkdir()
                for name in ('diagnostics','cells'): (out/name).mkdir()
                cid='regression_'+mode
                q=Quota({}, limits=dict(core_strict=200, post_closing_strict=100,
                    independent=100,total=400,cell_core_strict=40), cells={cid:7})
                q.core=20; q.post_requests=5; q.independent=9
                cell=dict(id=cid,case='r101',seed=4300,arm='ALNS',version='R1')
                if mode=='normal':
                    result=launch_child(cell,q,out,env,worker,regression=mode,timeout=12,outer=15)
                    self.assertTrue(result['selected_incumbent_in_budget'])
                else:
                    with self.assertRaisesRegex(RuntimeError,'ALNS child failed'):
                        launch_child(cell,q,out,env,worker,regression=mode,
                                     timeout=6 if mode=='parent' else 12,outer=15)
                request=json.loads((out/(cid+'_request.json')).read_text())
                self.assertEqual(request['allocation']['limits']['core_strict'],180)
                self.assertEqual(request['allocation']['limits']['post_closing_strict'],95)
                self.assertEqual(request['allocation']['limits']['independent'],91)
                self.assertEqual(request['allocation']['limits']['total'],366)
                self.assertEqual(request['allocation']['prior_cell_core'],7)
                state=json.loads((out/'diagnostics'/(cid+'_child_state.json')).read_text())
                usage=json.loads((out/'diagnostics'/(cid+'_usage.json')).read_text())['quota']
                self.assertTrue(state['history'])
                self.assertEqual(state['incumbent']['score']['net_benefit_U'],1)
                self.assertGreater(usage['post_closing_strict'],0)
                self.assertEqual(q.core,20+usage['core_strict'])
                self.assertEqual(q.post_requests,5+usage['post_closing_strict'])
                self.assertEqual(q.independent,9+usage['independent'])
                self.assertEqual(q.cells[cid],7+usage['core_strict'])
                self.assertEqual(q.merged,{cid})
                with self.assertRaisesRegex(ValueError,'already merged'):q.merge_child(cid,usage)
                self.assertEqual(q.core,20+usage['core_strict'])
                if mode!='normal':self.assertTrue(state['raw_error'])
                if mode=='parent':
                    self.assertTrue((out/'diagnostics'/(cid+'_ready.json')).exists())
                    self.assertIn('ParentStop',state['raw_error'])


if __name__=='__main__':unittest.main(failfast=True)
