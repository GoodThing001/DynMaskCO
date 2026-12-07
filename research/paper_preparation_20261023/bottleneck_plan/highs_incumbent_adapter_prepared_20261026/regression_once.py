"""One remote archive-only adapter regression, with no optimization entrypoint."""
import ast
import datetime
import json
from pathlib import Path
import shlex
import sys
import time
import traceback

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/tools').is_dir())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport
transport.LOCAL = OUT


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def main():
    if (OUT / 'regression_attempt.json').exists():
        raise FileExistsError('The one regression attempt is already recorded')
    source = (OUT / 'incumbent_adapter.py').read_text(encoding='utf-8')
    forbidden = {'run', 'solve', 'presolve', 'milp', 'clear', 'clearModel', 'clearSolver'}
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', None)
            if called in forbidden:
                raise ValueError('Preparation source contains a forbidden call: ' + called)
    capability = OUT.parent / 'highs_incumbent_capability_20261026'
    normalization = json.loads((capability / 'model_normalization.json').read_text())['contexts'][0]
    submission = json.loads((capability / 'existing_backend_submission.json').read_text())['contexts'][0]
    ident = 'r101_1006_wall60_U_iteration1071'
    assert normalization['id'] == submission['id'] == ident
    remote_root = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090'
    code = '''import json,os,platform,time,traceback
started=time.perf_counter()
try:
 namespace={'__name__':'prepared_incumbent_adapter'}
 exec(compile(%r,'incumbent_adapter.py','exec'),namespace)
 assert sorted(os.sched_getaffinity(0))==[1]
 assert all(os.environ.get(k)==v for k,v in dict(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1').items())
 high,record=namespace['prepare_start'](%r,%r,%r)
 assert record['counts']==dict(passModel=1,setSolution=1,getSolution=1,run=0,solve=0,presolve=0,clear=0)
 assert not record['initial_incumbent_verified'] and not record['runtime_adoption_verified']
 record.update(python=platform.python_version(),cpu_affinity=sorted(os.sched_getaffinity(0)),environment={k:os.environ.get(k) for k in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},full_process_s=time.perf_counter()-started,route_evaluations=0,original_customer_TXT_reads=0,weight_loads=0,forwards=0,training_updates=0,remote_files_written=0)
 assert record['python']=='3.10.19' and record['full_process_s']<60
 print('ADAPTER_RESULT_JSON='+json.dumps(record,allow_nan=False),flush=True)
except BaseException as exc:
 print('ADAPTER_FAILURE_JSON='+json.dumps(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())),flush=True)
 raise
''' % (source, remote_root + '/outputs/contexts/' + ident, normalization, submission)
    command = ('env PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '
               'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '
               '/usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 60s '
               '/home/hzeng/envs/MASKCO_env/bin/python -B -c ' + shlex.quote(code))
    (OUT / 'actual_regression_command.txt').write_text(command + '\n', encoding='utf-8')
    save('static_call_review.json', dict(status='PASS_NO_OPTIMIZATION_OR_CLEAR_CALLS',
         checked_file='incumbent_adapter.py', forbidden_call_names=sorted(forbidden),
         passModel_call_sites=1, setSolution_call_sites=1, allowed_context=ident))
    save('regression_attempt.json',dict(attempt=1, retries=0, context=ident,
         started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
         limit_s=60, remote_source_execution='in memory; no remote deployment files',
         authorized_solver_calls=0, passModel_limit=1, setSolution_limit=1))
    client = None
    started = time.perf_counter()
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        stdout = transport.remote_exec(client, command)
        (OUT / 'regression_native_stdout.log').write_text(stdout, encoding='utf-8')
        lines = [line for line in stdout.splitlines() if line.startswith('ADAPTER_RESULT_JSON=')]
        if len(lines) != 1:
            raise ValueError('Regression did not return exactly one completion record')
        result = json.loads(lines[0].split('=', 1)[1])
        result['transport_and_regression_wall_s'] = time.perf_counter() - started
        save('regression_result.json', result)
        print(json.dumps(result, ensure_ascii=False))
    except BaseException as exc:
        save('regression_failure.json', dict(type=type(exc).__name__, message=str(exc),
             traceback=traceback.format_exc(), elapsed_s=time.perf_counter()-started,
             status='NOT_COMPLETE', automatic_retry=False))
        raise
    finally:
        if client is not None:
            client.close()


if __name__ == '__main__':
    main()
