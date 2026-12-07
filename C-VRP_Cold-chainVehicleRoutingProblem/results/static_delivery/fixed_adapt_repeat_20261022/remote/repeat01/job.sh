#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4
export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/compile_cache
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/workspace
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || exit 91
mkdir -p /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs
cp /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/fixed_adapt_repeat_shared_resource_amendment_v1.json /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/fixed_adapt_repeat_shared_resource_amendment_v1.json
nvidia-smi --query-gpu=name,uuid,driver_version,pci.bus_id,memory.total,memory.free,utilization.gpu --format=csv > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/hardware_start.csv
taskset -c 87 nvidia-smi --query-gpu=timestamp,index,uuid,memory.total,memory.used,memory.free,utilization.gpu,utilization.memory,power.draw --format=csv -l 5 > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/shared_gpu_load.csv 2>&1 &
sampler=$!
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/started_utc.txt
timeout 84000s nice -n 10 taskset -c 87 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/fixed_repeat.py --phase all --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/fixed_adapt_repeat_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/panel > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/process.exit.original
kill "$sampler" 2>/dev/null || true
wait "$sampler" 2>/dev/null || true
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/finished_main_utc.txt
nvidia-smi --query-gpu=name,uuid,driver_version,pci.bus_id,memory.total,memory.free,utilization.gpu --format=csv > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/outputs/hardware_end.csv
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01'"'"');m={};
for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"'):
 if p.is_file():
  h=hashlib.sha256();
  with p.open('"'"'rb'"'"') as f:
   for chunk in iter(lambda:f.read(1048576),b'"'"''"'"'):h.update(chunk)
  m[p.relative_to(r).as_posix()]=h.hexdigest()
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/run.exit
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat01/finished_utc.txt
exit "$code"
