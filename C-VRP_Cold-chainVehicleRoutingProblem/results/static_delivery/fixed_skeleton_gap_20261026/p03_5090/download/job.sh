#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export PYTHONDONTWRITEBYTECODE=1
date -u +%Y-%m-%dT%H:%M:%SZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090/started_utc.txt
taskset -c 1 timeout --kill-after=2s 1800s /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090/source/server_launcher.py > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090/run.log 2>&1
rc=$?
printf "%s\n" "$rc" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090/run.exit
exit "$rc"
