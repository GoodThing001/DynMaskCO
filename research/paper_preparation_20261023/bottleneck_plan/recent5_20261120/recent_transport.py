"""Transfer one named phase and recover its original receipts on the benchmark machine."""
import json
import posixpath
import shlex
import sys
import tarfile
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"maskco_masked_reconstruction_20261118/run01"))
from host_access import connect, remote_python, PROJECT, PYTHON, transport
transport.LOCAL=HERE
DEST=PROJECT+"/_maskco_recent5_20261120"


def probe(c):
    code="""from pathlib import Path
import os,sys,json,shutil,psutil,subprocess
from importlib.metadata import version
paths=['/home/hzeng/envs/MASKCO_env/bin/python','/home/hzeng/envs/cc_compare/bin/python']
script='import importlib.metadata as m,json; print(json.dumps({k:next((x.version for x in m.distributions() if x.metadata.get("Name","").lower().replace("_","-")==k),None) for k in ("torch","pyvrp","rl4co","tensordict","torchrl","jax","numpy","scipy")}))'
aff=os.sched_getaffinity(0)
phys={tuple((Path('/sys/devices/system/cpu')/f'cpu{i}'/'topology'/k).read_text().strip() for k in ('physical_package_id','core_id')) for i in aff}
print(json.dumps(dict(pythons={p:json.loads(subprocess.check_output([p,'-B','-c',script],text=True)) for p in paths if Path(p).exists()},cpu=sorted(aff),physical=len(phys),ram_gib=round(psutil.virtual_memory().available/2**30,1),disk_gib=round(shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,1),model=next(l for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),assets_existing=Path('/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets').exists())))
"""
    data=json.loads(remote_python(c,code));(HERE/"host_resources.json").write_text(json.dumps(data,indent=2),encoding="utf8")
    print(json.dumps(data))


def folder(s,path):
    try:s.stat(path)
    except FileNotFoundError:s.mkdir(path)


def main(action,name=None):
    if name and not name.isalnum():raise ValueError(name)
    with connect() as c,c.open_sftp() as s:
        if action=="probe":
            probe(c);return
        if action=="assets":
            folder(s,DEST)
            package=HERE/"assets.tar.gz"
            target=DEST+"/assets"
            s.mkdir(target)
            s.put(str(package),target+"/assets.tar.gz")
            transport.remote_exec(c,"tar -xzf "+target+"/assets.tar.gz -C "+target)
            print("assets installed");return
        if name is None:raise ValueError("phase required")
        target=DEST+"/"+name
        if action=="submit":
            if not (HERE/f"{name}.tar.gz").is_file():raise ValueError("Phase package missing")
            folder(s,DEST);s.mkdir(target);s.put(str(HERE/f"{name}.tar.gz"),target+"/inputs.tar.gz")
            cmd="cd "+target+" && "+PYTHON+" -B recent_runner.py > controller.log 2>&1"
            transport.remote_exec(c,"cd "+target+" && tar -xzf inputs.tar.gz && tmux new-session -d -s recent5_"+name+" "+shlex.quote(cmd))
            print("submitted",name);return
        if action in ("status","recover","follow"):
            if action=="follow":
                last=-1
                while True:
                    with s.open(target+"/status.json") as f:sample=json.load(f)
                    if sample["cells"]!=last:
                        print(json.dumps({k:sample[k] for k in ("cells","total_cells","complete","failed","end")}),flush=True)
                        last=sample["cells"]
                    if sample["end"]:break
                    time.sleep(30)
            try:
                with s.open(target+"/status.json") as f:state=json.load(f)
            except FileNotFoundError:
                print(transport.remote_exec(c,"cd "+target+" && ls -lt && tail -20 controller.log"))
                return
            print(json.dumps(state))
            if action in ("recover","follow"):
                if not state.get("end"):raise RuntimeError("Phase still running")
                out=HERE/"results"/name;out.mkdir(exist_ok=True,parents=True)
                transport.remote_exec(c,"cd "+target+" && tar -czf receipts.tar.gz out status.json controller.log")
                compressed=out/"receipts.tar.gz";s.get(target+"/receipts.tar.gz",str(compressed))
                with tarfile.open(compressed) as z:
                    for m in z:
                        dest=(out/m.name).resolve()
                        if not dest.is_relative_to(out.resolve()):raise ValueError(m.name)
                        if m.isdir():dest.mkdir(exist_ok=True,parents=True)
                        elif m.isfile():dest.write_bytes(z.extractfile(m).read())
            return
        raise ValueError(action)


if __name__=="__main__":main(*sys.argv[1:])
