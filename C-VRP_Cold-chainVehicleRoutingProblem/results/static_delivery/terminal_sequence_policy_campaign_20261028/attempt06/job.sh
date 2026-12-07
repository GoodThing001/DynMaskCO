#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cuda
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
cd /home/hzeng/project/MASKCO-Main/_ts06r/w
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_ts06r/started_utc.txt
timeout --kill-after=4s 10761s taskset -c 2 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/_ts06r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_development_worker.py --plan /home/hzeng/project/MASKCO-Main/_ts06r/w/execution.json --out /home/hzeng/project/MASKCO-Main/_ts06r/outputs > /home/hzeng/project/MASKCO-Main/_ts06r/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/_ts06r/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_ts06r/finished_utc.txt
exit "$rc"
