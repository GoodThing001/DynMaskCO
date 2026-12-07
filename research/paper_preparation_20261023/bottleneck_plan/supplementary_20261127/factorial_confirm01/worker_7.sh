#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01 || exit 1
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 21 > 21.log 2>&1
code=$?
echo $code > 21.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 22 > 22.log 2>&1
code=$?
echo $code > 22.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 23 > 23.log 2>&1
code=$?
echo $code > 23.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 60 > 60.log 2>&1
code=$?
echo $code > 60.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 61 > 61.log 2>&1
code=$?
echo $code > 61.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 16 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 62 > 62.log 2>&1
code=$?
echo $code > 62.exit
test $code -eq 0 || exit $code
