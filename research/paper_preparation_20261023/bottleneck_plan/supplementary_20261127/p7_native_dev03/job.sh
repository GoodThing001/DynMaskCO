#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/p7_native_dev03 || exit 1
taskset -c 19 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py stage > stage.log 2>&1
code=$?
echo $code > stage.exit
test $code -eq 0 || exit $code
pids=()
(timeout 900s taskset -c 19 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 0 > 0.log 2>&1; echo $? > 0.exit) &
pids+=($!)
(timeout 900s taskset -c 20 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 1 > 1.log 2>&1; echo $? > 1.exit) &
pids+=($!)
(timeout 900s taskset -c 21 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 2 > 2.log 2>&1; echo $? > 2.exit) &
pids+=($!)
(timeout 900s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 3 > 3.log 2>&1; echo $? > 3.exit) &
pids+=($!)
(timeout 900s taskset -c 23 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 4 > 4.log 2>&1; echo $? > 4.exit) &
pids+=($!)
(timeout 900s taskset -c 24 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B p7_native.py 5 > 5.log 2>&1; echo $? > 5.exit) &
pids+=($!)
for pid in "${pids[@]}"; do wait "$pid"; done
code=0
for i in 0 1 2 3 4 5; do test "$(cat "$i.exit")" -eq 0 || code=1; done
echo $code > batch.exit
exit $code
