#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/started_utc.txt
timeout --kill-after=5s 4330s taskset -c 0 env OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu ROUTE_WORKER_SECONDS=4300 ROUTE_POST_SECONDS=100 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/probe_worker.py /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116 /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/outputs > /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/run.log 2>&1 &
owned=$!
echo "$owned" > /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/finished_utc.txt
echo "$rc" > /home/hzeng/project/MASKCO-Main/_economic_feedback_resume02_mechanism_20261116/run.exit
exit "$rc"
