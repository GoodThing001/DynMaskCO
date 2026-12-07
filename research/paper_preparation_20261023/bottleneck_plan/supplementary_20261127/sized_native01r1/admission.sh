#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/sized_native01r1 || exit 1
taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B sized_solver.py stage > stage.log 2>&1
code=$?
echo $code > stage.exit
test $code -eq 0 || exit $code
pids=()
(bash admission_worker_0.sh; echo $? > admission_worker_0.exit) &
pids+=($!)
(bash admission_worker_1.sh; echo $? > admission_worker_1.exit) &
pids+=($!)
(bash admission_worker_2.sh; echo $? > admission_worker_2.exit) &
pids+=($!)
(bash admission_worker_3.sh; echo $? > admission_worker_3.exit) &
pids+=($!)
(bash admission_worker_4.sh; echo $? > admission_worker_4.exit) &
pids+=($!)
(bash admission_worker_5.sh; echo $? > admission_worker_5.exit) &
pids+=($!)
(bash admission_worker_6.sh; echo $? > admission_worker_6.exit) &
pids+=($!)
(bash admission_worker_7.sh; echo $? > admission_worker_7.exit) &
pids+=($!)
(bash admission_worker_8.sh; echo $? > admission_worker_8.exit) &
pids+=($!)
for pid in "${pids[@]}"; do wait "$pid"; done
code=0
for f in admission_worker_*.exit; do test "$(cat "$f")" -eq 0 || code=1; done
echo $code > admission.exit
exit $code
