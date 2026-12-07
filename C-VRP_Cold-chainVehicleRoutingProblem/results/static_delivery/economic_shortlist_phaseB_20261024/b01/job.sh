#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export XLA_FLAGS=--xla_gpu_autotune_level=4
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/workspace
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/started_utc.txt
timeout --signal=TERM --kill-after=10s 9000s /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/economic_shortlist_phaseB.py --execution /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/workspace/execution.json --scope /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/workspace/scope.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/outputs > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/process.exit.original
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/finished_utc.txt
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'from pathlib import Path
import json,hashlib
r=Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()}
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_shortlist_phaseB_20261024/b01/run.exit
exit "$code"
