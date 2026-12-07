"""Paired-label and phase checks on abstract records only."""
import copy
import unittest
from unittest.mock import patch
import numpy as np
from teacher4_pair import compare_teacher_rows,compare_batches
from experiment_scope import Scope,restricted_scope,ScopeViolation,require_operation
from profit_core import ProfitTask


class TeacherPairTests(unittest.TestCase):
    def records(self):
        a=[dict(task={'token':i},routes=[[i]],evaluation={'net_benefit_U':1.}) for i in range(6)]
        b=copy.deepcopy(a);b[2]['routes']=[['replacement']];b[2]['evaluation']['net_benefit_U']=2.
        return a,b
    def test_direct_equality_preserves_other_records(self):
        a,b=self.records();r=compare_teacher_rows(a,b,(2,));self.assertEqual(r['unchanged'],5)
    def test_extra_changed_record_rejected(self):
        a,b=self.records();b[1]['routes']=[['other']]
        with self.assertRaises(ValueError):compare_teacher_rows(a,b,(2,))
    def test_task_mutation_rejected(self):
        a,b=self.records();b[2]['task']={'token':'changed'}
        with self.assertRaises(ValueError):compare_teacher_rows(a,b,(2,))
    def test_batch_pairing(self):
        a=[dict(features=np.zeros(2),targets=np.zeros(2)) for _ in range(3)];b=copy.deepcopy(a);b[1]['targets'][0]=1
        r=compare_batches(a,b,[0,2,1],(2,));self.assertEqual(r['actual_different_batches'],1)
    def test_unchanged_batch_difference_rejected(self):
        a=[dict(features=np.zeros(2),targets=np.zeros(2))];b=copy.deepcopy(a);b[0]['targets'][0]=1
        with self.assertRaises(ValueError):compare_batches(a,b,[0],(2,))
    def test_phase_scope_narrows_before_reader(self):
        train=Scope('train',frozenset({(0,'train','r101'),(0,'train','r102')}),frozenset({'train'}))
        search=Scope('search',frozenset({(0,'train','r101')}),frozenset({'search','infer','initialize','warmup'}))
        with restricted_scope(train):
            require_operation('train')
            with self.assertRaises(ScopeViolation):require_operation('search')
        with restricted_scope(search),patch('profit_core.load_original') as reader:
            with self.assertRaises(ScopeViolation):ProfitTask('r102',fold=0,role='train')
            with self.assertRaises(ScopeViolation):require_operation('train')
            reader.assert_not_called()
