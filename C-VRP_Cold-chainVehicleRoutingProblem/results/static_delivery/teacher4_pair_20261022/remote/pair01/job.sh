#!/bin/bash
set -u
umask 077
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.50
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/workspace
timeout 5400s nice -n 10 taskset -c 86 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_teacher4_pair.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/teacher4_pair_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/outputs/pair > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01/run.exit
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/teacher4_pair_20261022/pair01'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()};(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
exit "$code"
