"""Stage, observe, and collect the single-table experiment."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

from campaign import read


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round163"))
import host

DEST=host.BASE/"_maskco_v2_20261208/single_table_20261210"
PANEL=HERE.parent/"all_panels_20261210"
OLD=HERE.parent/"final_external_20261210"


def stage(s):
    host.mkdir(s,DEST)
    cases=json.loads((PANEL/"panel.json").read_text(encoding="utf-8"))
    present=read(OLD/"endpoints_compact.json.gz")
    old={(r["arm"],r["case"]) for r in present}
    methods=set(m for m,_ in old)-{"MASKCO_V2","ALNS_cached","OR_Tools_economic"}
    missing=[(m,r["case"]) for m in sorted(methods) for r in cases if (m,r["case"]) not in old]
    print("Missing original method-case receipts",len(missing),flush=True)
    with s.file(str(DEST/"missing.json"),"w") as f:
        f.write(json.dumps(missing,ensure_ascii=True))
    for name in ("campaign.py","extend.py"):
        s.put(str(HERE/name),str(DEST/name))


def state(c,name):
    directory=str(DEST)
    return json.loads(host.remote_python(c,f"""
import json
from collections import Counter
from pathlib import Path
p=Path({directory!r}); d=p/{name!r}; exit=p/({name!r}+'.exit')
failed=list(d.glob('*.failure'))
def reason(f):
    lines=(d/(f.stem+'.log')).read_text(errors='replace').strip().splitlines()
    return lines[-1][:145] if lines else 'exit '+f.read_text().strip()
print(json.dumps(dict(exit=exit.read_text().strip() if exit.is_file() else None,
 completed=sum(1 for x in d.glob('*.json.gz') if x.name!='compact.json.gz'), failures=len(failed),
 reasons=dict(Counter(reason(f) for f in failed)),
 errors=[[f.stem,(d/(f.stem+'.log')).read_text(errors='replace')[-950:]] for f in sorted(failed)[:18]],
 tail=(p/({name!r}+'.log')).read_text(errors='replace')[-1000:] if (p/({name!r}+'.log')).is_file() else None)))
"""))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("stage","run","status","watch","collect"))
    p.add_argument("name",nargs="?",default="pilot01")
    p.add_argument("methods",nargs="*")
    a=p.parse_args()
    if a.action in ("status","watch","collect"):
        while True:
            with host.connect() as c:
                status=state(c,a.name)
                print(json.dumps(status,ensure_ascii=False),flush=True)
                if a.action in ("watch","collect") and status["exit"] is not None and status["completed"]:
                    compact=DEST.parent/"all_panels_20261210/compact.py"
                    print(host.transport.remote_exec(c,shlex.join([host.PYTHON,"-B",str(compact),str(DEST/a.name)])),flush=True)
                    with c.open_sftp() as s:
                        s.get(str(DEST/a.name/"compact.json.gz"),str(HERE/f"{a.name}_compact.json.gz"))
                if a.action!="watch" or status["exit"] is not None:
                    return
            time.sleep(45)
    with host.connect() as c,c.open_sftp() as s:
        if a.action=="stage":
            stage(s)
        elif a.action=="run":
            resources=json.loads(host.remote_python(c,host.RESOURCE))
            core_limit=4 if a.name=="pilot03" else 24 if a.name.startswith("pilot") else 36
            claimed=set()
            for record in HERE.glob("cores_*.json"):
                name=record.stem.removeprefix("cores_")
                if state(c,name)["exit"] is None:
                    claimed.update(json.loads(record.read_text(encoding="utf-8")))
            cpus=[r["cpu"] for r in resources["cores"] if r["max_sibling_load"]<35 and r["cpu"] not in claimed][:
                 min(core_limit,int((resources["available_ram_GiB"]-12)//3))]
            if not cpus or resources["free_disk_GiB"]<4:
                raise RuntimeError("No same-host resources")
            args=["timeout","-k","15","12000","env",f"PYTHONPATH={host.VENDOR}","CUDA_VISIBLE_DEVICES=",
                  "OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
                  "JAX_PLATFORMS=cpu",f"MASKCO_ENTRY={DEST}/{a.name}_entry.py",
                  host.PYTHON,"-B",str(DEST/"campaign.py"),a.name,",".join(map(str,cpus)),*a.methods]
            script=DEST/(a.name+".sh")
            with s.file(str(script),"wx") as f:
                f.write(shlex.join(args)+f" > {DEST}/{a.name}.log 2>&1\ncode=$?\necho $code > {DEST}/{a.name}.exit\n")
            s.put(str(HERE/"extend.py"),str(DEST/(a.name+"_entry.py")))
            host.transport.remote_exec(c,shlex.join(["tmux","new-session","-d","-s","maskco_single_"+a.name,"bash",str(script)]))
            (HERE/f"cores_{a.name}.json").write_text(json.dumps(cpus),encoding="utf-8")
            print(a.name,cpus,flush=True)


if __name__=="__main__":
    main()
