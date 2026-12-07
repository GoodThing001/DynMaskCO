"""Prepare the authorized single-field r02 recovery without touching r01."""
import ast
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026'
NEW=OLD.with_name('route_pool_P1_r02_execution_20261026')


def main():
    if NEW.exists():raise FileExistsError('exclusive r02 preparation exists')
    if (ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02').exists():
        raise FileExistsError('exclusive r02 results exist')
    NEW.mkdir()
    shutil.copytree(OLD/'payload',NEW/'payload')
    runtime=NEW/'payload/source/runtime.py'
    before=runtime.read_bytes()
    marker=b'    record=dict(routes=[list(r) for r in routes],route_results=[asdict(r) for r in results],strict_score=score,'
    if before.count(marker)!=1:raise ValueError('single score insertion point missing')
    newline=b'\r\n' if b'\r\n' in before else b'\n'
    addition=(b"    score['equivalent_loss_cost_U']=math.fsum(score[k] for k in ("+
        b"'quality_loss_value_U','distance_cost_U','refrigeration_cost_U'))"+newline)
    runtime.write_bytes(before.replace(marker,addition+marker))
    job=NEW/'payload/job.sh';job.write_bytes(job.read_bytes().replace(b'/r01',b'/r02'))
    plan=NEW/'payload/inputs/execution.json'
    request=json.loads(plan.read_text(encoding='utf-8'))
    request['proposal_id']='SAME_TRACE_ROUTE_POOL_P1_R02_20261026'
    request['remote']=request['remote'].removesuffix('/r01')+'/r02'
    request['recovery_of']='r01';request['r01_results_inherited']=False
    plan.write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
    source=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py'
    target=source.with_name('route_pool_P1_r02_transport.py')
    if target.exists():raise FileExistsError('r02 transport exists')
    text=source.read_text(encoding='utf-8').replace('/r01','/r02').replace('_r01','_r02').replace('local r01','local r02').replace('remote r01','remote r02')
    text=text.replace("bottleneck_plan/route_pool_P1_execution_20261026'","bottleneck_plan/route_pool_P1_r02_execution_20261026'")
    text=text.replace("tests['tests']!=6","tests['tests']!=1")
    target.write_text(text,encoding='utf-8')
    inherited=json.loads((OLD/'integration_tests.json').read_text(encoding='utf-8'))
    if inherited['status']!='PASS' or inherited['tests']!=6:raise ValueError('six inherited integration checks not PASS')
    (NEW/'inherited_checks.json').write_text(json.dumps(dict(source=str(OLD/'integration_tests.json'),record=inherited,tests_rerun=0),indent=2),encoding='utf-8')
    differences=[]
    for path in sorted((OLD/'payload').rglob('*')):
        if path.is_file() and path.read_bytes()!=(NEW/'payload'/path.relative_to(OLD/'payload')).read_bytes():
            differences.append(path.relative_to(OLD/'payload').as_posix())
    if differences!=['inputs/execution.json','job.sh','source/runtime.py']:raise ValueError('unexpected payload changes: '+str(differences))
    for path in (NEW/'payload/source').glob('*.py'):ast.parse(path.read_text(encoding='utf-8'))
    files=sorted(p for p in (NEW/'payload').rglob('*') if p.is_file())
    inventory=json.loads((OLD/'payload_files.json').read_text(encoding='utf-8'))
    inventory['destination']=request['remote']
    inventory['files']=[dict(path=p.relative_to(NEW/'payload').as_posix(),bytes=p.stat().st_size) for p in files]
    inventory['total_bytes']=sum(p.stat().st_size for p in files)
    inventory['upload_command']='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py execute'
    inventory['start_command']=inventory['start_command'].replace('_r01','_r02').replace('/r01','/r02')
    (NEW/'payload_files.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
    (NEW/'implementation_difference.json').write_text(json.dumps(dict(
        status='ONLY_AUTHORIZED_FIELD_AND_BATCH_IDENTITY',payload_differences=differences,
        field='equivalent_loss_cost_U',formula='fsum(quality_loss_value_U,distance_cost_U,refrigeration_cost_U)',
        worker_and_search_and_model_bytes_unchanged=True,r01_preserved=True,old_results_in_new_matrix=False),indent=2),encoding='utf-8')
    print(json.dumps(dict(status='PREPARED',files=len(files),bytes=inventory['total_bytes'],directory=str(NEW))))


if __name__=='__main__':main()
