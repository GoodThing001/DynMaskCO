"""Regression using recovered JSON records only; no numerical dependencies."""
import ast
import copy
import datetime as dt
import json
from pathlib import Path
import sys
import unittest

import local_report as report


class ActualRecordRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof=report.read(report.HERE/'counter_contract.json')
        cls.integration=report.read(report.RAW/'integration.json')['contexts']
        cls.cells={arm:report.read(report.RAW/'cells'/('archive_r101_5100_'+arm+'.json')) for arm in report.ARMS}
        cls.receipts=[json.loads(line) for line in (report.RAW/'receipts.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_four_actual_sparse_direct_counters(self):
        for row in self.integration:
            original=copy.deepcopy(row)
            self.assertNotIn('direct_model_requests',row['counts'])
            result=report.integration_cost(row,self.proof,row['case'])
            self.assertEqual(result['counts']['direct_model_requests'],0)
            self.assertEqual(len(result['sparse_zero_interpretations']),1)
            self.assertEqual(row,original)

    def test_actual_distance_and_classical_sparse_forwards(self):
        for arm in ('M-D','ALNS'):
            original=self.cells[arm]
            self.assertNotIn('forward_attempts',original['counts'])
            counts,notes=report.parse_counts(original,arm,self.proof,original['id'])
            self.assertEqual(counts['forward_attempts'],0)
            self.assertEqual(notes[0]['field'],'forward_attempts')

    def test_nonzero_fields_preserved(self):
        for arm,cell in self.cells.items():
            parsed,_=report.parse_counts(cell,arm,self.proof,cell['id'])
            for key,value in parsed.items():
                if key in cell['counts']:
                    self.assertEqual(value,cell['counts'][key])
        modified=copy.deepcopy(self.integration[0]);modified['counts']['direct_model_requests']=7
        parsed,notes=report.parse_counts(modified,'integration',self.proof,'modified-in-memory')
        self.assertEqual(parsed['direct_model_requests'],7);self.assertEqual(notes,[])
        modified=copy.deepcopy(self.cells['M-D']);modified['counts']['forward_attempts']=9
        parsed,notes=report.parse_counts(modified,'M-D',self.proof,'modified-in-memory')
        self.assertEqual(parsed['forward_attempts'],9);self.assertEqual(notes,[])

    def test_unproved_missing_remains_unknown(self):
        for key in ('route_requests','online_independent_routes','direct_model_requests','forward_attempts'):
            modified=copy.deepcopy(self.cells['B']);del modified['counts'][key]
            with self.assertRaises(report.Unknown):report.parse_counts(modified,'B',self.proof,'missing-'+key)
        modified=copy.deepcopy(self.cells['B']);del modified['counts']
        with self.assertRaises(report.Unknown):report.parse_counts(modified,'B',self.proof,'missing-counts')
        no_proof=copy.deepcopy(self.proof);no_proof['status']='UNPROVED'
        with self.assertRaises(report.Unknown):report.parse_counts(self.integration[0],'integration',no_proof,'unproved')

    def test_explicit_null_and_invalid_integer_are_unknown(self):
        for value in (None,True,-1,1.5,'7'):
            modified=copy.deepcopy(self.integration[0]);modified['counts']['direct_model_requests']=value
            with self.assertRaises(report.Unknown):report.parse_counts(modified,'integration',self.proof,'invalid-value')

    def rebuilt_subset(self):
        rows=[report.integration_cost(r,self.proof,r['case']) for r in self.integration]
        for arm,cell in self.cells.items():
            core,path=report.core_record(report.RAW,cell)
            rows.append(report.cell_cost(cell,core,self.proof,cell['id'],path))
        identities={report.key(r) for r in rows}
        receipts=[r for r in self.receipts if report.key(r) in identities]
        return rows,receipts

    def test_real_core_boundaries_and_receipts(self):
        rows,receipts=self.rebuilt_subset()
        self.assertEqual(len(rows),9)
        self.assertEqual(report.compare_records(rows,receipts),[])
        for arm,cell in self.cells.items():
            row=next(r for r in rows if r.get('id')==cell['id'])
            self.assertEqual(row['cost'],cell['cost'])
            self.assertEqual(row['cost']['core_strict'],cell['quota']['cell_core_strict'])

    def test_receipt_and_global_differences_independent(self):
        rows,receipts=self.rebuilt_subset()
        expected={k:sum(r['cost'][k] for r in receipts) for k in report.POOLS}
        expected['total']=sum(expected[k] for k in report.POOLS[:-1])
        self.assertEqual(report.compare_global(rows,expected),[])
        changed=copy.deepcopy(receipts);changed[0]['cost']['prep_strict']+=1
        difference=report.compare_records(rows,changed)
        self.assertEqual(difference[0]['delta'],-1)
        self.assertEqual(report.compare_global(rows,expected),[])
        changed_global=copy.deepcopy(expected);changed_global['core_strict']+=1;changed_global['total']+=1
        self.assertEqual(len(report.compare_global(rows,changed_global)),2)
        self.assertEqual(report.compare_records(rows,receipts),[])

    def test_corrupt_core_not_balanced_from_global(self):
        cell=self.cells['B'];core,path=report.core_record(report.RAW,cell);modified=copy.deepcopy(core)
        modified['counts']['route_requests']-=1;modified['counts']['cache_hit']-=1
        with self.assertRaises(report.Unknown):report.cell_cost(cell,modified,self.proof,cell['id'],path)

    def test_duplicate_receipt_not_collapsed(self):
        rows,receipts=self.rebuilt_subset()
        with self.assertRaises(report.Unknown):report.compare_records(rows,receipts+[receipts[0]])

    def test_latest_time_ledger_is_used(self):
        old=report.read(report.ORIGIN/'final_delivery_accounting.json')['time']
        now=dt.datetime.now(dt.timezone.utc);actual=report.budget(now,now)
        self.assertEqual(actual['prior_end_to_end_s'],old['cumulative_end_to_end_delivery_upper_s'])
        self.assertEqual(actual['prior_delivery_s'],old['recovery_delivery_and_handoff_upper_s'])
        self.assertGreater(actual['prior_end_to_end_s'],old['cumulative_end_to_end_booked_upper_s'])

    def test_no_numerical_or_search_module_imports(self):
        for file in (report.HERE/'local_report.py',Path(__file__)):
            tree=ast.parse(file.read_text(encoding='utf-8'))
            imported=[]
            for node in ast.walk(tree):
                if isinstance(node,ast.Import):imported.extend(n.name for n in node.names)
                elif isinstance(node,ast.ImportFrom):imported.append(node.module or '')
            self.assertFalse(any(x.startswith(('numpy','jax','torch','profit_','timed_search','feasible_archive_worker','completion_lookahead')) for x in imported))
        self.assertFalse(any(x in sys.modules for x in ('profit_core','profit_neural','profit_search','timed_search','jax','numpy')))


if __name__=='__main__':unittest.main(verbosity=2)
