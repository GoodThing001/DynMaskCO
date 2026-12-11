#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export PYTHONDONTWRITEBYTECODE=1
BATCH='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090'
date -u +%Y-%m-%dT%H:%M:%SZ > "$BATCH/started_utc.txt"
taskset -c 1 timeout --kill-after=2s 1800s /home/hzeng/envs/MASKCO_env/bin/python -B "$BATCH/source/server_launcher.py" > "$BATCH/run.log" 2>&1
rc=$?
printf "%s\n" "$rc" > "$BATCH/run.exit"
date -u +%Y-%m-%dT%H:%M:%SZ > "$BATCH/finished_utc.txt"
exit "$rc"
