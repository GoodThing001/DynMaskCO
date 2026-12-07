#!/bin/bash
set -u
# Disabled template: resource values and deadlines require future authorization.
if [ "${RBS_AUTHORIZATION:-NOT_AUTHORIZED}" != "AUTHORIZED_ROUTE_BLOCK_ECONOMIC_SPLIT_ONCE" ]; then exit 2; fi
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=${RBS_GPU} JAX_PLATFORMS=cuda
export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export XLA_FLAGS="--xla_gpu_autotune_level=4"
export STATIC_PROFIT_SCOPE_FILE=/home/hzeng/project/MASKCO-Main/_rbs01r/w/scope.json
cd /home/hzeng/project/MASKCO-Main/_rbs01r/w
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_rbs01r/started_utc.txt
setsid timeout --signal=TERM --kill-after=3s ${RBS_ALLOCATED_SECONDS:?remaining duration required}s taskset -c ${RBS_CPU} /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_rbs01r/w/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py --plan /home/hzeng/project/MASKCO-Main/_rbs01r/w/execution.json --out /home/hzeng/project/MASKCO-Main/_rbs01r/outputs > /home/hzeng/project/MASKCO-Main/_rbs01r/run.log 2>&1 &
owned=$!
echo "$owned" > /home/hzeng/project/MASKCO-Main/_rbs01r/owned.pid
wait "$owned"
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/_rbs01r/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_rbs01r/finished_utc.txt
exit "$rc"
