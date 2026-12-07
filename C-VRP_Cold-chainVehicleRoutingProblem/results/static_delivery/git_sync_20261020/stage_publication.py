import hashlib
import io
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[4]
WORK=Path(__file__).parent
plan=json.loads((WORK/'publish_plan.json').read_text(encoding='utf-8'))
assert json.loads((WORK/'secret_scan.json').read_text())['status']=='PASS'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==plan['head_before']
staged={p.decode('utf-8') for p in subprocess.check_output(['git','diff','--cached','--no-renames','--name-only','-z'],cwd=ROOT).split(b'\0') if p}
assert staged <= (set(plan['add_or_update'])|set(plan['remove_from_index']))
for name,info in plan['add_or_update'].items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==info['sha256'], name
for name in plan['sensitive_research_files_kept_locally']:
    assert (ROOT/name).is_file()

def run(args, data=None):
    result=subprocess.run(['git',*args],cwd=ROOT,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    (WORK/'staging_git_output.log').open('ab').write(result.stdout+result.stderr)
    assert result.returncode==0, 'Git operation failed; diagnostic kept in ignored local log.'

run(['update-index','--force-remove','-z','--stdin'],(WORK/'files_to_remove.nul').read_bytes())
run(['--literal-pathspecs','add','--pathspec-from-file='+str(WORK/'files_to_add.nul'),'--pathspec-file-nul'])
run(['--literal-pathspecs','add','--renormalize','--','C-VRP_Cold-chainVehicleRoutingProblem/requirements.txt'])
diff=subprocess.check_output(['git','diff','--cached','--name-status','--no-renames','-z'],cwd=ROOT).split(b'\0')
changes={}
for i in range(0,len(diff)-1,2):
    changes[diff[i+1].decode('utf-8')]=diff[i].decode('ascii')
expected=set(plan['add_or_update'])|set(plan['remove_from_index'])
assert set(changes)==expected, {'missing':sorted(expected-set(changes))[:10], 'unexpected':sorted(set(changes)-expected)[:10]}
assert {p for p,s in changes.items() if s=='D'}==set(plan['remove_from_index'])
assert not any(p.startswith(('MASKCO_code/','CC_Compare/')) for p in changes)
index={}
for record in subprocess.check_output(['git','ls-files','--stage','-z'],cwd=ROOT).split(b'\0'):
    if record:
        meta,path=record.split(b'\t',1)
        mode,oid,stage=meta.decode('ascii').split()
        assert stage=='0'
        index[path.decode('utf-8')]=(mode,oid)
assert not any(p.startswith(('research/','.vscode/')) or '/private/' in p or '/execution_secret_' in p for p in index)
assert all((ROOT/p).is_file() for p in plan['sensitive_research_files_kept_locally'])
paths=sorted(plan['add_or_update'])
objects=b''.join(index[p][1].encode('ascii')+b'\n' for p in paths)
batch=subprocess.run(['git','cat-file','--batch'],input=objects,cwd=ROOT,capture_output=True,check=True)
stream=io.BytesIO(batch.stdout)
for p in paths:
    oid,kind,size=stream.readline().decode('ascii').strip().split()
    assert kind=='blob'
    data=stream.read(int(size))
    assert hashlib.sha256(data).hexdigest()==plan['add_or_update'][p]['sha256'], p
    assert stream.read(1)==b'\n'
assert not stream.read()
E='C-VRP_Cold-chainVehicleRoutingProblem/'
pins=json.loads((ROOT/E/'comparisons/static_coldchain/SOURCE_PINS.json').read_text(encoding='utf-8'))
for pin in pins:
    for license_file in pin['license_files']:
        p=E+'comparisons/static_coldchain/upstream/'+pin['name']+'/'+license_file
        assert p in index,p
rawroot=E+'data/public_sources_20261020/refrigerated_routing_rrp/'
raw=json.loads((ROOT/rawroot/'download_manifest.json').read_text(encoding='utf-8'))
assert all(plan['add_or_update'][rawroot+x['file']]['sha256']==x['sha256'] for x in raw)
report={'status':'PASS','head_before':plan['head_before'],'staged_add_or_update':len(paths),'staged_deletions':len(plan['remove_from_index']),'staged_blob_SHA256_equals_local_files':len(paths),'original_RRP_files_verified':len(raw),'source_snapshot_licenses_present':len(pins),'six_sensitive_files_kept_locally':True,'original_upstream_and_submodule_index_changes':0,'forbidden_paths_in_index':0,'planned_index_changes_exact':True,'tree':subprocess.check_output(['git','write-tree'],cwd=ROOT,text=True).strip()}
(WORK/'staged_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
