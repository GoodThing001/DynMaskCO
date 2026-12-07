#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/sized_native01r1 || exit 1
pids=()
(bash numerical_worker_0.sh; echo $? > numerical_worker_0.exit) &
pids+=($!)
(bash numerical_worker_1.sh; echo $? > numerical_worker_1.exit) &
pids+=($!)
(bash numerical_worker_2.sh; echo $? > numerical_worker_2.exit) &
pids+=($!)
(bash numerical_worker_3.sh; echo $? > numerical_worker_3.exit) &
pids+=($!)
(bash numerical_worker_4.sh; echo $? > numerical_worker_4.exit) &
pids+=($!)
(bash numerical_worker_5.sh; echo $? > numerical_worker_5.exit) &
pids+=($!)
(bash numerical_worker_6.sh; echo $? > numerical_worker_6.exit) &
pids+=($!)
(bash numerical_worker_7.sh; echo $? > numerical_worker_7.exit) &
pids+=($!)
(bash numerical_worker_8.sh; echo $? > numerical_worker_8.exit) &
pids+=($!)
for pid in "${pids[@]}"; do wait "$pid"; done
code=0
for f in numerical_worker_*.exit; do test "$(cat "$f")" -eq 0 || code=1; done
echo $code > numerical.exit
exit $code
