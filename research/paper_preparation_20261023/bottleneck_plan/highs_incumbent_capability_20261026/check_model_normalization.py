"""Explain model-load warnings using archived matrices; no optimization."""
import json
from pathlib import Path
import re
import shlex
import sys

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/tools').is_dir())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport
transport.LOCAL = OUT

CODE = r'''
import json
from pathlib import Path
import numpy as np
from scipy.sparse import load_npz,csc_array
from scipy.optimize._highspy import _core as core
root=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090')
request=json.loads((root/'inputs/P0/numerical_request_DRAFT.json').read_text())
rows=[]
for ident in request['context_ids_in_order']:
 directory=root/'outputs/contexts'/ident
 z=np.load(directory/'model_arrays.npz',allow_pickle=False)
 A=load_npz(directory/'matrix.npz').tocsc()
 h=core._Highs();h.setOptionValue('output_flag',False);h.setOptionValue('threads',1)
 h.setOptionValue('presolve','on');h.setOptionValue('time_limit',119.);h.setOptionValue('mip_rel_gap',0.)
 lp=core.HighsLp();lp.num_col_=A.shape[1];lp.num_row_=A.shape[0]
 lp.a_matrix_.num_col_=A.shape[1];lp.a_matrix_.num_row_=A.shape[0];lp.a_matrix_.format_=core.MatrixFormat.kColwise
 lp.col_cost_=z['c'];lp.col_lower_=z['lower'];lp.col_upper_=z['upper'];lp.row_lower_=z['row_lower'];lp.row_upper_=z['row_upper']
 lp.a_matrix_.start_=A.indptr;lp.a_matrix_.index_=A.indices;lp.a_matrix_.value_=A.data
 lp.integrality_=[core.HighsVarType(int(v)) for v in z['integrality']]
 status=h.passModel(lp);native=h.getLp()
 matrix=csc_array((np.asarray(native.a_matrix_.value_),np.asarray(native.a_matrix_.index_),np.asarray(native.a_matrix_.start_)),shape=A.shape)
 threshold=h.getOptionValue('small_matrix_value')[1]
 expected=A.copy();small=np.abs(expected.data)<=threshold;count=int(np.count_nonzero(small))
 small_max=float(np.max(np.abs(expected.data[small]),initial=0.));expected.data[small]=0.;expected.eliminate_zeros()
 difference=(matrix-expected).tocoo()
 array_differences={name:float(np.max(np.abs(np.asarray(getattr(native,field))-z[name]),initial=0.)) for name,field in
  (('c','col_cost_'),('lower','col_lower_'),('upper','col_upper_'))}
 # Bounds are finite in this archived model; row bounds may be infinite.
 for name,field in (('row_lower','row_lower_'),('row_upper','row_upper_')):
  a=np.asarray(getattr(native,field));b=z[name]
  finite=np.isfinite(b)
  array_differences[name]=float(np.max(np.abs(a[finite]-b[finite]),initial=0.))
  array_differences[name+'_infinities_equal']=bool(np.array_equal(np.isposinf(a),np.isposinf(b)) and np.array_equal(np.isneginf(a),np.isneginf(b)))
 row=dict(id=ident,pass_model_status=str(status),small_matrix_threshold=float(threshold),ignored_coefficients=count,
  maximum_ignored_absolute_value=small_max,archived_nnz=A.nnz,native_nnz=matrix.nnz,
  expected_normalized_nnz=expected.nnz,max_difference_from_expected_normalized=float(np.max(np.abs(difference.data),initial=0.)),
  array_differences=array_differences,integrality_equal=all(int(a)==int(b) for a,b in zip(native.integrality_,z['integrality'])),
  model_status=str(h.getModelStatus()))
 rows.append(row)
 del h,native,lp,z,A,matrix,expected,difference
print(json.dumps(dict(contexts=rows,model_pass_calls=len(rows),set_solution_calls=0,run_calls=0,presolve_calls=0,
 route_requests=0,original_customer_TXT_reads=0,remote_writes=0)))
'''

if __name__ == '__main__':
    destination = OUT / 'model_normalization.json'
    if destination.exists():
        raise FileExistsError('Read the existing normalization record')
    command = ('env PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '
               'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '
               'taskset -c 1 timeout --kill-after=2s 60s /home/hzeng/envs/MASKCO_env/bin/python -B -c '
               + shlex.quote(CODE))
    client = None
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        result = json.loads(transport.remote_exec(client, command))
        log = (ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p05_5090/download/outputs/numeric.log').read_text(encoding='utf-8')
        matches = re.findall(r'WARNING: LP matrix packed vector contains (\d+) \|values\|', log)
        result['p05_archived_warning_counts'] = [int(v) for v in matches]
        result['warning_counts_match_p05'] = [r['ignored_coefficients'] for r in result['contexts']] == result['p05_archived_warning_counts']
        with destination.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps(result, ensure_ascii=False,allow_nan=False))
    finally:
        if client is not None:
            client.close()
