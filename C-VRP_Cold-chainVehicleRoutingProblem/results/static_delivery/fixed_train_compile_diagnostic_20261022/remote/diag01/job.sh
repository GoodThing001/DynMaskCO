#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4
export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/persistent_cache
export JAX_LOG_COMPILES=1 JAX_EXPLAIN_CACHE_MISSES=1
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/workspace
mkdir -p /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/outputs
nvidia-smi --query-gpu=name,uuid,driver_version,memory.total,memory.free,utilization.gpu --format=csv > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/outputs/hardware_start.csv
taskset -c 71 nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu,utilization.memory,power.draw --format=csv -l 5 > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/outputs/shared_gpu_load.csv 2>&1 &
sampler=$!
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/started_utc.txt
timeout 2400s nice -n 10 taskset -c 71,82,84,85 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/compile_diagnostic.py --phase all --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/fixed_train_compile_diagnostic_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/outputs/diagnostic > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/process.exit.original
kill "$sampler" 2>/dev/null || true
wait "$sampler" 2>/dev/null || true
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/finished_main_utc.txt
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()};(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_train_compile_diagnostic_20261022/diag01/run.exit
exit "$code"
