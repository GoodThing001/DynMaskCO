#!/bin/bash
set -u
umask 077
ulimit -c 0
export JAX_PLATFORMS=cpu XLA_PYTHON_CLIENT_PREALLOCATE=false
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cd /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/workspace
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || exit 91
timeout 1080s nice -n 10 taskset -c 91 /home/hzeng/envs/MASKCO_env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/crossfold.py --phase classical --fold 0 --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/outputs/crossfold > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/run.log 2>&1
result=$?
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib;w=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/workspace'"'"');m=json.loads((w/'"'"'payload_manifest.json'"'"').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())' || result=92
/home/hzeng/envs/MASKCO_env/bin/python -B -c 'import pathlib,json,hashlib
r=pathlib.Path('"'"'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13'"'"');m={}
for p in (r/'"'"'outputs'"'"').rglob('"'"'*'"'"'):
 if p.is_file():
  h=hashlib.sha256()
  with p.open('"'"'rb'"'"') as f:
   for block in iter(lambda:f.read(1048576),b'"'"''"'"'):h.update(block)
  m[str(p.relative_to(r))]=h.hexdigest()
(r/'"'"'output_manifest.json'"'"').write_text(json.dumps(m,indent=2))' || result=93
printf "%s\n" "$result" > /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/static_profit_20261021/dev13/run.exit
exit "$result"
