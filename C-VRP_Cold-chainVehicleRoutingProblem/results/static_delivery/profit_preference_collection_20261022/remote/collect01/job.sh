#!/bin/bash
set -u
ulimit -c 0
export JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_MEM_FRACTION=0.35
export XLA_FLAGS=--xla_gpu_autotune_level=4
export STATIC_PROFIT_SCOPE_FILE=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/profit_preference_collection_access_v1.json
export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/compile_cache
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/workspace
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/started_utc.txt
timeout 3600s nice -n 10 taskset -c 87 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_preference_collection.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/profit_preference_collection_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/outputs/collection > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/process.exit.original
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()};(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/run.exit
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/profit_preference_collection_20261022/collect01/finished_utc.txt
