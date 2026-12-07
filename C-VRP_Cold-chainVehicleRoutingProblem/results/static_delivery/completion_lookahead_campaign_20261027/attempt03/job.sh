#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cuda
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/started_utc.txt
timeout --kill-after=4s 13433s taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_amended_worker.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/workspace/execution.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/outputs > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03/finished_utc.txt
exit "$rc"
