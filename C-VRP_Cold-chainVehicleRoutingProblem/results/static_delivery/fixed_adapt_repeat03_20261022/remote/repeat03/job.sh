#!/bin/bash
set -u
ulimit -c 0
unset STATIC_PROFIT_SCOPE_FILE
export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4
export JAX_LOG_COMPILES=1 JAX_EXPLAIN_CACHE_MISSES=1 JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/persistent_cache
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/workspace
mkdir -p /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/outputs
nvidia-smi --query-gpu=name,uuid,driver_version,memory.total,memory.free,utilization.gpu --format=csv > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/outputs/hardware_start.csv
taskset -c 18 nvidia-smi --query-gpu=timestamp,index,uuid,memory.used,memory.free,utilization.gpu,utilization.memory,power.draw --format=csv -l 5 > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/outputs/shared_gpu_load.csv 2>&1 &
sampler=$!
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/started_utc.txt
timeout 163200s nice -n 10 taskset -c 18 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/continued_repeat.py --phase all --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/fixed_adapt_repeat03_execution_v1.json --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/outputs/panel > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/run.log 2>&1
code=$?
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/process.exit.original
kill "$sampler" 2>/dev/null || true
wait "$sampler" 2>/dev/null || true
date -u +%FT%TZ > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/finished_main_utc.txt
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib
r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03'"'"');plan=json.loads(pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/workspace/C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/fixed_adapt_repeat03_execution_v1.json'"'"').read_text());out=r/'"'"'outputs/panel'"'"'
models=[s['"'"'id'"'"'] for s in plan['"'"'training'"'"'] if (out/'"'"'training'"'"'/s['"'"'id'"'"']/'"'"'completion.json'"'"').exists()]
attempted=[s['"'"'id'"'"'] for s in plan['"'"'training'"'"'] if (out/'"'"'preparation'"'"'/s['"'"'id'"'"']).exists()]
cells=[s['"'"'id'"'"'] for s in plan['"'"'cells'"'"'] if (out/'"'"'cells'"'"'/('"'"'cell_%04d.json'"'"'%s['"'"'id'"'"'])).exists()]
inventory=dict(inherited_models=plan['"'"'checkpoint_paths'"'"'],completed_models=models,attempted_models=attempted,not_started_models=[s['"'"'id'"'"'] for s in plan['"'"'training'"'"'] if s['"'"'id'"'"'] in plan['"'"'new_training_ids'"'"'] and s['"'"'id'"'"'] not in attempted],completed_cell_ids=cells,not_completed_cells=[s['"'"'id'"'"'] for s in plan['"'"'cells'"'"'] if s['"'"'id'"'"'] not in cells],all_search_not_started=not any(out.glob('"'"'identity_search*'"'"')),zero_automatic_retry=True)
(r/'"'"'outputs/batch_inventory.json'"'"').write_text(json.dumps(inventory))
m={}
for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"'):
 if p.is_file():
  h=hashlib.sha256()
  with p.open('"'"'rb'"'"') as f:
   for chunk in iter(lambda:f.read(1048576),b'"'"''"'"'):h.update(chunk)
  m[p.relative_to(r).as_posix()]=h.hexdigest()
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m))'
printf "%s\n" "$code" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat03/run.exit
exit "$code"
