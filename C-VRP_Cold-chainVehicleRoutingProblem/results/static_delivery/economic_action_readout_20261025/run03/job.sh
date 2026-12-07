#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/started_utc.txt
timeout --kill-after=5s 18000s /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_action_study_worker.py --execution /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/workspace/execution.json --scope /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/workspace/scope.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/outputs > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/process.exit.original
echo "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03/finished_utc.txt
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'from pathlib import Path
import hashlib,json
r=Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_action_readout_20261025/run03'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()}
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))
src=json.loads((r/'"'"'workspace/payload_manifest.json'"'"').read_text());changed=[n for n,h in src.items() if hashlib.sha256((r/'"'"'workspace'"'"'/n).read_bytes()).hexdigest()!=h]
(r/'"'"'postrun_identity.json'"'"').write_text(json.dumps(dict(status='"'"'PASS'"'"' if not changed else '"'"'FAIL'"'"',payload_files=len(src),changed=changed)))'
exit "$rc"
