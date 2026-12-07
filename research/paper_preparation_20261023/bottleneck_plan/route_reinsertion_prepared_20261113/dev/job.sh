#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/started_utc.txt
timeout --kill-after=5s 26600s taskset -c 0 env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 ROUTE_WORKER_SECONDS=26540 ROUTE_POST_SECONDS=1800 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/ejection_worker.py /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113 /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/outputs > /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/run.log 2>&1 &
owned=$!
echo "$owned" > /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/finished_utc.txt
echo "$rc" > /home/hzeng/project/MASKCO-Main/_route_reinsertion_dev_20261113/run.exit
exit "$rc"
