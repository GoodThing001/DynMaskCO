#!/bin/bash
# RouteFinder 验证：CVRP X-n101-k25 + VRPTW C101（taskset -c 31 单核）
set -u
export PYTHONPATH=/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5
export PYTHONIOENCODING=utf-8
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
PY=/home/hzeng/envs/MASKCO_env/bin/python
V=/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf
cd "$V"
timeout --kill-after=10s 3500s "$PY" -B verify_runner.py --method routefinder --objective cvrp --seed 0 --out "$V/res_rf_cvrp.json"
echo "cvrp rc=$?" > "$V/rf_cvrp.exit"
timeout --kill-after=10s 3500s "$PY" -B verify_runner.py --method routefinder --objective vrptw --seed 0 --out "$V/res_rf_vrptw.json"
echo "vrptw rc=$?" > "$V/rf_vrptw.exit"
date -u +%Y-%m-%dT%H:%M:%SZ > "$V/rf_done_utc.txt"
