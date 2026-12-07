"""Read-only inventory of the original 5090 project's storage and active uses."""
from pathlib import Path
import datetime
import json
import shlex
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as tr
tr.LOCAL = HERE

PROGRAM = r'''
from pathlib import Path
import datetime,json,os,psutil,shutil,subprocess
root=Path('/home/hzeng/project/MASKCO-Main').resolve()
disk=shutil.disk_usage(root)
result=dict(root=str(root),utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            disk=dict(total=disk.total,used=disk.used,free=disk.free))
du=subprocess.run(['du','-x','-B1','--max-depth=1',str(root)],capture_output=True,text=True,timeout=100)
result['directory_bytes']={}
for line in du.stdout.splitlines():
    size,path=line.split('\t',1)
    result['directory_bytes'][path]=int(size)
result['du_exit']=du.returncode
result['du_stderr']=du.stderr[-1000:]
result['children']=[dict(name=p.name,is_symlink=p.is_symlink(),resolved=str(p.resolve())) for p in root.iterdir() if p.is_dir()]
me=psutil.Process();exclude={me.pid}|{p.pid for p in me.parents()}
live=[];unknown=[]
for proc in psutil.process_iter(['pid','name','uids']):
    if proc.pid in exclude:continue
    try:
        if proc.info['uids'].real!=os.getuid():continue
        cwd=proc.cwd();args=proc.cmdline()
        references=set()
        for value in [cwd]+args:
            if str(root) in value:
                tail=value.split(str(root),1)[1].lstrip('/')
                if tail:references.add(tail.split('/',1)[0])
        opened=[]
        for item in proc.open_files():
            if item.path.startswith(str(root)+'/'):
                opened.append(item.path)
                references.add(item.path[len(str(root))+1:].split('/',1)[0])
        if references or cwd.startswith(str(root)):
            live.append(dict(pid=proc.pid,name=proc.info['name'],cwd=cwd,
                             referenced_top_dirs=sorted(references),opened_project_files=opened[:30]))
    except psutil.NoSuchProcess:pass
    except psutil.AccessDenied:unknown.append(dict(pid=proc.pid,name=proc.info['name']))
result['active_project_uses']=live
result['uninspectable_owned_processes']=unknown
t=subprocess.run(['tmux','list-sessions','-F','#{session_name}'],capture_output=True,text=True,timeout=10)
result['tmux_sessions']=t.stdout.splitlines()
print(json.dumps(result))
'''


def main():
    client, _ = tr.connect(ROOT / '.vscode/sftp.json')
    try:
        raw = tr.remote_exec(client, '/home/hzeng/envs/MASKCO_env/bin/python -B -X utf8 -c ' + shlex.quote(PROGRAM))
        value = json.loads(raw)
        (HERE / 'inventory.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(dict(disk=value['disk'], sizes=value['directory_bytes'],
                             active_project_uses=value['active_project_uses'],
                             uninspectable_owned_processes=value['uninspectable_owned_processes'],
                             tmux_sessions=value['tmux_sessions']), ensure_ascii=False))
    finally:
        client.close()


if __name__ == '__main__':
    main()
