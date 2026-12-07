#!/bin/bash
set -u
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace
export JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONPATH=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit:/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests:/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/started_utc.txt
taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B -m unittest test_profit_preference > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/tests.log 2>&1
test_rc=$?
echo "$test_rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/tests_exit_code.txt
if [ "$test_rc" -ne 0 ]; then echo "$test_rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/exit_code.txt; exit "$test_rc"; fi
timeout 1200s taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/prepare_profit_preference.py --catalog /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/profit_preference_preparation_20261022/source_catalog.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/outputs > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/worker.log 2>&1
rc=$?
echo "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/exit_code.txt
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_preparation_20261022/prep01/finished_utc.txt
