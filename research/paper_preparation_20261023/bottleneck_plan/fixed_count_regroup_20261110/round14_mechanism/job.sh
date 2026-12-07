#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_fcr14r/started_utc.txt
timeout --kill-after=5s 420s taskset -c 0 env CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_fcr14r/screen.py /home/hzeng/project/MASKCO-Main/_fcr14r /home/hzeng/project/MASKCO-Main/_fcr14r/outputs > /home/hzeng/project/MASKCO-Main/_fcr14r/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/_fcr14r/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_fcr14r/finished_utc.txt
exit "$rc"
