"""Submit, observe and retrieve the same-host budget comparison."""
import argparse
import json
from pathlib import Path
import shlex
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round163"))
import host

REMOTE=host.BASE/"_maskco_v2_20261208/budget_validation_20261210"


def observe(c,name):
    return json.loads(host.remote_python(c,f"""
import json
from pathlib import Path
p=Path({str(REMOTE)!r})
name={name!r}
d=p/name
end=p/(name+'.exit')
err=[]
for f in sorted(d.glob('lane*.log')):
 log=f.read_text(errors='replace')
 if 'Traceback' in log:
  err.append(log[-2200:])
print(json.dumps(dict(exit=end.read_text().strip() if end.is_file() else None,
  cells=len(list(d.glob('*.json.gz'))),errors=err[:4])))
"""))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("stage","run","status","collect","stage-profile","collect-profile","stage-learning"))
    p.add_argument("name",nargs="?",default="pilot01")
    a=p.parse_args()
    with host.connect() as c,c.open_sftp() as s:
        if a.action=="stage":
            host.mkdir(s,REMOTE)
            s.put(str(HERE/"run.py"),str(REMOTE/"run.py"))
        elif a.action=="stage-profile":
            s.put(str(HERE/"construct_profile.py"),str(REMOTE/"construct_profile.py"))
        elif a.action=="stage-learning":
            s.put(str(HERE/"learning.py"),str(REMOTE/"learning.py"))
            if "profile.py" in s.listdir(str(REMOTE)):
                s.rename(str(REMOTE/"profile.py"),str(REMOTE/"construct_profile.py"))
        elif a.action=="collect-profile":
            path=REMOTE/"profile01.json"
            s.get(str(path),str(HERE/path.name))
        elif a.action=="run":
            r=json.loads(host.remote_python(c,host.RESOURCE))
            occupied=set()
            for path in HERE.glob("cores_*.json"):
                if observe(c,path.stem.removeprefix("cores_"))["exit"] is None:
                    occupied.update(json.loads(path.read_text()))
            limit={"pilot01":5,"production60":36,"profile01":1,"learning_pilot":3,
                   "learning_pilot02":3,"learning01":16,"production_recovery":1}.get(a.name,10)
            cores=[q["cpu"] for q in r["cores"] if q["cpu"] not in occupied and q["max_sibling_load"]<35][:limit]
            if a.name=="production_recovery":
                cores=[q["cpu"] for q in r["cores"] if q["cpu"]==21 and q["cpu"] not in occupied and q["max_sibling_load"]<35]
            cores=cores[:max(0,int((r["available_ram_GiB"]-12)//3))]
            if not cores or r["free_disk_GiB"]<5:
                raise RuntimeError("No available single-core lanes")
            args=["timeout","-k","10","12000","env",f"PYTHONPATH={host.VENDOR}","CUDA_VISIBLE_DEVICES=",
                  "OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
                  "JAX_PLATFORMS=cpu",host.PYTHON,"-B",str(REMOTE/"run.py"),a.name,*map(str,cores)]
            if a.name=="profile01":
                args[-len(cores)-2:]=[str(REMOTE/"construct_profile.py"),str(cores[0])]
            if a.name.startswith("learning"):
                args[-len(cores)-2]=str(REMOTE/"learning.py")
            script=REMOTE/(a.name+".sh")
            with s.file(str(script),"wx") as f:
                f.write(shlex.join(args)+f" > {REMOTE}/{a.name}.log 2>&1\ncode=$?\necho $code > {REMOTE}/{a.name}.exit\n")
            (HERE/f"cores_{a.name}.json").write_text(json.dumps(cores))
            host.transport.remote_exec(c,shlex.join(["tmux","new-session","-d","-s",f"maskco_budget_{a.name}","bash",str(script)]))
            print(a.name,cores,flush=True)
        else:
            status=observe(c,a.name)
            print(json.dumps(status,ensure_ascii=False),flush=True)
            if a.action=="collect" and status["exit"] is not None and status["cells"]:
                output=REMOTE/(a.name+"_receipts.json.gz")
                host.remote_python(c,f"""
import gzip,json
from pathlib import Path
d=Path({str(REMOTE/a.name)!r})
o=Path({str(output)!r})
data=[]
for f in sorted(d.glob('*.json.gz')):
 with gzip.open(f,'rt',encoding='utf-8') as h:
  data.append(json.load(h))
with gzip.open(o,'wt',encoding='utf-8') as h:
 json.dump(dict(state=json.loads((d/'receipt.json').read_text()),endpoints=data),h,allow_nan=False)
""")
                s.get(str(output),str(HERE/output.name))


if __name__=="__main__":
    main()
