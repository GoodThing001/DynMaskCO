#!/bin/bash
set -u
# Disabled template: resource values and deadlines require future authorization.
if [ "${CES_AUTHORIZATION:-NOT_AUTHORIZED}" != "AUTHORIZED_ROUTE_DISPERSAL_SPLIT_ATTEMPT02_ONCE" ]; then exit 2; fi
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=${CES_GPU} JAX_PLATFORMS=cuda
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
export STATIC_PROFIT_SCOPE_FILE=/home/hzeng/project/MASKCO-Main/_rds02r/w/scope.json
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_rds02r/started_utc.txt
timeout --signal=TERM --kill-after=3s ${CES_WORKER_REMAINING_MINUS3}s taskset -c ${CES_CPU} /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/_rds02r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py --plan /home/hzeng/project/MASKCO-Main/_rds02r/w/execution.json --out /home/hzeng/project/MASKCO-Main/_rds02r/outputs > /home/hzeng/project/MASKCO-Main/_rds02r/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/_rds02r/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_rds02r/finished_utc.txt
exit "$rc"
