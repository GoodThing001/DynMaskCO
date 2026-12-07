import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute
c,r=connect('5090')
code=r"""
import os,json,base64,re,psutil
from pathlib import Path
r=Path(ROOT);a=r/'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021';rows=json.loads((a/'moves.json').read_text(encoding='utf8'));owned=[]
for p in psutil.process_iter(['pid','cmdline']):
 try:
  if p.pid==os.getpid():continue
  for arg in p.info['cmdline'] or []:
   m=re.search(r"b64decode\('([^']+)'\)",arg)
   if not m:continue
   try:s=base64.b64decode(m.group(1)).decode()
   except Exception:continue
   if s.startswith('import runpy,sys;sys.argv=') and '/archive/server_sync_20261021/staging/runner.py' in s and "'apply'" in s:
    owned.append(dict(pid=p.pid,open_project_files=[f.path for f in p.open_files() if f.path.startswith(str(r))][:4],io_read=p.io_counters().read_bytes))
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
print(json.dumps(dict(owned=owned,moves=[{k:v for k,v in x.items() if k!='inventory'} for x in rows],protected_exists={n:(r/'C-VRP_Cold-chainVehicleRoutingProblem'/n).exists() for n in ['ckpts','02_配送线','logs','negative_result_paper']})))
""".replace('ROOT',repr(r))
try: print(json.dumps(execute(c,'5090',code)))
finally:c.close()
