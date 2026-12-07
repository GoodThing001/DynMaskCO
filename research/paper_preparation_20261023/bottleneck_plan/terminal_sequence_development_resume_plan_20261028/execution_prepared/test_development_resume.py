"""Data-free regressions for the development-stage continuation interfaces."""
import copy
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import numpy as np
import terminal_sequence_development_worker as worker
import terminal_sequence_development_support as support
import terminal_sequence_development_report as report

SCRATCH=Path(sys.argv.pop(1)) if len(sys.argv)>1 and not sys.argv[1].startswith('-') else Path.cwd()/'development_regression_scratch'
SCRATCH.mkdir(parents=True,exist_ok=True)

def head(name):
    shapes=dict(w1=(24,32),b1=(32,),w2=(32,),b2=(1,))
    p={k:np.full(shape,.125,np.float64) for k,shape in shapes.items()}
    state=dict(step=512,m={k:np.full_like(v,.25) for k,v in p.items()},v={k:np.full_like(v,.5) for k,v in p.items()})
    return dict(p=p,optimizer=state,env_rng=np.random.default_rng(101),action_rng=np.random.default_rng(202))

class DevelopmentTests(unittest.TestCase):
    def setUp(self):self.root=Path(tempfile.mkdtemp(dir=SCRATCH))

    def test_01_skip_13_retry_once_no_double_charge(self):
        origin=self.root/'origin';out=self.root/'outputs';out.mkdir();(origin/'development512/cells').mkdir(parents=True)
        (origin/'checkpoints/512').mkdir(parents=True);heads={n:head(n) for n in support.HEADS}
        for n,h in heads.items():worker.original.policy.checkpoint(origin/'checkpoints/512'/(n+'.npz'),h['p'],h['optimizer'],worker.original.head_metadata(n,h))
        cells=worker.matrix(512);inherited=[r['id'] for r in cells[:13]]
        def record(cell):return dict(cell,final=dict(net_benefit_U=1.),history=[dict(routes=[],score={})],routes=[],failure=None,
            selected_incumbent_in_budget=True,timing=dict(budget_s=60,search_finished_s=60,closing_audit_s=0))
        for cell in cells[:13]:support.write(origin/'development512/cells'/(cell['id']+'.json'),record(cell))
        budget=types.SimpleNamespace(origin=origin,spec=dict(inherited_valid_ids=inherited),remaining=lambda *a:800)
        ledger=dict(maskco_forwards=0,search_units_started=14,search_units_complete=13,online_core_accounted_s=827.641672489,post_seconds=0)
        quota=worker.Quota(ledger,cells={support.RETRY:1329103});calls=[]
        def solve(cell,predictor,model,q,folder,l,context):
            calls.append(cell['id']);q.begin_cell(cell['id']);q.route(3);q.independent_route();q.phase='closing';q.route()
            value=record(cell);value.update(counts=dict(route_requests=4,online_independent_routes=1),quota=q.snapshot(),phase_seconds={})
            support.write(folder/'cells'/(cell['id']+'.json'),value);q.end_cell();return value
        def child(cell,q,folder,env,entry):return solve(cell,None,None,q,folder,ledger,{})
        with patch.object(worker.original,'solve_neural',solve),patch.object(worker.original.accounting,'launch_child',child),\
             patch.object(worker.original,'protection',lambda *a:nullcontext()),patch.object(worker.original,'alns_environment',lambda p:{}),\
             patch.object(worker.original,'audit_states',lambda *a:dict(status='PASS_REQUIRED_STATES',routes=0)),\
             patch.object(worker.original,'aggregate',lambda *a:dict(means={})): 
            worker.panel(512,None,heads,quota,out,ledger,1e20,lambda *a,**k:None,types.SimpleNamespace(check=lambda:None),
                dict(development_resume=dict(recovery_reserve_s=600)),budget,{})
        self.assertEqual(calls,[c['id'] for c in cells[13:]])
        self.assertEqual(calls.count(support.RETRY),1);self.assertEqual(ledger['search_units_started'],73)
        self.assertEqual(ledger['search_units_complete'],72);self.assertEqual(quota.core,59*3)
        self.assertEqual(quota.cells[support.RETRY],1329106)

    def test_02_restore_parameters_adam_rng_next_513(self):
        for name in support.HEADS:
            h=head(name);path=self.root/(name+'.npz');policy=worker.original.policy
            policy.checkpoint(path,h['p'],h['optimizer'],worker.original.head_metadata(name,h));restored=support.restore_head(path,policy)
            for key in policy.KEYS:
                np.testing.assert_array_equal(restored['p'][key],h['p'][key])
                for part in ('m','v'):np.testing.assert_array_equal(restored['optimizer'][part][key],h['optimizer'][part][key])
            for rng in ('env_rng','action_rng'):
                self.assertEqual(restored[rng].bit_generator.state,h[rng].bit_generator.state)
                np.testing.assert_array_equal(restored[rng].random(5),h[rng].random(5))
            policy.adam_update(restored['p'],restored['optimizer'],{k:np.zeros_like(v) for k,v in restored['p'].items()})
            self.assertEqual(restored['optimizer']['step'],513)

    def test_03_environment_list_and_cached_H(self):
        planned=[dict(id=i,source_id='fixture',case='r101',removed=[]) for i in range(1024)]
        support.write(self.root/'environment_plan.json',planned);support.write(self.root/'sources.json',dict(fixture=dict(routes=[],task={})))
        env=[dict(row,source_routes=[],task={},baseline_score=dict(independently_audited=True)) for row in planned]
        (self.root/'environments.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in env),encoding='utf-8')
        np.savez_compressed(self.root/'environment_heatmaps.npz',H=np.zeros((1024,101,101),np.float32))
        loaded,heat=support.load_environments(self.root,self.root);self.assertEqual(len(loaded),1024);self.assertEqual(heat.shape,(1024,101,101))
        (self.root/'environment_heatmaps.npz').unlink()
        with self.assertRaises(FileNotFoundError):support.load_environments(self.root,self.root)

    def test_04_observation_failure_never_signals(self):
        import os
        def broken():return [].keys()
        with patch.object(os,'kill',side_effect=AssertionError('observer signaled worker')) as kill:
            self.assertIsNone(support.observe(broken,self.root/'list_error.json'))
            self.assertIsNone(support.observe(lambda:'\u2212'.encode('ascii'),self.root/'display_error.json'))
            kill.assert_not_called()
        self.assertEqual(support.read(self.root/'list_error.json')['worker_action'],'none')

    def test_05_retry_event_cost_subtracts_historical_core(self):
        r=dict(counts=dict(route_requests=11,online_independent_routes=2,forward_attempts=1),quota=dict(cell_core_strict=1329110))
        cost=support.incremental_cell_cost(r,1329103)
        self.assertEqual(cost,dict(prep_strict=0,core_strict=7,post_closing_strict=4,independent=2,forward_attempts=1))
        with self.assertRaises(ValueError):support.incremental_cell_cost(r)

    def test_06_report_counts_history_once_and_new_131(self):
        oldbase=dict(prep_strict=10,core_strict=20,post_closing_strict=1,independent=2,forward_attempts=3,total=33)
        origin=dict(prep_strict=30,core_strict=150,post_closing_strict=15,independent=16,forward_attempts=17,total=211)
        old_receipts=[dict(prep_strict=20,core_strict=130,post_closing_strict=14,independent=14,forward_attempts=14)]
        report.check_reconstruction(oldbase,origin,old_receipts)
        new=[dict(prep_strict=0,core_strict=1,post_closing_strict=1,independent=1,forward_attempts=1) for _ in range(131)]
        end=dict(origin)
        for key in report.POOLS:end[key]+=sum(row[key] for row in new)
        end['total']=sum(end[k] for k in report.POOLS[:4])
        self.assertEqual(report.check_reconstruction(origin,end,new)['core_strict'],131)
        self.assertEqual(14+len(new),145);self.assertEqual(13+len(new),144)
        with self.assertRaises(ValueError):report.check_reconstruction(origin,end,old_receipts+new)

if __name__=='__main__':unittest.main(verbosity=2)
