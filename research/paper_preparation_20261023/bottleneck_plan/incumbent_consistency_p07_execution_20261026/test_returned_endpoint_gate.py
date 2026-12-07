"""Data-independent checks of the actual persisted admission gate."""
import json
from pathlib import Path
import tempfile
import unittest
from returned_endpoint_gate import require_consistent_return


class ReturnAdmissionTests(unittest.TestCase):
    def test_consistent_return_admitted_and_saved(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent/'scratch') as directory:
            result=require_consistent_return(directory,[2.],[3.],6.,True,True,7.,'Solving report\n  Primal bound 6\n')
            saved=json.loads((Path(directory)/'returned_consistency.json').read_text(encoding='utf-8'))
            self.assertEqual(result,saved)
            self.assertTrue(saved['qualified_for_business_audit'])
            self.assertFalse(saved['replacement_performed'])

    def test_mismatch_saved_before_abort_without_endpoint_replacement(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent/'scratch') as directory:
            vector=[4.]
            with self.assertRaisesRegex(RuntimeError,'FINAL_PRIMAL_BOUND_VECTOR_MISMATCH'):
                require_consistent_return(directory,[2.],vector,8.,True,True,9.,'Solving report\n  Primal bound 6\n')
            saved=json.loads((Path(directory)/'returned_consistency.json').read_text(encoding='utf-8'))
            self.assertFalse(saved['qualified_for_business_audit'])
            self.assertFalse(saved['replacement_performed'])
            self.assertEqual(vector,[4.])
            self.assertEqual(saved['returned_model_objective'],8.)


if __name__=='__main__':unittest.main()
