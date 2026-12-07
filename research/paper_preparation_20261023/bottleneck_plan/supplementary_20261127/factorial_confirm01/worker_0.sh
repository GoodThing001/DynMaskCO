#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01 || exit 1
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 0 > 0.log 2>&1
code=$?
echo $code > 0.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 1 > 1.log 2>&1
code=$?
echo $code > 1.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 2 > 2.log 2>&1
code=$?
echo $code > 2.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 39 > 39.log 2>&1
code=$?
echo $code > 39.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 40 > 40.log 2>&1
code=$?
echo $code > 40.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 0 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 41 > 41.log 2>&1
code=$?
echo $code > 41.exit
test $code -eq 0 || exit $code
