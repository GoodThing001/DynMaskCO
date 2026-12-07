"""Real cross-process ledger regressions, exclusively in temporary directories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'comparison_methods_v2'))
from budget_ledger import reserve,bootstrap,read,counts,key

def setting(i=0,**changes):
    d=dict(method='CaDA',fold=0,checkpoint_sha256=key(['checkpoint',i]),source={'adapter.py':key('source-v2')},
        backend='cpu',starts=4,seconds=60,seed=1000,cpu_threads=1,
        training_conditions=[dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)],training_identity_sha256=key('train-v2'))
    d.update(changes);return d

class BudgetTests(unittest.TestCase):
    def setUp(self):
        parent=Path(__file__).resolve().parents[3]/'CC_Compare/results/ten_methods_20261021/run02/isolated_test_ledgers'
        parent.mkdir(parents=True,exist_ok=True)
        self.root=Path(tempfile.mkdtemp(dir=parent));self.ledger=self.root/'global.json'
    def tearDown(self):pass  # Retain isolated fixtures, including failed races; discovery excludes this tree.
    def book(self,s,label):return reserve(s,self.root/label/'receipt.json',ledger=self.ledger,paths=[])
    def test_exact_repeat_alias_numeric_and_new_study(self):
        a=self.book(setting(study_id='old_study',output_dir='old/output'),'runA')
        b=self.book(setting(method='cAdA',seconds=60.,study_id='entirely_new_study',output_dir='new/output'),'new_studyB')
        self.assertEqual((a['total'],b['total']),(1,1));self.assertTrue(b['duplicate_configuration'])
        self.assertEqual(a['configuration_id'],b['configuration_id'])
    def test_weights_source_backend_and_conditions_bind(self):
        self.book(setting(),'one')
        self.assertEqual(self.book(setting(1),'two')['total'],2)
        self.assertEqual(self.book(setting(source={'adapter.py':key('newsource')}),'three')['total'],3)
        self.assertEqual(self.book(setting(backend='cuda'),'four')['total'],4)
        self.assertEqual(self.book(setting(training_conditions=[dict(profile='fast_Product2',minimum_quality=.85,value_multiplier=1)]),'five')['total'],5)
    def test_legacy_receipts_union_across_studies_and_failure_charged(self):
        paths=[]
        for i in range(2):
            p=self.root/f'legacy{i}.json';p.write_text(json.dumps(dict(method='CaDA',fold=0,configuration_id='legacy-'+str(i),settings=setting(i))),encoding='utf-8');paths.append(p)
        duplicate=self.root/'copied_failure_receipt.json';duplicate.write_bytes(paths[0].read_bytes());paths.append(duplicate)
        state=bootstrap(self.ledger,paths);self.assertEqual(state['CaDA|0']['used'],2)
        r=self.book(setting(2),'new_study');self.assertEqual(r['total'],3)
        # A crash after reservation is still charged, with no result required.
        r2=self.book(setting(3),'failed_run');self.assertEqual(r2['total'],4)
    def test_concurrent_processes_cannot_exceed_cap(self):
        for i in range(11):self.book(setting(i),f'initial{i}')
        entry=Path(__file__).resolve().parents[1]/'comparison_methods_v2/budget_ledger.py'
        children=[]
        for i in (11,12):
            settings=self.root/f'settings{i}.json';settings.write_text(json.dumps(setting(i)),encoding='utf-8')
            cmd=[sys.executable,'-B',str(entry),'reserve','--ledger',str(self.ledger),'--settings',str(settings),
                '--receipt',str(self.root/f'parallel{i}.json'),'--no-discovery']
            children.append(subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE))
        outcomes=[c.communicate(timeout=30) for c in children]
        self.assertEqual(sorted(c.returncode for c in children),[0,1])
        self.assertEqual(counts(read(self.ledger))['CaDA|0']['used'],12)
        self.assertIn(b'Validation cap exhausted',b''.join(o[1] for o in outcomes))
    def test_exhausted_base_cannot_reserve_new_alias(self):
        for i in range(12):self.book(setting(i,method='maskco_base'),f'base{i}')
        with self.assertRaises(ValueError):self.book(setting(13,method='objective_adapted_MaskCO'),'forbidden')

if __name__=='__main__':unittest.main()
