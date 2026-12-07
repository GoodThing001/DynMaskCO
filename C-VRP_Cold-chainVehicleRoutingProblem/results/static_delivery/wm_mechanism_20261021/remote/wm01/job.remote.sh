#!/bin/bash
set -u
umask 077
ulimit -c 0
export JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=1 XLA_PYTHON_CLIENT_MEM_FRACTION=0.35
export XLA_FLAGS=--xla_gpu_autotune_level=4
export STATIC_PROFIT_SCOPE_FILE=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/wm_mechanism_access_v1.json
export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/compile_cache
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || exit 91
timeout 12600s nice -n 10 taskset -c 91 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_wm_mechanism.py --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/wm_mechanism_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/outputs/wm > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/process.exit.original
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || code=92
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01'"'"');m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"') if p.is_file()};(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))' || code=93
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/wm_mechanism_20261021/wm01/run.exit
exit "$code"
