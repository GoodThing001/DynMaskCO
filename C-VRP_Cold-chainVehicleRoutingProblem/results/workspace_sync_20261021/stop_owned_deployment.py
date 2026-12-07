import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,save,OUT
c,r=connect('5090')
code=r"""
import os,json,base64,re,psutil,signal
from pathlib import Path
p=psutil.Process(3324793);matched=False
for arg in p.cmdline():
 m=re.search(r"b64decode\('([^']+)'\)",arg)
 if not m:continue
 try:s=base64.b64decode(m.group(1)).decode()
 except Exception:continue
 if s.startswith('import runpy,sys;sys.argv=') and '/archive/server_sync_20261021/staging/runner.py' in s and "'apply'" in s:matched=True
if not matched:raise RuntimeError('PID is not this deployment')
r=Path(ROOT);ck=r/'C-VRP_Cold-chainVehicleRoutingProblem/ckpts';a=r/'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021'
if not ck.is_dir() or (a/'legacy/C-VRP_Cold-chainVehicleRoutingProblem/ckpts').exists():raise RuntimeError('Unexpected checkpoint location')
p.terminate();p.wait(timeout=15)
legacy=a/'legacy/C-VRP_Cold-chainVehicleRoutingProblem/02_配送线';original=r/'C-VRP_Cold-chainVehicleRoutingProblem/02_配送线'
restored=False
if legacy.is_dir() and not any(legacy.iterdir()) and not original.exists():legacy.rename(original);restored=True
print(json.dumps(dict(status='OWN_DEPLOYMENT_STOPPED_BEFORE_CHECKPOINT_MOVE',pid=3324793,checkpoint_directory_unchanged=True,restored_empty_historical_directory=restored,other_processes_not_targeted=True)))
""".replace('ROOT',repr(r))
try:
 result=execute(c,'5090',code);save(OUT/'server_5090_protected_history_adjustment.json',result);print(json.dumps(result))
finally:c.close()
