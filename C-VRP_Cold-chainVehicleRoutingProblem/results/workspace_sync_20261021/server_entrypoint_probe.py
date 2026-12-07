import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,PROFILES,save,OUT
label=sys.argv[1];c,r=connect(label);native=r.lstrip('/') if PROFILES[label]['windows'] else r
code=r"""
import sys,json,subprocess,os
from pathlib import Path
r=Path(ROOT);out=r/'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021'/('entrypoint_'+LABEL)
if out.exists():raise RuntimeError('Do not overwrite prior smoke result')
p=subprocess.run([sys.executable,'-B',str(r/'CC_Compare/scripts/run_classical.py'),'--case','r101','--fold','0','--role','train','--backend','cpu','--seconds','0.05','--iterations','1','--out',str(out)],cwd=str(r),capture_output=True,text=True,encoding='utf8',timeout=120)
files=sorted(x.name for x in out.glob('*.json')) if out.exists() else []
checks={}
for x in out.glob('*search.json'):
 d=json.loads(x.read_text(encoding='utf8'));checks[x.name]=d.get('final',{}).get('independently_audited')
print(json.dumps(dict(server=LABEL,status='PASS' if p.returncode==0 else 'FAIL',exit_code=p.returncode,files=files,independent_route_audits=checks,stdout_tail=p.stdout[-400:],stderr_tail=p.stderr[-800:],outer_test_cases_used=0)))
""".replace('ROOT',repr(native)).replace('LABEL',repr(label))
try:
 result=execute(c,label,code,timeout=180);save(OUT/('server_'+label+'_entrypoint.json'),result);print(json.dumps(result))
finally:c.close()
