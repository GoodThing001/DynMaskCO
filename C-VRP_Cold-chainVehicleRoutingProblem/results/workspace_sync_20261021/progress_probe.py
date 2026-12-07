import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,PROFILES
label=sys.argv[1];c,r=connect(label);native=r.lstrip('/') if PROFILES[label]['windows'] else r
code="""import json
from pathlib import Path
r=Path(ROOT);a=r/'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021';p=a/'moves.json';rows=json.loads(p.read_text(encoding='utf8')) if p.exists() else [];print(json.dumps(dict(server=LABEL,moves=len(rows),last=[v['original'] for v in rows[-4:]],old_cc_archived=(a/'legacy/CC_Compare').exists(),new_cc=(r/'CC_Compare/models').exists(),applied=(a/'staging/applied.json').exists())))""".replace('ROOT',repr(native)).replace('LABEL',repr(label))
try:print(json.dumps(execute(c,label,code)))
finally:c.close()
