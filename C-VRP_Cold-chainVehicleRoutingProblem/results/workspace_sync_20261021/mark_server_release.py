import sys,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/maintenance'))
from workspace_sync_20261021 import connect,execute,PROFILES,save,OUT
label=sys.argv[1];commit=json.loads((OUT/'commit_receipt.json').read_text(encoding='utf8'));push=json.loads((OUT/'push_receipt.json').read_text(encoding='utf8'));assert push['status']=='PUSHED' and all(v==commit['commit'] for v in push['remote_refs_verified'].values())
plan=json.loads((OUT/'release_manifest.json').read_text(encoding='utf8'));mh=hashlib.sha256((OUT/'release_manifest.json').read_bytes()).hexdigest()
marker=dict(commit=commit['commit'],tree=commit['tree'],repository='https://github.com/GoodThing001/DynMaskCO',branches=push['branches'],snapshot_captured_at_utc=plan['captured_at_utc'],manifest_sha256=mh,managed_files=len(plan['deploy']),frozen_files=72,server=label,marked_at_utc=datetime.now(timezone.utc).isoformat(),later_research_runs_and_private_files_preserved=True)
local=OUT/('server_'+label+'_RELEASE.json');save(local,marker);marker_sha=hashlib.sha256(local.read_bytes()).hexdigest();c,r=connect(label);native=r.lstrip('/') if PROFILES[label]['windows'] else r;stage='C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021/staging';s=c.open_sftp()
try:
 s.put(str(local),r+'/'+stage+'/release_version.json')
 code=r"""
import os,json,importlib.util,shutil,contextlib,io
from pathlib import Path
r=Path(ROOT);stage=STAGE
spec=importlib.util.spec_from_file_location('owned_runner',r/stage/'runner.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
assert m.sha(r/stage/'manifest.json')==MANIFEST_SHA
capture=io.StringIO()
with contextlib.redirect_stdout(capture):m.run('verify',r,stage)
check=json.loads(capture.getvalue());assert check['status']=='PASS'
source=m.safe(r,stage+'/release_version.json');assert m.sha(source)==MARKER_SHA
version=json.loads(source.read_text(encoding='utf8'));assert version['commit']==__COMMIT__
out=m.safe(r,'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021/RELEASE.json')
if out.exists():
 old=m.safe(r,'C-VRP_Cold-chainVehicleRoutingProblem/archive/server_sync_20261021/versions/'+m.sha(out)+'.json');old.parent.mkdir(parents=True,exist_ok=True)
 if not old.exists():shutil.copyfile(out,old)
temp=out.with_name('RELEASE.json.tmp');shutil.copyfile(source,temp);os.replace(temp,out);assert m.sha(out)==MARKER_SHA
print(json.dumps(dict(status='PASS_COMMIT_AND_MANIFEST_MATCH',commit=version['commit'],files=check['files_verified'],frozen=check['frozen_files_verified'],version_marker=out.relative_to(r).as_posix(),protected_run_jobs=len(check['project_jobs_before']['protected_immutable_run_jobs']))))
""".replace('ROOT',repr(native)).replace('STAGE',repr(stage)).replace('MANIFEST_SHA',repr(mh)).replace('MARKER_SHA',repr(marker_sha)).replace('__COMMIT__',repr(commit['commit']))
 result=execute(c,label,code,timeout=1800);save(OUT/('server_'+label+'_release_receipt.json'),result);print(json.dumps(dict(server=label,**result)))
finally:s.close();c.close()
