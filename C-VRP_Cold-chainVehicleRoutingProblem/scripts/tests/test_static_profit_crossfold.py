"""Cross-fold role isolation and initializer identity using original frozen instances."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
from profit_core import ProfitTask,fold_definition
from crossfold import warmup_case
from training_data import load_teachers


class CrossfoldIsolation(unittest.TestCase):
    def test_warmup_obeys_each_fold_training_role_not_global_case(self):
        for fold in range(4):
            case=warmup_case(fold)
            self.assertIn(case,fold_definition(fold)['train'])
            self.assertNotIn(case,fold_definition(fold)['validation'])
            self.assertNotIn(case,fold_definition(fold)['test'])
            task=ProfitTask(case,fold=fold,role='train')
            self.assertTrue(task.evaluate(task.initial(),audit=True)['independently_audited'])
        self.assertEqual(warmup_case(1),'c105')
        self.assertEqual(warmup_case(2),'c105')
        self.assertEqual(warmup_case(3),'c205')

    def test_foreign_fold_teachers_and_formal_role_rejected(self):
        root=Path(__file__).resolve().parents[2]
        old=root/'results/static_delivery/algorithm_dev_20261021/remote/dev04/outputs/train/teachers.json'
        for fold in (1,2,3):
            with self.assertRaises(ValueError):load_teachers(old,fold,fold_definition(fold)['train'])
            with self.assertRaises(ValueError):ProfitTask(fold_definition(fold)['test'][0],fold=fold,role='test')


if __name__=='__main__':unittest.main()
