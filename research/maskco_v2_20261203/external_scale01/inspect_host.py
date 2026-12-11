"""Locate the existing Linux solver installations and archived adapters."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round15"))
from deploy_smoke import connect, remote_python

if __name__ == "__main__":
    with connect() as client:
        print(remote_python(client, """
from pathlib import Path
import json, subprocess
root=Path('/home/hzeng/project/MASKCO-Main')
for key in ('*recent*','*unified*','*v2*','*archiv*','*nds*'):
 print(key, [p.name for p in root.glob(key)])
for key in ('recent_or.py','nds_economic.py','checkpoint-2000.pt'):
 q=[str(p) for p in root.rglob(key) if key!='checkpoint-2000.pt' or 'nds' in str(p).lower()]
 print(key, q[:12])
for p in Path('/home/hzeng/envs').glob('*/bin/python'):
 if any(k in str(p) for k in ('MASKCO','cc_compare')):
  print(p,subprocess.run([str(p),'-c',"import importlib.metadata as m; print({d.metadata['Name']:d.version for d in m.distributions() if d.metadata['Name'].lower() in ('pyvrp','torch','numba','jax','psutil','alns')})"],capture_output=True,text=True).stdout)
q=root/'_maskco_v2_20261208'
print('runs', [p.name for p in q.glob('*157*')])
print((q/'round142_round157'/'batch.sh').read_text()[:1300])
import inspect, importlib, pyvrp
print(inspect.getsource(importlib.import_module('pyvrp.solve').solve))
print(inspect.getsource(pyvrp.GeneticAlgorithm.run))
print(pyvrp.Client.__doc__[:1500],pyvrp.VehicleType.__doc__[:1600],pyvrp.ProblemData.__doc__[:900])
"""))
