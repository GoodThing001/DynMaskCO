"""Remove only exact, locally preserved remote duplicates listed in the manifest."""
from inventory import *
import time,traceback

def main():
 m=json.loads((HERE/'deletion_manifest.json').read_text(encoding='utf-8'))
 remote=json.loads((HERE/'remote_duplicate_inventory.json').read_text(encoding='utf-8'))
 targets=[]
 for t in m['verified']:
  parts=t['remote'].split('/');name=parts[5];sub='/'.join(parts[6:])
  assert name not in ['_ofs01r','_ts06r']
  if sub=='outputs':expected=remote[name]['files'];kind='directory'
  else:expected=remote[name]['archives'][sub]['members'];kind='zip'
  targets.append(dict(path=t['remote'],kind=kind,expected=expected))
 program=r"""
from pathlib import Path
import json,os,psutil,shutil,hashlib,zipfile,datetime,subprocess
root=Path('/home/hzeng/project/MASKCO-Main')
targets=TARGETS
me=psutil.Process();exclude={me.pid}|{p.pid for p in me.parents()};active=[]
for p in psutil.process_iter(['pid','uids','name']):
 if p.pid in exclude:continue
 try:
  if p.info['uids'].real!=os.getuid():continue
  values=[p.cwd()]+p.cmdline()+[x.path for x in p.open_files()]
  if any(str(root) in v for v in values):active.append(dict(pid=p.pid,name=p.info['name']))
 except psutil.NoSuchProcess:pass
 except psutil.AccessDenied:
  if p.info['name'] not in ['systemd','(sd-pam)','sshd','sshd-session','sftp-server']:raise
if active:raise RuntimeError('Project processes present: '+repr(active))
if subprocess.run(['tmux','list-sessions'],capture_output=True).returncode==0:raise RuntimeError('tmux sessions present; preserve all targets')
def sha(f):
 h=hashlib.sha256()
 while True:
  b=f.read(4*1024*1024)
  if not b:break
  h.update(b)
 return h.hexdigest()
# All targets must still match before the first deletion.
for t in targets:
 p=Path(t['path'])
 if not p.is_absolute() or p.is_symlink() or p.resolve()!=p or root not in p.parents:raise ValueError('Target outside allowed root')
 if p.parts[len(root.parts)] in ['_ofs01r','_ts06r','C-VRP_Cold-chainVehicleRoutingProblem','MASKCO_code','CC_Compare']:raise ValueError('Protected directory')
 observed={}
 if t['kind']=='directory':
  for q in p.rglob('*'):
   if q.is_symlink():raise ValueError('Symlink in target')
   if q.is_file():
    with q.open('rb') as f:observed[q.relative_to(p.parent).as_posix()]=dict(bytes=q.stat().st_size,sha256=sha(f))
 else:
  with zipfile.ZipFile(p) as z:
   for info in z.infolist():
    if not info.is_dir():
     with z.open(info) as f:observed[info.filename]=dict(bytes=info.file_size,sha256=sha(f))
 if observed!=t['expected']:raise ValueError('Content changed: '+str(p))
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),active_project_uses=active,before_free_bytes=shutil.disk_usage(root).free,deleted=[])
for t in targets:
 p=Path(t['path'])
 try:
  size=int(subprocess.check_output(['du','-sx','-B1',str(p)],text=True).split()[0])
  if t['kind']=='directory':shutil.rmtree(p)
  else:p.unlink()
  result['deleted'].append(dict(path=str(p),allocated_bytes=size,absent=not p.exists()))
 except BaseException as e:
  result['failure']=dict(path=str(p),type=type(e).__name__,message=str(e));break
result['after_free_bytes']=shutil.disk_usage(root).free
result['allocated_bytes_removed']=sum(x['allocated_bytes'] for x in result['deleted'])
result['status']='COMPLETE' if len(result['deleted'])==len(targets) and all(x['absent'] for x in result['deleted']) else 'PARTIAL'
print(json.dumps(result))
""".replace('TARGETS',repr(targets))
 c=None;begin=time.perf_counter()
 try:
  c,_=tr.connect(ROOT/'.vscode/sftp.json')
  def operation():
   inp,out,err=c.exec_command('/home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 -',timeout=20)
   out.channel.settimeout(130)
   inp.write(program);inp.flush();inp.channel.shutdown_write()
   raw=out.read().decode('utf-8');error=err.read().decode('utf-8');code=out.channel.recv_exit_status()
   if code:raise RuntimeError('Cleanup exited '+str(code)+': '+error[-3000:])
   return raw
  raw=tr.bounded(operation,150,c.close)
  result=json.loads(raw);result['local_elapsed_s']=time.perf_counter()-begin
  (HERE/'deletion_receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
  print(json.dumps(result))
 except BaseException as e:
  (HERE/'deletion_error.json').write_text(json.dumps(dict(type=type(e).__name__,message=str(e),traceback=traceback.format_exc(),elapsed_s=time.perf_counter()-begin),indent=2),encoding='utf-8');raise
 finally:
  if c:c.close()
if __name__=='__main__':main()
