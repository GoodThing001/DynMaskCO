#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01 || exit 1
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 6 > 6.log 2>&1
code=$?
echo $code > 6.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 7 > 7.log 2>&1
code=$?
echo $code > 7.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 8 > 8.log 2>&1
code=$?
echo $code > 8.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 45 > 45.log 2>&1
code=$?
echo $code > 45.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 46 > 46.log 2>&1
code=$?
echo $code > 46.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 4 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 47 > 47.log 2>&1
code=$?
echo $code > 47.exit
test $code -eq 0 || exit $code
