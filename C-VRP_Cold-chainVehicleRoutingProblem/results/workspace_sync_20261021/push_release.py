import json,re,subprocess
from pathlib import Path
r=Path.cwd();o=r/'C-VRP_Cold-chainVehicleRoutingProblem/results/workspace_sync_20261021';d=json.loads((o/'commit_receipt.json').read_text(encoding='utf8'));h=d['commit'];branch=d['branch']
assert re.fullmatch('[0-9a-f]{40}',h) and branch=='codex/o0cc-cal-phys'
remote=subprocess.check_output(['git','remote','get-url','origin'],cwd=r).decode().strip()
assert remote=='https://github.com/GoodThing001/DynMaskCO.git'
p=subprocess.run(['git','-c','http.version=HTTP/1.1','-c','http.postBuffer=134217728','push','--atomic','origin',h+':refs/heads/main',h+':refs/heads/'+branch],cwd=r,capture_output=True,text=True,encoding='utf8')
result=dict(status='PUSHED' if p.returncode==0 else 'FAILED',commit=h,branches=['main',branch],exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr)
(o/'push_receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
if p.returncode:print(json.dumps(result));raise SystemExit(p.returncode)
raw=subprocess.check_output(['git','ls-remote','origin','refs/heads/main','refs/heads/'+branch],cwd=r).decode();refs={line.split()[1]:line.split()[0] for line in raw.splitlines()};assert len(refs)==2 and all(v==h for v in refs.values())
result['remote_refs_verified']=refs;(o/'push_receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(status='PUSHED_AND_VERIFIED',commit=h,refs=refs)))
