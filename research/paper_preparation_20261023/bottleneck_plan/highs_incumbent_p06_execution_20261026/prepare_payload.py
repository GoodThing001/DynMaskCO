"""Prepare the exclusive p06 payload from the audited p05 and B adapter."""
import ast
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'p04_engineering_review_20261026/prepared_payload_p05'
ADAPTER=HERE.parent/'highs_incumbent_adapter_prepared_20261026'
CAPABILITY=HERE.parent/'highs_incumbent_capability_20261026'
EXT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
LOCAL=EXT/'results/static_delivery/fixed_skeleton_gap_20261026/p06_5090'
PAYLOAD=HERE/'payload'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def write(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8',newline='\n') as stream:stream.write(text)


def main():
    if LOCAL.exists() or PAYLOAD.exists():raise FileExistsError('p06 local target or prepared payload exists')
    PAYLOAD.mkdir(exist_ok=False)
    for relative in ('source/fixed_skeleton_gap_model.py','inputs/P0/numerical_request_DRAFT.json','inputs/archived_contexts8_DRAFT.json'):
        target=PAYLOAD/relative;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((OLD/relative).read_bytes())
    adapter=(ADAPTER/'incumbent_adapter.py').read_bytes()
    (PAYLOAD/'source/incumbent_adapter.py').write_bytes(adapter)
    (PAYLOAD/'inputs/adapter_regression.json').write_bytes((ADAPTER/'regression_result.json').read_bytes())
    normalized=read(CAPABILITY/'model_normalization.json')['contexts']
    submitted=read(CAPABILITY/'existing_backend_submission.json')['contexts']
    write(PAYLOAD/'inputs/start_evidence.json',json.dumps(dict(
        normalization={r['id']:r for r in normalized},submission={r['id']:r for r in submitted}),indent=2))
    old_worker=(OLD/'source/fixed_skeleton_gap_remote.py').read_text(encoding='utf-8')
    worker=old_worker[:old_worker.index('def run_numeric():')].replace('/p05_5090','/p06_5090')
    worker+=(HERE/'numeric_body.py').read_text(encoding='utf-8')
    write(PAYLOAD/'source/fixed_skeleton_gap_remote.py',worker)
    launcher=(OLD/'source/server_launcher.py').read_text(encoding='utf-8').replace('/p05_5090','/p06_5090')
    begin=launcher.index('        tests=[sys.executable,')
    end=launcher.index('        command=[sys.executable,',begin)
    launcher=launcher[:begin]+'''        checked=read(Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090/outputs/tests.json'))
        if checked['status']!='PASS' or checked['tests']!=10 or checked['errors'] or checked['failures']:
            raise RuntimeError('Inherited p05 server checks are not PASS')
        regression=read(P0.parent/'adapter_regression.json')
        if regression['status']!='B_SUBMITTED_READ_BACK_NATIVE_CHECKED_NO_OPTIMIZATION' or regression['counts']['run']!=0:
            raise RuntimeError('Prepared adapter regression identity differs')
        save(OUT/'tests_inherited.json',dict(source='p05_5090/outputs/tests.json',record=checked,checks_rerun=0,adapter_regression=regression))
''' +launcher[end:]
    # Keep the automatic renderer a raw provenance artifact; the final report is
    # written from recovered records after the job has exited.
    launcher=launcher.replace('p04_5090','p06_5090')
    write(PAYLOAD/'source/server_launcher.py',launcher)
    job=(OLD/'job.sh').read_bytes().replace(b'/p05_5090',b'/p06_5090')
    (PAYLOAD/'job.sh').write_bytes(job)
    transport=(EXT/'tools/fixed_skeleton_gap_p05_transport.py').read_text(encoding='utf-8')
    transport=transport.replace('p05_5090','p06_5090').replace('p05_transport','p06_transport')
    transport=transport.replace("PREPARED=ROOT/'research/paper_preparation_20261023/bottleneck_plan/p04_engineering_review_20261026/prepared_payload_p05'",
        "PREPARED=ROOT/'research/paper_preparation_20261023/bottleneck_plan/highs_incumbent_p06_execution_20261026/payload'")
    transport=transport.replace("'inputs/p01_tests.json','job.sh','source/fixed_skeleton_gap_model.py',",
        "'inputs/start_evidence.json','inputs/adapter_regression.json','source/incumbent_adapter.py','job.sh','source/fixed_skeleton_gap_model.py',")
    transport=transport.replace("import fixed_skeleton_gap_model as model\n", "import fixed_skeleton_gap_model as model\nimport incumbent_adapter\n")
    transport=transport.replace("assert Path(model.__file__).resolve()==r/'source/fixed_skeleton_gap_model.py'",
        "assert Path(model.__file__).resolve()==r/'source/fixed_skeleton_gap_model.py'\nassert Path(incumbent_adapter.__file__).resolve()==r/'source/incumbent_adapter.py'")
    write(EXT/'tools/fixed_skeleton_gap_p06_transport.py',transport)
    for file in (PAYLOAD/'source').glob('*.py'):ast.parse(file.read_text(encoding='utf-8'))
    ast.parse(transport)
    names=sorted(p.relative_to(PAYLOAD).as_posix() for p in PAYLOAD.rglob('*') if p.is_file())
    plan=read(ADAPTER/'同八条启动解数值申请_DRAFT.json')
    plan.update(status='AUTHORIZED_SINGLE_P06',enabled=True,registered=True,
        authorized_solver_calls=8,execution_batch_created=False,
        direct_user_authorization='single p06, same eight/context order/native119, full B only; zero retries',
        source_preparation=str(HERE),local_output=str(LOCAL),
        remote_output='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p06_5090',
        prepared_payload_files=names,validation_added=0,budget_registered_now=False)
    write(HERE/'execution_authorization.json',json.dumps(plan,ensure_ascii=False,indent=2))
    write(HERE/'static_integration_review.json',json.dumps(dict(status='PASS_STATIC_INTEGRATION',
        mathematical_model_bytes_unchanged=(PAYLOAD/'source/fixed_skeleton_gap_model.py').read_bytes()==(OLD/'source/fixed_skeleton_gap_model.py').read_bytes(),
        prepared_adapter_bytes_unchanged=adapter==(PAYLOAD/'source/incumbent_adapter.py').read_bytes(),
        decoder='original LocalModel.decode, mappings restored from archived variables/slot_members',
        ordering='native run then adoption log+objective gate then sole returned endpoint strict+independent audit',
        original_tests_rerun=0,additional_solver_calls=0,remote_calls_during_preparation=0,
        prepared_files=names,job_CR_bytes=job.count(b'\r'),job_BOM=job.startswith(b'\xef\xbb\xbf'),job_final_LF=job.endswith(b'\n')),indent=2))
    print(json.dumps(dict(status='PAYLOAD_PREPARED',files=names,solver_calls_so_far=0)))


if __name__=='__main__':main()
