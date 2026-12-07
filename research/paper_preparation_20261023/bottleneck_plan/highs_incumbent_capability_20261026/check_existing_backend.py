"""Inspect and submit archived starts to HiGHS without running optimization."""
import json
from pathlib import Path
import shlex
import sys
import traceback

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/tools').is_dir())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport
transport.LOCAL = OUT

CODE = r'''
import inspect,json,platform,importlib.util
from pathlib import Path
import numpy as np
import scipy
from scipy.sparse import load_npz
from scipy.optimize import milp
from scipy.optimize._highspy import _core as core
from scipy.optimize._highspy import _highs_wrapper as wrapper_module

root=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090')
request=json.loads((root/'inputs/P0/numerical_request_DRAFT.json').read_text())
ids=request['context_ids_in_order']
probe=core._Highs()
names=('passModel','setSolution','getSolution','getLp','getInfo','getModelStatus','getObjectiveValue','version','githash')
report=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
 core_file=core.__file__,wrapper_file=wrapper_module.__file__,public_milp_signature=str(inspect.signature(milp)),
 highspy_separate_package_present=importlib.util.find_spec('highspy') is not None,
 methods={name:hasattr(probe,name) for name in names},
 setSolution_doc=getattr(getattr(probe,'setSolution',None),'__doc__',None),
 highs_version=probe.version() if hasattr(probe,'version') else None,
 highs_githash=probe.githash() if hasattr(probe,'githash') else None,
 wrapper_source=inspect.getsource(wrapper_module._highs_wrapper),
 solver_run_calls=0,presolve_calls=0,route_requests=0,original_customer_TXT_reads=0,
 model_builds_from_customer_data=0,model_pass_calls=0,start_submission_calls=0,remote_writes=0,contexts=[])
report['highs_solution_fields']=[name for name in dir(core.HighsSolution()) if not name.startswith('_')]
del probe
if all(report['methods'][name] for name in ('passModel','setSolution','getSolution','getLp','getModelStatus')):
 for ident in ids:
  directory=root/'outputs/contexts'/ident
  arrays=np.load(directory/'model_arrays.npz',allow_pickle=False)
  A=load_npz(directory/'matrix.npz').tocsc()
  x=np.load(directory/'baseline_embedding.npz',allow_pickle=False)['x']
  baseline=json.loads((directory/'baseline_embedding.json').read_text())
  metadata=json.loads((directory/'model_metadata.json').read_text())
  raw=json.loads((directory/'solver_result.json').read_text())
  h=core._Highs()
  option_status={name:str(h.setOptionValue(name,value)) for name,value in
    (('output_flag',False),('threads',1),('presolve','on'),('time_limit',119.),('mip_rel_gap',0.))}
  lp=core.HighsLp();lp.num_col_=len(x);lp.num_row_=A.shape[0]
  lp.a_matrix_.num_col_=len(x);lp.a_matrix_.num_row_=A.shape[0]
  lp.a_matrix_.format_=core.MatrixFormat.kColwise
  lp.col_cost_=arrays['c'];lp.col_lower_=arrays['lower'];lp.col_upper_=arrays['upper']
  lp.row_lower_=arrays['row_lower'];lp.row_upper_=arrays['row_upper']
  lp.a_matrix_.start_=A.indptr;lp.a_matrix_.index_=A.indices;lp.a_matrix_.value_=A.data
  lp.integrality_=[core.HighsVarType(int(i)) for i in arrays['integrality']]
  before_status=str(h.getModelStatus())
  passed=h.passModel(lp);report['model_pass_calls']+=1
  supplied=core.HighsSolution();supplied.col_value=x
  submitted=h.setSolution(supplied);report['start_submission_calls']+=1
  retained=h.getSolution();native=h.getLp();y=np.asarray(retained.col_value)
  rv=np.asarray(retained.row_value)
  cost=np.asarray(native.col_cost_);lo=np.asarray(native.col_lower_);hi=np.asarray(native.col_upper_)
  rlo=np.asarray(native.row_lower_);rhi=np.asarray(native.row_upper_)
  integers=np.asarray(arrays['integrality'],dtype=bool)
  objective=float(cost@y);model_U=float(metadata['nominal'])-objective
  row_violation=float(max(0.,np.max(rlo-rv,initial=0.),np.max(rv-rhi,initial=0.)))
  bounds_violation=float(max(0.,np.max(lo-y,initial=0.),np.max(y-hi,initial=0.)))
  row=dict(id=ident,columns=len(x),rows=A.shape[0],option_status=option_status,
    pass_model_status=str(passed),set_solution_status=str(submitted),
    value_valid=bool(retained.value_valid),dual_valid=bool(retained.dual_valid),
    finite_full_vector=bool(len(y)==len(x) and np.all(np.isfinite(y))),
    max_column_roundtrip_error=float(np.max(np.abs(x-y),initial=0.)),
    maximum_native_row_violation=row_violation,maximum_bound_violation=bounds_violation,
    maximum_integrality_violation=float(np.max(np.abs(y[integers]-np.rint(y[integers])),initial=0.)),
    native_retained_model_U=model_U,archived_B_U=baseline['baseline_U'],
    objective_bridge_error=abs(model_U-baseline['baseline_U']),
    model_status_before=before_status,model_status_after=str(h.getModelStatus()),
    info_valid_before_run=bool(h.getInfo().valid),
    mip_feasibility_tolerance=str(h.getOptionValue('mip_feasibility_tolerance')),
    old_solver_gap_uncertified=raw.get('mip_gap'))
  row['submission_checks_pass']=str(passed)=='HighsStatus.kOk' and str(submitted)=='HighsStatus.kOk' and row['value_valid'] and row['finite_full_vector'] and max(row['max_column_roundtrip_error'],row_violation,bounds_violation,row['maximum_integrality_violation'],row['objective_bridge_error'])<=1e-7
  report['contexts'].append(row)
  del h,lp,supplied,retained,native,arrays,A,x,y
report['all_eight_submissions_pass']=len(report['contexts'])==8 and all(row['submission_checks_pass'] for row in report['contexts'])
report['status']='ARCHIVED_START_SUBMISSION_VERIFIED_NO_OPTIMIZATION' if report['all_eight_submissions_pass'] else 'CAPABILITY_OR_SUBMISSION_NOT_CONFIRMED'
report['runtime_MIP_incumbent_adoption_verified']=False
print(json.dumps(report))
'''

if __name__ == '__main__':
    destination = OUT / 'existing_backend_submission.json'
    if destination.exists():
        raise FileExistsError('Read the existing probe result')
    command = ('env PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '
               'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '
               'taskset -c 1 timeout --kill-after=2s 90s /home/hzeng/envs/MASKCO_env/bin/python -B -c '
               + shlex.quote(CODE))
    client = None
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        result = json.loads(transport.remote_exec(client, command))
        with destination.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        printable = {key:value for key,value in result.items() if key not in ('wrapper_source','setSolution_doc')}
        print(json.dumps(printable, ensure_ascii=False))
    except BaseException as exc:
        with (OUT / 'probe_failure.json').open('x', encoding='utf-8') as stream:
            json.dump(dict(error=type(exc).__name__+': '+str(exc),traceback=traceback.format_exc(),retry=False),stream,ensure_ascii=False,indent=2)
        raise
    finally:
        if client is not None:
            client.close()
