from inventory import *
program=r"""
from pathlib import Path
import json
r=Path('/home/hzeng/project/MASKCO-Main')
names=['_fa01r','_es01r','_ces01r','_ess01r','_rbs01r','_rbs02r','_rds01r','_rds02r','_ts06r']
v={}
for n in names:
 p=r/n
 v[n]=dict(root=[dict(name=x.name,bytes=x.stat().st_size,dir=x.is_dir(),link=x.is_symlink()) for x in p.iterdir()],archives=[dict(path=str(x.relative_to(p)),bytes=x.stat().st_size) for q in p.iterdir() if q.is_dir() and q.name.startswith('recover') for x in q.rglob('*') if x.is_file()])
print(json.dumps(v))
"""
c,_=tr.connect(ROOT/'.vscode/sftp.json')
try:
 v=json.loads(tr.remote_exec(c,'/home/hzeng/envs/MASKCO_env/bin/python -B -c '+shlex.quote(program)))
 (HERE/'members.json').write_text(json.dumps(v,indent=2),encoding='utf-8')
 print(json.dumps(v))
finally:c.close()
