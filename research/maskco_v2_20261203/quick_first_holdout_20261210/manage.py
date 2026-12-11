"""Compare the sealed holdout panel on the existing benchmark host."""
from argparse import ArgumentParser
import json
from pathlib import Path
import shlex
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round163"))
import host

REMOTE=host.BASE/"_maskco_v2_20261208/quick_first_holdout_20261210"
NAME="holdout01"


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("launch","observe","collect"))
    a=p.parse_args()
    with host.connect() as c,c.open_sftp() as s:
        if a.action=="launch":
            host.mkdir(s,REMOTE)
            r=json.loads(host.remote_python(c,host.RESOURCE))
            cpus=[q["cpu"] for q in r["cores"] if q["max_sibling_load"]<35][:
                  min(36,max(0,int((r["available_ram_GiB"]-12)//3)))]
            if not cpus or r["free_disk_GiB"]<4:
                raise ValueError("Insufficient same-host benchmark resources")
            for file in ("holdout.py","holdout_panel.json"):
                s.put(str(HERE/file),str(REMOTE/file))
            command=["timeout","-k","10","7200","env",f"PYTHONPATH={host.VENDOR}","CUDA_VISIBLE_DEVICES=",
                     "OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
                     "JAX_PLATFORMS=cpu",host.PYTHON,"-B",str(REMOTE/"holdout.py"),NAME,*map(str,cpus)]
            sh=REMOTE/(NAME+".sh")
            with s.file(str(sh),"wx") as stream:
                stream.write(shlex.join(command)+f" > {REMOTE}/{NAME}.log 2>&1\nstatus=$?\necho $status > {REMOTE}/{NAME}.exit\n")
            host.transport.remote_exec(c,shlex.join(["tmux","new-session","-d","-s","maskco_quick_holdout","bash",str(sh)]))
            (HERE/"resources.json").write_text(json.dumps(dict(cores=cpus,ram_gib=r["available_ram_GiB"],
                disk_gib=r["free_disk_GiB"])),encoding="utf-8")
            print(cpus)
            return
        state=json.loads(host.remote_python(c,f"""
import json
from pathlib import Path
root=Path({str(REMOTE)!r}); run=root/{NAME!r}; flag=root/({NAME!r}+'.exit')
errors=[]
for file in sorted(run.glob('lane*.log')):
 log=file.read_text(errors='replace')
 if 'Traceback' in log:
  errors.append(log[-1700:])
print(json.dumps(dict(exit=flag.read_text().strip() if flag.exists() else None,
 cells=len(list(run.glob('*.json.gz'))),errors=errors[:5])))
"""))
        print(json.dumps(state,ensure_ascii=False))
        if a.action=="collect" and state["exit"] is not None:
            out=REMOTE/"receipts.json.gz"
            host.remote_python(c,f"""
import gzip,json
from pathlib import Path
folder=Path({str(REMOTE/NAME)!r})
rows=[]
for file in sorted(folder.glob('*.json.gz')):
 with gzip.open(file,'rt',encoding='utf-8') as src:
  rows.append(json.load(src))
with gzip.open({str(out)!r},'wt',encoding='utf-8') as target:
 json.dump(dict(state=json.loads((folder/'receipt.json').read_text()),endpoints=rows),target,allow_nan=False)
""")
            s.get(str(out),str(HERE/out.name))


if __name__=="__main__":
    main()
