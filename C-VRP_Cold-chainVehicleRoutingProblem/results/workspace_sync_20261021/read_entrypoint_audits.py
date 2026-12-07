import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,PROFILES,save,OUT
label=sys.argv[1];c,r=connect(label);native=r.lstrip('/') if PROFILES[label]['windows'] else r
code="""from pathlib import Path
import json
p=Path(ROOT)/'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021'/('entrypoint_'+LABEL)
rows={name:json.loads((p/(name+'.json')).read_text(encoding='utf8'))['final']['independently_audited'] for name in ['alns','vns']}
assert all(rows.values())
print(json.dumps(rows))""".replace('ROOT',repr(native)).replace('LABEL',repr(label))
try:
 checks=execute(c,label,code);path=OUT/('server_'+label+'_entrypoint.json');d=json.loads(path.read_text(encoding='utf8'));d['independent_route_audits']=checks;save(path,d);print(json.dumps(dict(server=label,audits=checks)))
finally:c.close()
