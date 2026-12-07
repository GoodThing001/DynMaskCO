"""Prepare the single authorized route-pool execution, preserving P0 inputs."""
import ast
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
P0=HERE.parent/'route_pool_recombination_prepared_20261026'
OLD=HERE.parent/'incumbent_consistency_p07_execution_20261026/payload'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/route_pool_recombination_20261026/r01'


def main():
    payload=HERE/'payload'
    if payload.exists():raise FileExistsError('Prepared payload already exists')
    (payload/'source').mkdir(parents=True)
    (payload/'inputs/pools').mkdir(parents=True)
    (payload/'inputs/models').mkdir()
    for name in ('route_pool.py',):shutil.copyfile(P0/name,payload/'source'/name)
    for name in ('isolated_core.py','return_consistency.py','returned_endpoint_gate.py','incumbent_adapter.py','fixed_skeleton_gap_model.py'):
        shutil.copyfile(OLD/'source'/name,payload/'source'/name)
    for name in ('pool_worker.py','server_launcher.py','preflight.py','runtime.py'):
        shutil.copyfile(HERE/name,payload/'source'/name)
    for folder in ('pools','models'):
        for p in sorted((P0/folder).glob('*.json')):shutil.copyfile(p,payload/'inputs'/folder/p.name)
    for name in ('stage_A_identity.json','archived_contexts8_DRAFT.json'):
        shutil.copyfile(OLD/'inputs'/name,payload/'inputs'/name)
    request=json.loads((P0/'P1_request_DRAFT.json').read_text(encoding='utf-8'))
    request.update(proposal_id='SAME_TRACE_ROUTE_POOL_P1_R01_20261026',status='AUTHORIZED_P1_ONCE',
                   enabled=True,registered=True,budget_enabled=True,P1_authorized=True,P2_authorized=False,
                   remote=REMOTE,CPU_index=1,automatic_retries=0)
    request['timing_contract']['status']='AUTHORIZED_NATIVE9_RETURN1'
    (payload/'inputs/execution.json').write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
    job='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export PYTHONDONTWRITEBYTECODE=1',f"BATCH='{REMOTE}'",
        'date -u +%Y-%m-%dT%H:%M:%SZ > "$BATCH/started_utc.txt"',
        '/usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 360s /home/hzeng/envs/MASKCO_env/bin/python -B "$BATCH/source/server_launcher.py" >"$BATCH/run.log" 2>&1',
        'rc=$?','printf "%s\\n" "$rc" >"$BATCH/run.exit"',
        'date -u +%Y-%m-%dT%H:%M:%SZ >"$BATCH/finished_utc.txt"','exit "$rc"',''])
    (payload/'job.sh').write_bytes(job.encode())
    for p in (payload/'source').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),str(p))
    files=sorted(p for p in payload.rglob('*') if p.is_file())
    inventory=dict(destination=REMOTE,credentials_included=False,
        files=[dict(path=p.relative_to(payload).as_posix(),bytes=p.stat().st_size) for p in files],
        total_bytes=sum(p.stat().st_size for p in files),upload_command='python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py execute',
        start_command='/usr/bin/tmux new-session -d -s maskco_route_pool_recombination_r01 "/usr/bin/bash '+REMOTE+'/job.sh"')
    (HERE/'payload_files.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(files=len(files),bytes=inventory['total_bytes'],destination=REMOTE)))


if __name__=='__main__':main()
