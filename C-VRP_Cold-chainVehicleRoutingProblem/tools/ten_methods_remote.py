"""Isolated, owned ten-comparator runs. Never change a shared environment."""
import argparse
import json
import shlex
import hashlib
import shutil
import stat
from pathlib import Path
import static_rrp_remote as ssh

ROOT, EXT = ssh.ROOT, ssh.EXT

def probe(client):
    code = '''import os,json,platform,shutil,subprocess,importlib.metadata as md,psutil
packages={}
for p in ['torch','numpy','pyvrp','ortools','jax','torch-geometric','rl4co','tensordict','entmax']:
 try: packages[p]=md.version(p)
 except md.PackageNotFoundError: packages[p]=None
print(json.dumps(dict(python=platform.python_version(),affinity=sorted(os.sched_getaffinity(0)),cpu=psutil.cpu_percent(interval=2,percpu=True),memory_GB=psutil.virtual_memory().available/2**30,disk_GB=shutil.disk_usage('.').free/2**30,packages=packages,gpu=subprocess.getoutput('nvidia-smi --query-gpu=index,name,memory.free,utilization.gpu --format=csv,noheader'),gpu_processes=subprocess.getoutput('nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader'),tmux=subprocess.getoutput('tmux list-sessions'))))'''
    return json.loads(ssh.execute(client, ssh.PYTHON+' -B -c '+shlex.quote(code)))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['probe','fetch-references']);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    c,settings=ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if a.action=='fetch-references':
            parent=json.loads((EXT/'results/static_delivery/algorithm_dev_20261021/remote/dev11/outputs/diagnostics/identity.json').read_text(encoding='utf-8'))['parent']
            assert parent.startswith(settings['remotePath'].rstrip('/')+'/')
            sftp=c.open_sftp();reports={}
            try:
                for variant in ['maskco_base','directed_only']:
                    old=EXT/'results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train'/variant/'checkpoint/checkpoint.json'
                    meta=json.loads(old.read_text(encoding='utf-8'))
                    dest=a.out/variant;dest.mkdir(parents=True,exist_ok=False)
                    shutil.copyfile(old,dest/'checkpoint.json')
                    for name,expected in meta['files'].items():
                        assert name in ['weights.npz','optimizer.npz']
                        remote=parent+'/outputs/upgraded_teachers/train/'+variant+'/checkpoint/'+name
                        attr=sftp.lstat(remote)
                        assert stat.S_ISREG(attr.st_mode)
                        sftp.get(remote,str(dest/name))
                        actual=hashlib.sha256((dest/name).read_bytes()).hexdigest()
                        assert actual==expected
                        print(json.dumps(dict(variant=variant,file=name,bytes=attr.st_size,sha256=actual)),flush=True)
                    reports[variant]=dict(source=parent+'/outputs/upgraded_teachers/train/'+variant+'/checkpoint',sha256=meta['files'])
            finally:sftp.close()
            (a.out/'transfer_manifest.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
            return
        report=probe(c)
    finally:c.close()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(report))

if __name__=='__main__':main()
