"""Prepare p07 with the qualified binding and native-return admission gate."""
import ast
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
OLD=HERE.parent/'highs_incumbent_p06_execution_20261026/payload'
PHASE_A=HERE.parent/'incumbent_consistency_phaseA_20261026/a01'
GUARD=HERE.parent/'incumbent_consistency_prepared_20261026'
PAYLOAD=HERE/'payload'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090'
EXT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8',newline='\n') as stream:stream.write(s)


def main():
    if PAYLOAD.exists() or (EXT/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090').exists():
        raise FileExistsError('Exclusive p07 target exists')
    phase=read(PHASE_A/'summary.json')
    if phase['status']!='PASS_PHASE_A_NO_SOLVE':raise ValueError('Phase A did not qualify')
    binary=next(r for r in phase['artifacts'] if r['path'].endswith('.so'))
    PAYLOAD.mkdir()
    for relative in ('source/fixed_skeleton_gap_model.py','inputs/P0/numerical_request_DRAFT.json',
                     'inputs/archived_contexts8_DRAFT.json','inputs/start_evidence.json'):
        target=PAYLOAD/relative;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((OLD/relative).read_bytes())
    write(PAYLOAD/'inputs/adapter_regression.json',json.dumps(phase['readback'],indent=2))
    identity=dict(build_identity=phase['build_identity'],artifact=phase['readback']['core_file'],
        sha256=binary['sha256'],bytes=binary['bytes'],phase_A_status=phase['status'],
        tests_inherited=19,shared_environment_modified=False)
    write(PAYLOAD/'inputs/stage_A_identity.json',json.dumps(identity,indent=2))
    loader='''"""Bind this process to the qualified isolated native artifact."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
identity=json.loads((root/'inputs/stage_A_identity.json').read_text(encoding='utf-8'))
artifact=Path(identity['artifact'])
if 'scipy.optimize._highspy._core' in sys.modules:
    raise RuntimeError('Shared native core imported before isolated mapping')
if hashlib.sha256(artifact.read_bytes()).hexdigest()!=identity['sha256']:
    raise ValueError('Qualified isolated binding artifact changed')
spec=importlib.util.spec_from_file_location('_core',artifact)
core=importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
if Path(core.__file__).resolve()!=artifact.resolve():
    raise RuntimeError('Unexpected native import origin')
sys.modules['scipy.optimize._highspy._core']=core
'''
    write(PAYLOAD/'source/isolated_core.py',loader)
    adapter=(OLD/'source/incumbent_adapter.py').read_text(encoding='utf-8')
    assert adapter.count('from scipy.optimize._highspy import _core as core')==1
    adapter=adapter.replace('from scipy.optimize._highspy import _core as core','from isolated_core import core')
    write(PAYLOAD/'source/incumbent_adapter.py',adapter)
    for name,source in [('returned_endpoint_gate.py',HERE/'returned_endpoint_gate.py'),
                        ('return_consistency.py',GUARD/'return_consistency.py')]:
        (PAYLOAD/'source'/name).write_bytes(source.read_bytes())
    (HERE/'return_consistency.py').write_bytes((GUARD/'return_consistency.py').read_bytes())
    worker=(OLD/'source/fixed_skeleton_gap_remote.py').read_text(encoding='utf-8').replace('p06_5090','p07_5090')
    worker=worker.replace('from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT',
        'from isolated_core import core\nfrom project_paths import EXTENSION_ROOT, WORKSPACE_ROOT')
    worker=worker.replace('    from scipy.optimize._highspy import _core as core',
        '    from isolated_core import core\n    from returned_endpoint_gate import require_consistent_return')
    worker=worker.replace('                mapping_load_s=time.perf_counter()-loaded',
        "                with np.load(old/'model_arrays.npz',allow_pickle=False) as saved:\n                    objective_cost=saved['c'].copy()\n                mapping_load_s=time.perf_counter()-loaded")
    marker="                adoption_check_s=time.perf_counter()-adoption_start\n"
    assert worker.count(marker)==1
    worker=worker.replace(marker,marker+'''                return_check_start=time.perf_counter()
                consistency=require_consistent_return(directory,objective_cost,endpoint_vector,
                    raw['fun'],bool(info.valid),bool(accepted),submission['B_minimization_objective'],
                    (directory/'native_highs.log').read_text(encoding='utf-8'))
                return_consistency_s=time.perf_counter()-return_check_start
''')
    worker=worker.replace('                    adoption_check_seconds=adoption_check_s,',
        "                    adoption_check_seconds=adoption_check_s,\n                    return_consistency_seconds=return_consistency_s,returned_consistency=consistency,")
    worker=worker.replace('del high,actual_solution,endpoint_vector,decoder,info',
        'del high,actual_solution,endpoint_vector,decoder,info,objective_cost')
    write(PAYLOAD/'source/fixed_skeleton_gap_remote.py',worker)
    launcher=(OLD/'source/server_launcher.py').read_text(encoding='utf-8').replace('p06_5090','p07_5090')
    launcher=launcher.replace("resource['free_disk_bytes']>=1024**3", "resource['free_disk_bytes']>=4*1024**3")
    launcher=launcher.replace("checks_rerun=0,adapter_regression=regression)",
        "checks_rerun=0,adapter_regression=regression,phase_A_identity=read(P0.parent/'stage_A_identity.json'),prior_state_and_return_checks=19)")
    launcher=launcher.replace("explicit finite existence diagnostic; zero automatic retries",
        "authorized phase B; same eight native119; qualified isolated binding; return gate; zero retries")
    launcher=launcher.replace('本批为本地CPU限定诊断','本批为5090服务器CPU限定诊断')
    launcher=launcher.replace('无远端部署、提交或推送','无提交或推送')
    write(PAYLOAD/'source/server_launcher.py',launcher)
    (PAYLOAD/'job.sh').write_bytes((OLD/'job.sh').read_bytes().replace(b'/p06_5090',b'/p07_5090'))
    transport=(EXT/'tools/fixed_skeleton_gap_p06_transport.py').read_text(encoding='utf-8').replace('p06_5090','p07_5090').replace('p06_transport','p07_transport')
    transport=transport.replace('highs_incumbent_p06_execution_20261026/payload','incumbent_consistency_p07_execution_20261026/payload')
    transport=transport.replace("'source/fixed_skeleton_gap_remote.py','source/server_launcher.py']",
        "'source/fixed_skeleton_gap_remote.py','source/server_launcher.py',\n            'source/isolated_core.py','source/return_consistency.py','source/returned_endpoint_gate.py','inputs/stage_A_identity.json']")
    transport=transport.replace('import incumbent_adapter\n',
        "import incumbent_adapter\nfrom isolated_core import core,identity\nimport returned_endpoint_gate\nassert sys.modules['scipy.optimize._highspy._core'] is core\nassert Path(core.__file__).resolve()==Path(identity['artifact']).resolve()\nassert Path(returned_endpoint_gate.__file__).resolve()==r/'source/returned_endpoint_gate.py'\n")
    # Paths and imported functions are checked without constructing a Highs object.
    transport=transport.replace("actual_context_path=str(context_path),request_path=", "isolated_core_file=core.__file__,build_identity=identity['build_identity'],qualified_artifact_sha256=identity['sha256'],actual_context_path=str(context_path),request_path=")
    write(EXT/'tools/fixed_skeleton_gap_p07_transport.py',transport)
    files=sorted(p.relative_to(PAYLOAD).as_posix() for p in PAYLOAD.rglob('*') if p.is_file())
    for p in (PAYLOAD/'source').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'))
    ast.parse(transport)
    assert (PAYLOAD/'source/fixed_skeleton_gap_model.py').read_bytes()==(OLD/'source/fixed_skeleton_gap_model.py').read_bytes()
    assert worker.index('require_consistent_return(directory')<worker.index('routes=decoder.decode(endpoint_vector)')
    plan=read(GUARD/'finite_validation_request_DRAFT.json')
    plan.update(status='AUTHORIZED_PHASE_B_P07_ONCE',enabled=True,registered=True,
        phase_A_inherited=identity,local_output=str(EXT/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090'),
        remote_output=REMOTE,prepared_payload_files=files,monitor='PAUSED',new_validation=0,
        historical_budget=[16,5,4,4],automatic_retries=0)
    plan['phase_B']['authorized']=True
    plan['phase_A']['authorized']=False
    write(HERE/'execution_authorization.json',json.dumps(plan,ensure_ascii=False,indent=2))
    write(HERE/'static_integration_review.json',json.dumps(dict(status='PASS_STATIC',
        model_bytes_unchanged=True,archived_matrices_rebuilt=False,
        binding_import_before_scipy_optimize=True,gate_before_decode_and_audit=True,
        binding_origin=identity['artifact'],binding_sha256=identity['sha256'],payload=files,
        tests_inherited=19,additional_actual_gate_tests=2,solver_calls=0,route_requests=0),indent=2))
    (HERE/'scratch').mkdir()
    print(json.dumps(dict(status='PAYLOAD_PREPARED',files=len(files),binding=identity)))


if __name__=='__main__':main()
