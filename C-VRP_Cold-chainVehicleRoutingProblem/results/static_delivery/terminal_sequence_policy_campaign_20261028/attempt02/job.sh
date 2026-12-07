#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=0 JAX_PLATFORMS=cuda
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/started_utc.txt
timeout --kill-after=4s 36331s taskset -c 1 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_resume_worker.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/workspace/execution.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/outputs > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/terminal_sequence_policy_campaign_20261028/attempt02/finished_utc.txt
exit "$rc"
