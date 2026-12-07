#!/bin/bash
set -u
umask 077
ulimit -c 0
export JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=1 XLA_PYTHON_CLIENT_MEM_FRACTION=0.35
export XLA_FLAGS=--xla_gpu_autotune_level=4
export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/compile_cache
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/workspace
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || exit 91
timeout 1800s nice -n 10 taskset -c 91 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_alns_mechanism.py --group rc --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/outputs/mechanism > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/run.log 2>&1
code=$?
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || code=92
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib
r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc'"'"');m={}
for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"'):
 if p.is_file():m[p.relative_to(r).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))' || code=93
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m2_rc/run.exit
exit "$code"
