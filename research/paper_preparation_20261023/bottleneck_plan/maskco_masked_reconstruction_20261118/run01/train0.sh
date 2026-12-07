set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
cd /home/hzeng/project/MASKCO-Main/_maskco_reconstruction_balance_20261118
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4 JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/_maskco_reconstruction_balance_20261118/cache
date -u +%FT%TZ > train0.start
timeout -k 5 3200 taskset -c 0,1,2,3 /home/hzeng/envs/MASKCO_env/bin/python -B train.py 0 > train0.log 2>&1
result=$?
echo $result > train0.exit
exit $result
