"""One import/layout/input preflight; no model construction or evaluation."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import sys


def main():
    root=Path(__file__).resolve().parents[1]
    import pool_worker as worker
    import server_launcher as launcher
    from isolated_core import core,identity
    import project_paths,profit_core,economic_shortlist_phaseA
    import fixed_skeleton_gap_model,returned_endpoint_gate,route_pool
    import psutil
    request,pools=worker.validate_inputs()
    assert request['P1_authorized'] and not request['P2_authorized']
    assert worker.OUT==launcher.OUT==root/'outputs'
    assert launcher.WORKER.resolve()==Path(worker.__file__).resolve()
    assert Path(core.__file__).resolve()==Path(identity['artifact']).resolve()
    assert sys.modules['scipy.optimize._highspy._core'] is core
    base=worker.BASE
    project_paths.validate_layout()
    assert Path(project_paths.__file__).resolve()==base/'scripts/project_paths.py'
    assert Path(profit_core.__file__).resolve()==base/'scripts/static_profit/profit_core.py'
    assert Path(economic_shortlist_phaseA.__file__).resolve()==base/'scripts/static_profit/economic_shortlist_phaseA.py'
    assert Path(fixed_skeleton_gap_model.__file__).resolve()==root/'source/fixed_skeleton_gap_model.py'
    assert Path(returned_endpoint_gate.__file__).resolve()==root/'source/returned_endpoint_gate.py'
    assert Path(route_pool.__file__).resolve()==root/'source/route_pool.py'
    versions={k:importlib.metadata.version(k) for k in ('numpy','scipy','psutil')}
    assert versions==dict(numpy='2.2.6',scipy='1.15.3',psutil='7.2.1') and platform.python_version()=='3.10.19'
    assert sys.executable=='/home/hzeng/envs/MASKCO_env/bin/python'
    assert psutil.Process().cpu_affinity()==[1]
    tools={k:shutil.which(k) for k in ('bash','tmux','taskset','timeout')}
    assert all(v=='/usr/bin/'+k for k,v in tools.items())
    record=dict(status='PASS_ACTUAL_PAYLOAD_PREFLIGHT',worker=str(worker.__file__),OUT=str(worker.OUT),
        binding=identity,versions=versions,CPU=1,GPU=False,tools=tools,
        profit_core=profit_core.__file__,independent_auditor=economic_shortlist_phaseA.__file__,
        original_TXT_reads=0,solver_calls=0,native_model_loads=0,route_evaluations=0,resource_admission_attempts=0,
        pool_ids=[p['id'] for p in pools],columns=[len(p['columns']) for p in pools])
    (root/'preflight.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record))


if __name__=='__main__':main()
