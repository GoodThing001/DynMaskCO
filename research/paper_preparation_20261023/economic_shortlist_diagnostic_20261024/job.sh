#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=1 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/started_utc.txt
nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu --format=csv -l 5 > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/shared_gpu_load.csv 2>&1 &
sampler=$!
timeout 1800s nice -n 10 taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/code/scripts/static_profit/economic_shortlist_phaseA.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/plan.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/outputs --extension /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace/C-VRP_Cold-chainVehicleRoutingProblem > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/process.exit.original
kill "$sampler" 2>/dev/null || true
wait "$sampler" 2>/dev/null || true
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/finished_utc.txt
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'from pathlib import Path
import hashlib,json
r=Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01'"'"');files={}
for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"'):
 if p.is_file():files[p.relative_to(r).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(files))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_diagnostic_20261024/phaseA01/run.exit
exit "$code"
