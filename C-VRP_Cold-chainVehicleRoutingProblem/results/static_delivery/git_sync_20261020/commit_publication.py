import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[4]
WORK=Path(__file__).parent
plan=json.loads((WORK/'publish_plan.json').read_text(encoding='utf-8'))
audit=json.loads((WORK/'staged_verification.json').read_text(encoding='utf-8'))
def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
assert audit['status']=='PASS'
assert git('rev-parse','HEAD')==plan['head_before']
assert git('write-tree')==audit['tree']
assert git('branch','--show-current')==plan['branch']
for name,info in plan['add_or_update'].items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==info['sha256'],name
message=WORK/'commit_message.txt'
message.write_text('Synchronize static cold-chain workflow and cleaned project layout\n\nPublish the static RRP v3 evaluator, MaskCO and fleet workflow, verified public source data, current documentation, and functional evidence. Include the completed product literature review, classic routing baselines, and pinned comparison sources.\n\nRecord the locally completed legacy cleanup as deletions while preserving pickup and negative-result provenance. Keep credentials, private files, large recovery archives, model binaries, and installed runtimes local.\n',encoding='utf-8')
subprocess.run(['git','-c','diff.renames=false','commit','--quiet','--file='+str(message)],cwd=ROOT,check=True)
commit=git('rev-parse','HEAD')
assert git('rev-parse','HEAD^')==plan['head_before']
assert git('rev-parse','HEAD^{tree}')==audit['tree']
assert not git('diff','--cached','--name-only','--no-renames')
receipt={'status':'LOCAL_COMMIT_VERIFIED_PENDING_PUSH','commit':commit,'parent':plan['head_before'],'tree':audit['tree'],'branch':plan['branch'],'target_refs':plan['target_refs'],'staged_add_or_update':len(plan['add_or_update']),'staged_deletions':len(plan['remove_from_index'])}
(WORK/'publication_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
