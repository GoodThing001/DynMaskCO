"""Read deployed interfaces and paths without invoking numerical operations."""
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
import os,sys,json,shutil,subprocess,importlib.util,platform
from pathlib import Path
import numpy,scipy,psutil
from scipy.optimize import milp
from scipy.sparse import csc_array
base=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem')
p03=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090')
p04=p03.with_name('p04_5090')
sys.path[:0]=[str(p03/'source'),str(base/'scripts'),str(base/'scripts/static_profit')]
import project_paths,profit_core,fixed_skeleton_gap_model
spec=importlib.util.spec_from_file_location('review_only_worker',p03/'source/fixed_skeleton_gap_remote.py')
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
spec2=importlib.util.spec_from_file_location('review_only_launcher',p03/'source/server_launcher.py')
launcher=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(launcher)
raw=(p03/'job.sh').read_bytes()
corrected=('\n'.join(raw.decode('utf-8').replace('p03_5090','p04_5090').splitlines())+'\n').encode('utf-8')
syntax=subprocess.run(['bash','-n'],input=corrected,capture_output=True,timeout=10)
request=json.loads((p03/'inputs/P0/numerical_request_DRAFT.json').read_text())
contexts=json.loads((p03/'inputs/archived_contexts8_DRAFT.json').read_text())['contexts']
config=json.loads((base/'configs/static_delivery/publication_model_v1.json').read_text())
data=base/config['dataset']['root']
case_paths={case:[str(p) for p in data.glob('*.txt') if p.stem.lower()==case] for case in request['scope']['cases']}
folds=json.loads((base/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json').read_text())
report=dict(status='READ_ONLY_REMOTE_ENGINEERING_REVIEW',python=platform.python_version(),executable=sys.executable,
 versions=dict(numpy=numpy.__version__,scipy=scipy.__version__,psutil=psutil.__version__),
 module_files=dict(numpy=numpy.__file__,scipy=scipy.__file__,profit_core=profit_core.__file__,project_paths=project_paths.__file__,model=fixed_skeleton_gap_model.__file__),
 launch_worker_p03_paths_agree=launcher.OUT==worker.OUT==p03/'outputs',p03_P0_paths_agree=launcher.P0==worker.P0==p03/'inputs/P0',
 launcher_worker_path=str(launcher.WORKER),tools={name:shutil.which(name) for name in ('bash','tmux','taskset','timeout')},
 p04_remote_target_exists=p04.exists(),p03_CRLF_count=raw.count(b'\r\n'),candidate_job_CR_count=corrected.count(b'\r'),
 candidate_job_bash_n_exit=syntax.returncode,candidate_job_bash_n_stderr=syntax.stderr.decode('utf-8','replace'),
 archived_context_IDs_match=[c['id'] for c in contexts]==request['context_ids_in_order'],archived_context_count=len(contexts),
 case_paths=case_paths,original_instance_paths_unique=all(len(v)==1 for v in case_paths.values()),
 fold0_train_cases_match=all(c in folds['folds'][0]['train'] for c in request['scope']['cases']),
 layout=project_paths.validate_layout(),solver_interface_imported=callable(milp),sparse_interface_imported=callable(csc_array),
 environment={k:os.environ.get(k) for k in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},
 p03_outputs_exists=(p03/'outputs').exists(),original_customer_TXT_reads=0,route_evaluations=0,solver_calls=0,
 weights_loaded=0,forwards=0,training_updates=0,resource_admission_attempts=0,tmux_launches=0,remote_writes=0)
print(json.dumps(report))
'''

if __name__ == '__main__':
    destination = OUT / 'remote_readonly_review.json'
    if destination.exists():
        raise FileExistsError('Review already recorded; read the existing result')
    command = ('env PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '
               'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 '
               'taskset -c 1 timeout --kill-after=2s 45s /home/hzeng/envs/MASKCO_env/bin/python -B -c '
               + shlex.quote(CODE))
    client = None
    try:
        client, _ = transport.connect(ROOT / '.vscode/sftp.json')
        result = json.loads(transport.remote_exec(client, command))
        with destination.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=False))
    except BaseException as exc:
        failure = dict(status='REMOTE_REVIEW_NOT_COMPLETE', error=type(exc).__name__ + ': ' + str(exc),
                       traceback=traceback.format_exc(), automatic_retry=False)
        with (OUT / 'remote_review_escalated_failure.json').open('x', encoding='utf-8') as stream:
            json.dump(failure, stream, ensure_ascii=False, indent=2)
        print(json.dumps(failure, ensure_ascii=False))
        raise SystemExit(1)
    finally:
        if client is not None:
            client.close()
