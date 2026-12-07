"""One archived full-B submission and readback, without optimization."""
import json
import os
from pathlib import Path
import time

OUT = Path(__file__).resolve().parent
started = time.perf_counter()
if (OUT/'readback_started.json').exists():
    raise FileExistsError('The sole submission-only attempt already started')
(OUT/'readback_started.json').write_text(json.dumps(dict(passModel_limit=1,setSolution_limit=1,getSolution_limit=1,run_limit=0)))
assert sorted(os.sched_getaffinity(0)) == [1]
assert all(os.environ.get(k)==v for k,v in dict(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1').items())
from isolated_incumbent_adapter import prepare_start
evidence=json.loads((OUT/'first_context_evidence.json').read_text())
high,record=prepare_start(evidence['archive'],evidence['normalization'],evidence['submission'],OUT/'submission_native.log')
assert record['counts']==dict(passModel=1,setSolution=1,getSolution=1,run=0,solve=0,presolve=0,clear=0)
assert not record['runtime_adoption_verified'] and not record['info_valid_before_run']
record.update(build_identity='222cce7+storage_guard_v1', full_process_s=time.perf_counter()-started,
              cpu_affinity=sorted(os.sched_getaffinity(0)), route_evaluations=0, solver_calls=0)
assert record['full_process_s']<=60
(OUT/'readback_result.json').write_text(json.dumps(record,indent=2,allow_nan=False))
print(json.dumps(record),flush=True)
