#!/bin/bash
cd /home/hzeng/project/MASKCO-Main/_maskco_supplementary_20261127/factorial_confirm01 || exit 1
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 18 > 18.log 2>&1
code=$?
echo $code > 18.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 19 > 19.log 2>&1
code=$?
echo $code > 19.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 20 > 20.log 2>&1
code=$?
echo $code > 20.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 57 > 57.log 2>&1
code=$?
echo $code > 57.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 58 > 58.log 2>&1
code=$?
echo $code > 58.exit
test $code -eq 0 || exit $code
timeout 1200s taskset -c 13 env JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B factorial_confirm.py 59 > 59.log 2>&1
code=$?
echo $code > 59.exit
test $code -eq 0 || exit $code
