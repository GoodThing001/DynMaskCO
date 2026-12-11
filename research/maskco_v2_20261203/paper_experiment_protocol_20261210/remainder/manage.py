"""Stage and retrieve the remaining registered experiment blocks."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path, PurePosixPath
from random import Random
import shlex
import sys
import tarfile
import time

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path.insert(0,str(V2/"round163"))
import host

EXPERIMENTS=dict(factor="P0-3",sensitivity="P0-2",seeds="P0-4",exact="P1-1",pressure="P1-2",deadline="P1-3")
JOB_COUNT=dict(factor=342,sensitivity=720,seeds=393,exact=168,pressure=336,deadline=76)
SLUG={key:f"{label.lower().replace('-','_')}_{key}_20261210" for key,label in EXPERIMENTS.items()}
BASE=host.BASE/"_maskco_v2_20261208"


def job(stage, attempt):
    return BASE/SLUG[stage]/f"run{attempt:02}"


def cells_for(stage):
    with (HERE.parent/"运行登记.csv").open(encoding="utf-8-sig",newline="") as src:
        cases=[r for r in csv.DictReader(src) if r["experiment"]==EXPERIMENTS[stage] and r["role"]=="NEW"]
    if len(cases)!=JOB_COUNT[stage]:
        raise ValueError("Manifest changed")
    return [dict(r,index=i) for i,r in enumerate(cases)]


def parents_cores():
    source=HERE.parent/"p0_1_objective/run02/cells"
    cores={}
    for file in source.glob("*_A_FULL.json.gz"):
        with gzip.open(file,"rt",encoding="utf-8") as stream:
            row=json.load(stream)
        cores[(row["case"],str(row["seed"]))]=row["cpu"]
    if len(cores)!=114:
        raise ValueError("Missing matched complete arms")
    return cores


def packet(stage, cores, resume=None):
    cases=cells_for(stage)
    saved=HERE/f"{stage}_retained.json"
    if saved.exists():
        retained=set(json.loads(saved.read_text(encoding="utf-8"))["indices"])
        cases=[r for r in cases if r["index"] not in retained]
    pins={}
    if resume is not None:
        previous=HERE/f"{stage}_run{resume:02}"
        result=json.loads((previous/"retrieval.json").read_text(encoding="utf-8"))
        if result["exit"] not in ("124","125"):
            raise ValueError("A timeout receipt is required for this continuation")
        done={}
        for file in (previous/"cells").glob("*.json.gz"):
            with gzip.open(file,"rt",encoding="utf-8") as source:
                cell=json.load(source)
            done[cell["cell_id"]]=cell["cpu"]
        for case in cases:
            if case["cell_id"] in done:
                pins[case["execution_block"]]=done[case["cell_id"]]
        cases=[r for r in cases if r["cell_id"] not in done]
    blocks=defaultdict(list)
    for row in cases:
        blocks[row["execution_block"]].append(row)
    shuffled=list(blocks.values())
    Random(75100).shuffle(shuffled)
    lanes=defaultdict(list)
    if stage=="factor":
        previous=parents_cores()
        for block in shuffled:
            head=block[0]
            lanes[previous[head["case_id"],head["seed"]]].append(block)
    else:
        # Assign complete blocks, balancing registered seconds.
        work=dict.fromkeys(cores,0)
        held={pins[b[0]["execution_block"]] for b in shuffled if b[0]["execution_block"] in pins}
        if not held<=set(cores):
            raise ValueError(f"Wait for the original physical cores: {sorted(held-set(cores))}")
        for block in sorted(shuffled,key=lambda b:-sum(int(r["budget_s"]) for r in b)):
            cpu=pins.get(block[0]["execution_block"],min(work,key=work.get))
            lanes[cpu].append(block)
            work[cpu]+=sum(int(r["budget_s"]) for r in block)
    for lane in lanes.values():
        for block in lane:
            block.sort(key=lambda row:int(row["order_in_block"]))
    return dict(stage=stage,lanes=lanes,expected=len(cases)),{r["source_case_id"] for r in cases}


def rstatus(client, folder):
    return json.loads(host.remote_python(client,f"""
import json
from pathlib import Path
p=Path({str(folder)!r}); status=p/'exit'
exit=status.read_text().strip() if status.exists() else None
errors=[]
done={{f.name for f in (p/'cells').glob('*.gz')}}
qualification=(p/'qualification.json').exists()
for f in [p/'driver.log',*p.glob('lane*.log')]:
 if not f.exists(): continue
 with f.open('rb') as h:
  h.seek(max(0,f.stat().st_size-2600)); t=h.read().decode(errors='replace')
 if 'Traceback' in t or (exit and exit!='0' and f.name=='driver.log'): errors.append([f.name,t])
active=[]
if p.exists() and exit is None:
 inputs=json.loads((p/'inputs.json').read_text())
 for cpu,blocks in inputs['lanes'].items():
  if not qualification or any(format(x['index'],'04')+'.json.gz' not in done for block in blocks for x in block):
   active.append(int(cpu))
print(json.dumps(dict(exists=p.is_dir(),exit=exit,completed=len(done),active=active,
 qualified=qualification,errors=errors[:6])))
"""))


def launch(client,sftp,stage,folder,limit,resume=None):
    resource=json.loads(host.remote_python(client,host.RESOURCE))
    reserved=set()
    for file in HERE.glob("*_resources.json"):
        known=json.loads(file.read_text(encoding="utf-8"))
        state=rstatus(client,PurePosixPath(known["remote"]))
        if state["exists"] and state["exit"] is None:
            reserved.update(state["active"])
    idle=[r["cpu"] for r in resource["cores"] if r["max_sibling_load"]<38 and r["cpu"] not in reserved]
    cores=idle[:min(limit,max(0,int((resource["available_ram_GiB"]-12)//3)))]
    if not cores or resource["free_disk_GiB"]<4:
        raise ValueError("No admitted resources")
    inputs,used=packet(stage,cores,resume)
    if stage=="factor" and not inputs["lanes"].keys()<=set(idle):
        raise ValueError("One of the original P0-1 physical cores is busy")
    if resource["free_disk_GiB"]<4 or not inputs["lanes"]:
        raise ValueError("No admitted resources")
    panel=[r for r in json.loads((V2/"all_panels_20261210/panel.json").read_text(encoding="utf-8")) if r["case"] in used]
    fixtures=[dict(r,K=r["N"],group="GH资格核验") for r in json.loads((V2/"external_scale01/panel.json").read_text(encoding="utf-8"))
              if r["case"] in ("C1_10_1_p500","C1_10_1_p1000")]
    if stage in ("seeds","exact"):
        fixtures += [r for r in json.loads((V2/"all_panels_20261210/panel.json").read_text(encoding="utf-8"))
                     if r["case"] in ("road_field_pb-0068_p100","road_athens_day_4","c105")]
    host.mkdir(sftp,folder.parent)
    sftp.mkdir(str(folder))
    for file in ("driver.py",)+(("factor.py",) if stage=="factor" else ("methods.py",f"{stage}.py")):
        sftp.put(str(HERE/file),str(folder/file))
    if resume is not None:
        admitted=HERE/f"{stage}_run{resume:02}/qualification.json"
        sftp.put(str(admitted),str(folder/"previous_qualification.json"))
    for name,payload in (("panel.json",panel),("inputs.json",inputs),("qualification_panel.json",fixtures)):
        with sftp.file(str(folder/name),"wx") as handle:
            handle.write(json.dumps(payload,ensure_ascii=True))
    auxiliary=HERE/"uploads"/stage
    if auxiliary.is_dir():
        for p in auxiliary.iterdir():
            if p.is_file():
                sftp.put(str(p),str(folder/p.name))
    prelude=[]
    if stage=="exact":
        sftp.put(str(V2/"round168_journal_development/exact.cpp"),str(folder/"exact.cpp"))
        prelude.append(["g++","-std=c++17","-O3","-fPIC","-shared",str(folder/"exact.cpp"),"-o",str(folder/"route_partition.so")])
    if stage=="sensitivity":
        old=BASE/"p0_1_objective_20261210/run02/objective.cpp"
        with sftp.file(str(old),"r") as src:
            code=src.read().decode("utf-8")
        token="(p[7] ? quality : 1.0)"
        if token not in code:
            raise ValueError("The objective source does not expose the registered spoilage weight")
        with sftp.file(str(folder/"objective.cpp"),"wx") as out:
            out.write(code.replace(token,"(p[7] == 1.0 ? quality : 1.0 - p[7] * (1.0 - quality))"))
        for n in (500,1000):
            prelude.append(["g++","-std=c++17","-O3","-fPIC","-shared",f"-DP01_CUSTOMERS={n}",
                            str(folder/"objective.cpp"),"-o",str(folder/f"objective{n}.so")])
    max_s=max(sum(int(x["budget_s"]) for block in b for x in block) for b in inputs["lanes"].values())
    cmd=["timeout","-k","10",str(max_s+max(1500,max_s if resume is None else 2*max_s)),
         "env",f"PYTHONPATH={host.VENDOR}","CUDA_VISIBLE_DEVICES=",
         "OPENBLAS_NUM_THREADS=1","OMP_NUM_THREADS=1","MKL_NUM_THREADS=1","NUMBA_NUM_THREADS=1",
         "JAX_PLATFORMS=cpu",host.PYTHON,"-B",str(folder/"driver.py")]
    with sftp.file(str(folder/"start.sh"),"wx") as handle:
        chain=" && ".join(shlex.join(x) for x in [*prelude,cmd])
        handle.write(f"({chain}) > {folder}/driver.log 2>&1\ncode=$?\necho $code > {folder}/exit\nexit $code\n")
    audit=dict(cores=list(inputs["lanes"]),stage=stage,run=folder.name,expected=inputs["expected"],
               registered_wall_upper_s=max_s,remote=str(folder))
    host.transport.remote_exec(client,shlex.join(["tmux","new-session","-d","-s",f"maskco_{stage}_{folder.name}","bash",str(folder/"start.sh")]))
    (HERE/f"{stage}_{folder.name}_resources.json").write_text(json.dumps(audit,indent=2),encoding="utf-8")
    print(json.dumps(audit))


def collect(client,sftp,stage,folder):
    result=rstatus(client,folder)
    print(json.dumps(result))
    if result["exit"] is None:
        return
    host.remote_python(client,f"""
from pathlib import Path
import tarfile
p=Path({str(folder)!r})
with tarfile.open(p/'cells.tar','w') as tar:
 for file in list((p/'cells').glob('*.gz')) + [p/'exit',p/'completion.json',p/'qualification.json',p/'driver.log']:
  if file.exists(): tar.add(file,arcname=file.relative_to(p))
""")
    out=HERE/f"{stage}_{folder.name}"
    out.mkdir(exist_ok=False)
    sftp.get(str(folder/"cells.tar"),str(out/"cells.tar"))
    with tarfile.open(out/"cells.tar") as archive:
        archive.extractall(out,filter="data")
    (out/"retrieval.json").write_text(json.dumps(result),encoding="utf-8")


def retain():
    attempts=dict(sensitivity=2,seeds=2,pressure=1)
    resources={stage:json.loads((HERE/f"{stage}_run{attempt:02}_resources.json").read_text(encoding="utf-8"))
               for stage,attempt in attempts.items()}
    for stage,attempt in attempts.items():
        shared=set().union(*(r["cores"] for s,r in resources.items() if s!=stage))
        origin=HERE/f"{stage}_run{attempt:02}"
        blocks=defaultdict(list)
        for r in cells_for(stage):
            blocks[r["execution_block"]].append(r["index"])
        checked={}
        for path in (origin/"cells").glob("*.json.gz"):
            with gzip.open(path,"rt",encoding="utf-8") as src:
                checked[int(path.name.split(".")[0])]=json.load(src)["cpu"]
        keep=sorted(i for b in blocks.values() if all(i in checked and checked[i] not in shared for i in b)
                    for i in b)
        (HERE/f"{stage}_retained.json").write_text(json.dumps(dict(attempt=attempt,indices=keep,
            reason="Complete registered block on a physical core assigned only to this stage",
            rejected=len(checked)-len(keep))),encoding="utf-8")
        print(stage,len(keep),len(checked))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("launch","status","collect"))
    parser.add_argument("stage",choices=EXPERIMENTS)
    parser.add_argument("attempt",type=int,nargs="?",default=1)
    parser.add_argument("--cores",type=int,default=38)
    parser.add_argument("--resume-after-timeout",type=int)
    args=parser.parse_args()
    folder=job(args.stage,args.attempt)
    with host.connect() as client,client.open_sftp() as sftp:
        if args.action=="launch":
            launch(client,sftp,args.stage,folder,args.cores,args.resume_after_timeout)
        elif args.action=="status":
            print(json.dumps(rstatus(client,folder)))
        else:
            collect(client,sftp,args.stage,folder)


if __name__=="__main__":
    main()
