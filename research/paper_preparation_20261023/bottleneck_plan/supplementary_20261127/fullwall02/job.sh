#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/fullwall02 || exit 1
/home/hzeng/envs/MASKCO_env/bin/python -B p8_wall.py stage > stage.log 2>&1
stage_exit=$?
echo $stage_exit > stage.exit
test $stage_exit -eq 0 || exit $stage_exit
pids=()
(bash worker_0.sh; echo $? > worker_0.exit) &
pids+=($!)
(bash worker_1.sh; echo $? > worker_1.exit) &
pids+=($!)
(bash worker_2.sh; echo $? > worker_2.exit) &
pids+=($!)
(bash worker_3.sh; echo $? > worker_3.exit) &
pids+=($!)
(bash worker_4.sh; echo $? > worker_4.exit) &
pids+=($!)
(bash worker_5.sh; echo $? > worker_5.exit) &
pids+=($!)
(bash worker_6.sh; echo $? > worker_6.exit) &
pids+=($!)
(bash worker_7.sh; echo $? > worker_7.exit) &
pids+=($!)
(bash worker_8.sh; echo $? > worker_8.exit) &
pids+=($!)
for pid in "${pids[@]}"; do wait "$pid"; done
code=0
for f in worker_*.exit; do test "$(cat "$f")" -eq 0 || code=1; done
echo $code > batch.exit
exit $code
