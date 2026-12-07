"""Verify archived results before deleting their remote duplicates."""
from inventory import *
import hashlib

OLD=['_fa01','_es01','_ces01','_ess01','_rbs01','_rbs02','_rds01','_rds02']
FCR=ROOT/'research/paper_preparation_20261023/bottleneck_plan/fixed_count_regroup_20261110'
mapping={}
for n in OLD:
 p=ROOT/n
 mapping[n+'r']=p/'recovered' if (p/'recovered').exists() else p
for p in FCR.glob('round*'):
 f=p/'launch_intent.json'
 if f.exists() and (p/'recovered/recovery.json').exists():
  j=json.loads(f.read_text(encoding='utf-8')); mapping[Path(j['remote']).name]=p/'recovered'
program=r"""
from pathlib import Path
import json,hashlib,zipfile,os
root=Path('/home/hzeng/project/MASKCO-Main')
names=NAMES
result={}
def sha(f):
 h=hashlib.sha256()
 while True:
  b=f.read(4*1024*1024)
  if not b:break
  h.update(b)
 return h.hexdigest()
for n in names:
 p=root/n
 if p.is_symlink() or p.resolve()!=p:raise ValueError('unexpected directory '+n)
 out=p/'outputs';files={};links=[]
 if out.exists():
  for q in out.rglob('*'):
   if q.is_symlink():links.append(str(q))
   elif q.is_file():
    with q.open('rb') as f:files[q.relative_to(p).as_posix()]=dict(bytes=q.stat().st_size,sha256=sha(f))
 archives={}
 for d in p.iterdir():
  if d.is_dir() and d.name.startswith('recover'):
   for q in d.glob('*.zip'):
    members={}
    with zipfile.ZipFile(q) as z:
     for info in z.infolist():
      if not info.is_dir():
       with z.open(info) as f:members[info.filename]=dict(bytes=info.file_size,sha256=sha(f))
    archives[q.relative_to(p).as_posix()]=dict(bytes=q.stat().st_size,members=members)
 result[n]=dict(files=files,links=links,archives=archives,exit=(p/'run.exit').read_text().strip() if (p/'run.exit').exists() else None,exit_receipt=(p/'exit_receipt.json').read_text() if (p/'exit_receipt.json').exists() else None)
print(json.dumps(result))
""".replace('NAMES',repr(list(mapping)))
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def find_local(base,key):
 candidates=[base/key]
 if key.startswith('w/'):candidates.append(base/'source'/key[2:])
 if key.startswith('source/'):candidates.append(base/key)
 if key.startswith('root/'):candidates.append(base/key)
 if '/' not in key:candidates.extend([base/'root'/key,base.parent/key])
 return next((p for p in candidates if p.is_file()),None)
def main():
 c,_=tr.connect(ROOT/'.vscode/sftp.json')
 try:raw=tr.remote_exec(c,'/home/hzeng/envs/MASKCO_env/bin/python -B -c '+shlex.quote(program))
 finally:c.close()
 remote=json.loads(raw)
 (HERE/'remote_duplicate_inventory.json').write_text(json.dumps(remote,indent=2),encoding='utf-8')
 cache={};verified=[];skipped=[]
 for n,v in remote.items():
  base=mapping[n]
  for sub,files in [('outputs',v['files'])]+[(k,a['members']) for k,a in v['archives'].items()]:
   problems=[];preserved=[]
   for key,info in files.items():
    p=find_local(base,key)
    if p is None:problems.append(dict(member=key,reason='NO_LOCAL_COPY'));continue
    if str(p) not in cache:cache[str(p)]=digest(p)
    if cache[str(p)]!=info['sha256']:problems.append(dict(member=key,reason='CONTENT_DIFFERS',local=str(p)));continue
    preserved.append(dict(member=key,local=str(p),**info))
   target=dict(remote='/home/hzeng/project/MASKCO-Main/'+n+'/'+sub,local_root=str(base),file_count=len(files),preserved=preserved,problems=problems)
   if v['links']:target['problems']+=v['links']
   (skipped if target['problems'] or not files else verified).append(target)
 manifest=dict(verified=verified,skipped=skipped,remote_process_inventory='inventory.json',utc=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
 (HERE/'deletion_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 print(json.dumps(dict(verified=[dict(remote=t['remote'],files=t['file_count']) for t in verified],skipped=[dict(remote=t['remote'],problems=t['problems'][:5],count=len(t['problems'])) for t in skipped])))
if __name__=='__main__':main()
