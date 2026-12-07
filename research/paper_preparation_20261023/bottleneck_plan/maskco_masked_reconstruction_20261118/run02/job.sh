set -u
ulimit -c 0
cd /home/hzeng/project/MASKCO-Main/_maskco_reconstruction_balance_20261118/decoder_fallback
unset STATIC_PROFIT_SCOPE_FILE
export CUDA_VISIBLE_DEVICES=0 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4 JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/_maskco_reconstruction_balance_20261118/cache
date -u +%FT%TZ > started
timeout -k 5 4800 taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B run_midpoint.py > run.log 2>&1
result=$?
echo $result > run.exit
exit $result
