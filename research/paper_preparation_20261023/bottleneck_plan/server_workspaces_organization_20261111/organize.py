"""Organize inactive server workspaces while preserving frozen runtime paths."""
from pathlib import Path
import datetime,json,shlex,sys
HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').exists())
sys.path.insert(0,str(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as tr
tr.LOCAL=HERE
GROUPS={
 '_ces01r':('split_history','规范经济Split_987项'),
 '_es01r':('split_history','早期经济Split'),
 '_ess01r':('split_history','首末客换位Split'),
 '_fa01r':('feasible_archive','可行解归档实验'),
 '_rbs01r':('route_block_split','路线块重排_attempt01'),
 '_rbs02r':('route_block_split','路线块重排_attempt02'),
 '_rds01r':('route_dispersal','整车分流_attempt01'),
 '_rds02r':('route_dispersal','整车分流_attempt02'),
 '_ts06r':('terminal_sequence','终点序列策略_attempt06'),
}
for n in [1,2,3,4,5,6,7,9,10,11,12,13,14]:
 GROUPS[f'_fcr{n:02d}r']=('fixed_count_regroup',f'固定车数组重排_第{n:02d}轮')
PROGRAM=r"""
from pathlib import Path
import json,hashlib,os,psutil,subprocess,datetime,shutil
root=Path('/home/hzeng/project/MASKCO-Main')
groups=GROUPS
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
if subprocess.run(['tmux','list-sessions'],capture_output=True).returncode==0:raise RuntimeError('tmux sessions present')
# The frozen runtime must remain self-contained with respect to moved workspaces.
refs=[]
for p in (root/'_ofs01r/w').rglob('*'):
 if p.is_file() and p.suffix in ('.py','.json','.sh'):
  text=p.read_text(encoding='utf-8',errors='replace')
  for name in groups:
   if str(root/name)+'/' in text:refs.append(dict(file=str(p),dependency=name))
if refs:raise RuntimeError('Frozen runtime depends on proposed archive paths: '+repr(refs))
archive=root/'archive/server_workspaces_20261111'
if archive.exists():raise FileExistsError(str(archive))
if (root/'archive').is_symlink():raise ValueError('Archive parent is symlink')
def manifest(p):
 values={}
 if p.is_symlink() or p.resolve()!=p:raise ValueError('Unexpected source path '+str(p))
 for q in p.rglob('*'):
  if q.is_symlink():raise ValueError('Symlink in workspace '+str(q))
  if q.is_file():
   h=hashlib.sha256()
   with q.open('rb') as f:
    for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
   values[q.relative_to(p).as_posix()]=dict(bytes=q.stat().st_size,sha256=h.hexdigest())
 return values
sources={};missing=[]
for name in groups:
 p=root/name
 if not p.exists():missing.append(name);continue
 if not ((p/'run.exit').exists() or (p/'exit_receipt.json').exists()):raise ValueError('No exit record: '+name)
 sources[name]=manifest(p)
if missing:raise ValueError('Missing expected workspaces '+repr(missing))
archive.mkdir(parents=True)
receipt=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),active_project_uses=active,frozen_dependency_references=refs,before_free_bytes=shutil.disk_usage(root).free,moved=[],deleted=[],protected=[str(root/'_ofs01r')],status='IN_PROGRESS')
for name,files in sources.items():
 src=root/name;group,label=groups[name];dst=archive/group/name
 if root not in src.parents or root not in dst.parents or dst.resolve()!=dst:raise ValueError('Invalid source/destination')
 dst.parent.mkdir(exist_ok=True)
 if dst.exists():raise FileExistsError(str(dst))
 src.rename(dst)
 after=manifest(dst)
 item=dict(old=str(src),new=str(dst),purpose=label,file_count=len(files),bytes=sum(v['bytes'] for v in files.values()),content_verified=files==after,old_absent=not src.exists())
 receipt['moved'].append(item)
 if files!=after:raise ValueError('Archived bytes differ '+name)
 (archive/'organization_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['# 历史服务器工作区归档','','这些目录保存已结束实验的部署源码、配置、日志或未完整回收原件，不是待执行任务。历史实验判定保持。旧绝对路径记载保留为历史身份，不用于重新启动。','','|原根目录|归档位置|用途|','|---|---|---|']
for x in receipt['moved']:lines.append('|`'+Path(x['old']).name+'`|`'+str(Path(x['new']).relative_to(archive))+'`|'+x['purpose']+'|')
lines+=['','`terminal_sequence/_ts06r`含未确认完整本地回收的原件，保留，不删除。','所有迁移文件完成前后逐文件内容核对。现行冻结运行依赖仍在项目根目录`_ofs01r/w`，没有迁移。']
(archive/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
(root/'服务器目录说明.md').write_text('# 服务器项目目录说明\n\n- `C-VRP_Cold-chainVehicleRoutingProblem/`：主扩展、数据、检查点和历史结果，保留。\n- `MASKCO_code/`、`CC_Compare/`：冻结源码及对照实现，保留。\n- `research/`、`tools/`：研究方案与执行工具，保留。\n- `_ofs01r/w/`：TAIL_LABELLED等锁定方案仍引用的冻结运行源码，保持原路径。目录内说明见`_ofs01r/用途说明.md`。\n- `archive/server_workspaces_20261111/`：22个已结束短路径工作区，按专项分类。原件映射见其README。\n\n历史结果判定、模型检查点及实验授权状态不变。归档目录不代表可直接重新启动。\n',encoding='utf-8')
(root/'_ofs01r/用途说明.md').write_text('# 冻结运行依赖，保留原路径\n\n`w/`是OFS归档的冻结源码快照，当前TAIL_LABELLED及其派生迁移方案通过绝对路径引用这里的严格评价器、原搜索实现等模块。不要删除、移动或修改`w/`。\n\n`outputs/`和`recovery/`保留OFS历史实验及回收证据；目录身份与历史判定不变。其他已结束短路径工作区已归入`../archive/server_workspaces_20261111/`。\n',encoding='utf-8')
receipt.update(status='COMPLETE',after_free_bytes=shutil.disk_usage(root).free,remaining_short_directories=sorted(p.name for p in root.iterdir() if p.is_dir() and p.name.startswith('_')))
(archive/'organization_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
""".replace('GROUPS',repr(GROUPS))

def main():
 client=None
 try:
  client,_=tr.connect(ROOT/'.vscode/sftp.json')
  def operation():
   inp,out,err=client.exec_command('/home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 -',timeout=20)
   out.channel.settimeout(130)
   inp.write(PROGRAM);inp.flush();inp.channel.shutdown_write()
   data=out.read().decode('utf-8');error=err.read().decode('utf-8');code=out.channel.recv_exit_status()
   if code:raise RuntimeError('Organization exited '+str(code)+': '+error[-4000:])
   return json.loads(data)
  receipt=tr.bounded(operation,150,client.close)
  (HERE/'organization_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps(receipt,ensure_ascii=False))
 except BaseException:
  import traceback
  (HERE/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
 finally:
  if client:client.close()
if __name__=='__main__':main()
