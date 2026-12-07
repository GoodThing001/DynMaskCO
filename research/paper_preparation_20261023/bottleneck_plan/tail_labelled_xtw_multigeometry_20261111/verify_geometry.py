"""Compare public coordinate fields with the four frozen spatial families."""
import json,math
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
def sig(rows):
    a=sorted(math.dist(x[1:3],y[1:3])**2 for i,x in enumerate(rows) for y in rows[i+1:])
    return [x/a[-1] for x in a]
base=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/data/classic_static_sources_20261020/VRPTWQ_Solomon/instances/vrptwq_instances'
old={name:[list(map(float,line.split())) for line in (base/(name+'.txt')).read_text().splitlines() if line.strip()] for name in ('c101','c201','r101','rc101')}
refs={k:sig(v) for k,v in old.items()}
plan=json.loads((HERE/'plan.json').read_text());records=[]
for case,entry in plan['derived_instances'].items():
    d=json.loads((HERE/entry['file']).read_text());s=sig(d['nodes']);distances={k:max(abs(x-y) for x,y in zip(s,v)) for k,v in refs.items()}
    if min(distances.values())<1e-9:raise ValueError('new geometry coincides with a frozen family: '+case)
    records.append(dict(case=case,normalized_spectrum_max_abs_difference=distances))
with (HERE/'geometry_vs_frozen.json').open('x',encoding='utf-8') as f:json.dump(dict(status='PASS',old_families=list(old),cases=records,route_evaluations=0),f,indent=2)
print('10 new projections differ from all4 frozen spatial families; no route evaluation')
