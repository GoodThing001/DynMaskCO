import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,PROFILES,save,OUT,EXT
label=sys.argv[1];c,r=connect(label);native=r.lstrip('/') if PROFILES[label]['windows'] else r;stage='C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021/staging';change=json.loads((OUT/'receipt_update.json').read_text(encoding='utf8'));s=c.open_sftp()
try:
 s.put(str(OUT/'release_manifest.json'),r+'/'+stage+'/manifest.json');s.put(str(OUT/'snapshot_blobs'/change['new_sha256']),r+'/'+stage+'/final_receipt.json')
 code=r"""
import os,json,importlib.util,shutil
from pathlib import Path
r=Path(ROOT);stage=STAGE
spec=importlib.util.spec_from_file_location('owned_runner',r/stage/'runner.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
target=m.safe(r,'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021/verification.json');source=m.safe(r,stage+'/final_receipt.json');assert m.sha(source)==NEW
assert m.sha(target) in {OLD,NEW}
backup=m.safe(r,'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021/verification_before_final_receipt.json')
if not backup.exists():shutil.copyfile(target,backup);assert m.sha(backup)==OLD
shutil.copyfile(source,target);assert m.sha(target)==NEW
m.run('verify',r,stage)
""".replace('ROOT',repr(native)).replace('STAGE',repr(stage)).replace('NEW',repr(change['new_sha256'])).replace('OLD',repr(change['previous_sha256']))
 d=execute(c,label,code,timeout=1800);save(OUT/('server_'+label+'_verification.json'),d);print(json.dumps(dict(server=label,status=d['status'],files=d['files_verified'],frozen=d['frozen_files_verified'])))
finally:s.close();c.close()
