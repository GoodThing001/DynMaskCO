"""Do not admit a real misconfigured training run into the fixed-recipe panel."""
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from recipe_guard import validate_fixed_training_arguments


class RecipeIdentity(unittest.TestCase):
    def test_real_precision_deviation_rejected_and_crossfold_reuse_rejected(self):
        root=Path(__file__).resolve().parents[2]
        path=root/'results/static_delivery/algorithm_dev_20261021/remote/dev17/outputs/crossfold/train/run_identity.json'
        arguments=json.loads(path.read_text(encoding='utf-8'))['arguments']
        with self.assertRaisesRegex(ValueError,'matmul_precision'):validate_fixed_training_arguments(arguments,1)
        corrected=dict(arguments,matmul_precision='default')
        validate_fixed_training_arguments(corrected,1)
        with self.assertRaises(ValueError):validate_fixed_training_arguments(corrected,2)
        with self.assertRaisesRegex(ValueError,'scratch'):
            validate_fixed_training_arguments(dict(corrected,checkpoint_root='foreign-fold-checkpoint'),1)


if __name__=='__main__':unittest.main()
