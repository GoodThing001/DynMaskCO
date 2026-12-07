#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/started_utc.txt
timeout --kill-after=5s 8508s taskset -c 0 env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 ROUTE_WORKER_SECONDS=8448 ROUTE_POST_SECONDS=300 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/ejection_worker.py /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115 /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/outputs > /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/run.log 2>&1 &
owned=$!
echo "$owned" > /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/finished_utc.txt
echo "$rc" > /home/hzeng/project/MASKCO-Main/_autonomous5h_dev_20261115/run.exit
exit "$rc"
