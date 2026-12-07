#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01 || exit 1
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 33 > 33.log 2>&1
code=$?
echo $code > 33.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 34 > 34.log 2>&1
code=$?
echo $code > 34.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 35 > 35.log 2>&1
code=$?
echo $code > 35.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 72 > 72.log 2>&1
code=$?
echo $code > 72.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 73 > 73.log 2>&1
code=$?
echo $code > 73.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 22 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 74 > 74.log 2>&1
code=$?
echo $code > 74.exit
test $code -eq 0 || exit $code
