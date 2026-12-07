#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_fcr11r/started_utc.txt
timeout --kill-after=5s 3000s taskset -c 0 env CUDA_VISIBLE_DEVICES=1 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_fcr11r/screen.py /home/hzeng/project/MASKCO-Main/_fcr11r /home/hzeng/project/MASKCO-Main/_fcr11r/outputs > /home/hzeng/project/MASKCO-Main/_fcr11r/run.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/_fcr11r/run.exit
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_fcr11r/finished_utc.txt
exit "$rc"
