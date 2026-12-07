#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/started_utc.txt
timeout --kill-after=5s 6630s taskset -c 0 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/online_worker.py /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117 /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/outputs > /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/run.log 2>&1 &
owned=$!
echo "$owned" > /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/finished_utc.txt
echo "$rc" > /home/hzeng/project/MASKCO-Main/_throughput_tw_C_20261117/run.exit
exit "$rc"
