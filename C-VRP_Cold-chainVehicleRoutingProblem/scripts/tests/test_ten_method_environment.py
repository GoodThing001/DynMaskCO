"""Business invariants for the independent original-instance environment."""
import sys
from pathlib import Path
import unittest
import json
import tempfile
from types import SimpleNamespace
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports
configure_imports(('comparison_methods','static_profit'))
from frozen_construct import ConstructState
from profit_core import ProfitTask,fold_definition
from run_construct import validate_receipt,sha

class FrozenEnvironmentTests(unittest.TestCase):
    def test_whole_prefix_mask_matches_frozen_rescheduling(self):
        task=ProfitTask('r101',fold=0,role='train');routes=task.initial()
        st=ConstructState(task)
        for i in routes[0]:st.step(i)
        mask=st.allowed()
        self.assertTrue(mask[0])
        for i in st.remaining:self.assertEqual(bool(mask[i]),task.route(st.current+(i,)).feasible)
        self.assertTrue(all(not mask[i] for i in st.current))

    def test_all_original_customers_and_return_audited(self):
        task=ProfitTask('r101',fold=0,role='train');routes=task.initial()
        st=ConstructState(task)
        for k,r in enumerate(routes):
            for i in r:
                self.assertTrue(st.allowed()[i]);st.step(i)
            if k<len(routes)-1:st.step(0)
        self.assertTrue(st.done)
        self.assertEqual(st.solution(),routes)
        self.assertTrue(task.evaluate(st.solution(),audit=True)['independently_audited'])
        with self.assertRaises(ValueError):st.step(routes[0][0])

    def test_no_test_or_wrong_role_data_access(self):
        with self.assertRaises(ValueError):ProfitTask(fold_definition(0)['test'][0],fold=0,role='test')
        with self.assertRaises(ValueError):ProfitTask('c205',fold=0,role='train')

    def test_incomplete_coverage_and_empty_routes_rejected(self):
        task=ProfitTask('r101',fold=0,role='train')
        with self.assertRaises(ValueError):task.evaluate([(1,)],audit=True)
        with self.assertRaises(ValueError):ConstructState(task).step(0)
        with self.assertRaises(ValueError):ConstructState(task).solution()

    def test_budget_is_bound_to_weights_backend_starts_and_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            cp=Path(folder)/'cp';cp.write_bytes(b'actual checkpoint identity')
            receipt=Path(folder)/'receipt.json'
            data=dict(method='POMO',fold=0,total=2,settings=dict(checkpoint_sha256=sha(cp),
                seconds=60.,starts=4,seed=1000,backend='cpu',source={}))
            receipt.write_text(json.dumps(data),encoding='utf-8')
            args=SimpleNamespace(method='POMO',fold=0,checkpoint=cp,budget_receipt=receipt,seconds=60.,starts=4,seed=1000,device='cpu')
            validate_receipt(args)
            for field,new in [('seconds',61.),('starts',5),('device','cuda')]:
                old=getattr(args,field);setattr(args,field,new)
                with self.assertRaises(ValueError):validate_receipt(args)
                setattr(args,field,old)
            cp.write_bytes(b'new unauthorized configuration')
            with self.assertRaises(ValueError):validate_receipt(args)

if __name__=='__main__':unittest.main()
