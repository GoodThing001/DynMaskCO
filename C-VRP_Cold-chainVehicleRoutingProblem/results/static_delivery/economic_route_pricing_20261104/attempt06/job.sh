#!/bin/bash
set -u
cd /home/hzeng/project/MASKCO-Main
env JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 /home/hzeng/project/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt06_20261105/supervise.py --entry /home/hzeng/project/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt06_20261105/entry.py --plan /home/hzeng/project/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt06_20261105/approved_plan.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_route_pricing_20261104/attempt06 --cpu 0 --seconds 28850
rc=$?
exit "$rc"
