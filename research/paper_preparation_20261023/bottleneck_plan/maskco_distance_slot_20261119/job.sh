set -u
cd /home/hzeng/project/MASKCO-Main/_maskco_distance_slot_20261119
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export CUDA_VISIBLE_DEVICES=0 JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
date -u +%FT%TZ > started.txt
timeout -k 5 17529 taskset -c 0 /home/hzeng/envs/MASKCO_env/bin/python -B worker.py > worker.log 2>&1
rc=$?
echo "$rc" > run.exit
exit "$rc"
