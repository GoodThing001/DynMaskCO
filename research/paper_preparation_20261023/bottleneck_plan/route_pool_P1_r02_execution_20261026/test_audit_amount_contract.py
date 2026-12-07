"""Exercise the real audit writer and archived-amount interface with a mock oracle."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import psutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'payload/source'))
from runtime import audit_endpoint,Ledger,read
from route_pool import archived_amounts


@dataclass
class OracleRecord:
    net_benefit:float=95.
    quality_loss_value:float=2.
    distance:float=1.
    refrigeration_cost:float=2.
    min_quality:float=.9


class MockModel:
    def route(self,route):return OracleRecord()
    def solution(self,routes,enforce_quality):
        if enforce_quality is not True:raise AssertionError('strict quality must be enabled')
        return [self.route(r) for r in routes]


class AuditAmountContract(unittest.TestCase):
    def test_actual_audit_output_matches_all_archived_amount_fields(self):
        # IDs are an artificial coverage fixture, with no coordinates, demand or physical model.
        routes=[list(range(1,101))]
        pool=dict(n_customers=100,nominal_U=100.,columns=[dict(column=0,route=routes[0],loss_cost_U=5.,
            archived_route=dict(net_benefit=95.,quality_loss_value=2.,distance=1.,refrigeration_cost=2.,min_quality=.9))])
        task=SimpleNamespace(model=MockModel(),c={'money':{'distance_U_per_km':1.}})
        def mock_independent(task,route,strict,meter,stream,label):
            meter.request('route_requests')
            record=dict(net_benefit=95.)
            stream.write(json.dumps(record)+'\n')
            return record,0.
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            directory=Path(tmp);ledger=Ledger(directory)
            with patch.dict(sys.modules,{'economic_shortlist_phaseA':SimpleNamespace(independent_route=mock_independent)}):
                audit=audit_endpoint(task,routes,ledger,directory)
            persisted=read(directory/'endpoint.json')
            amounts=archived_amounts(pool,routes)
            errors={k:persisted['strict_score'][k]-amounts[k] for k in amounts}
            self.assertEqual(errors,{k:0. for k in amounts})
            self.assertEqual(audit,persisted)
            self.assertEqual(persisted['status'],'PASS_STRICT_AND_INDEPENDENT')
            self.assertEqual(persisted['strict_score']['equivalent_loss_cost_U'],5.)
            self.assertEqual(dict(ledger.count),dict(strict=1,independent=1,solver_calls=0,states_started=1,states_complete=1))


if __name__=='__main__':
    process=psutil.Process();process.cpu_affinity([process.cpu_affinity()[0]])
    start=time.perf_counter()
    with (HERE/'integration_tests.log').open('x',encoding='utf-8') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AuditAmountContract))
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
        failures=len(result.failures),errors=len(result.errors),elapsed_s=time.perf_counter()-start,
        affinity=process.cpu_affinity(),GPU=False,real_instance_reads=0,real_route_evaluations=0,
        weights_loaded=0,forwards=0,solver_calls=0,mock_oracle_strict_calls=1,mock_oracle_independent_calls=1,
        inherited_checks_rerun=0)
    (HERE/'integration_tests.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record));raise SystemExit(0 if result.wasSuccessful() else 1)
