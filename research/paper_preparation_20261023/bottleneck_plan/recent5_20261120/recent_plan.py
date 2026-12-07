"""Bind the new methods to the published case/seed panel and package the immutable inputs."""
import csv
import io
import json
from pathlib import Path
import random
import sys
import tarfile
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/"maskco_perishable_external_20261119"
ARMS=["ORDER_SPLIT","RouteFinder","CaDA","MVMoE","RRNCO","PyVRP"]
def read(p):return json.loads(p.read_text(encoding="utf8"))
def write(p,data):p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")
def contents(z,name,data):
    raw=json.dumps(data,indent=2,ensure_ascii=False).encode()
    entry=tarfile.TarInfo(name);entry.size=len(raw);z.addfile(entry,io.BytesIO(raw))


def package(name,parts,blocks,seconds):
    sources={"cases":{},"derived_instances":{},"sources":{}}
    admission=dict(status="PASS",cases={});files={}
    wanted={b["case"] for b in blocks}
    for p in parts:
        cat=read(p/"heldout_sources.json");ok=read(p/"heldout_admission.json")
        if ok["status"]!="PASS":raise ValueError("Input not admitted")
        for case in cat["cases"].keys()&wanted:
            if case in sources["cases"]:raise ValueError("Duplicate instance")
            for k in sources:sources[k][case]=cat[k][case]
            admission["cases"][case]=ok["cases"][case]
            f=cat["derived_instances"][case]["file"];files[f]=p/f
    if set(sources["cases"])!=wanted:raise ValueError("Missing inputs")
    solver=PREV/"reserved_validation/solver"
    files.update({f:solver/f for f in ("pool_search.py","masked_repair.cpp","split_order.cpp","block_split.py","calibration.py","calibrated.json")})
    files["external_common.py"]=PREV/"independent.py"
    files.update({f:HERE/f for f in ("recent_worker.py","recent_runner.py","recent_or.py","other_methods.py","neural_methods.py","neural_mask_oracle.py")})
    phase=dict(name=name,seconds=seconds,blocks=blocks,methods=ARMS)
    with tarfile.open(HERE/(name+".tar.gz"),"w:gz",compresslevel=3) as z:
        for f,path in files.items():z.add(path,arcname=f)
        for n,c in (("phase.json",phase),("heldout_sources.json",sources),("heldout_admission.json",admission)):
            contents(z,n,c)
    return phase,sources


def plan(qual="qual01"):
    base=PREV/"reserved_validation"; low=PREV/"xtw_low_overlap"
    pri=read(base/"heldout_sources.json")["cases"];sup=read(low/"heldout_sources.json")["cases"]
    with (low/"paired_xtw.csv").open(encoding="utf-8-sig") as panel:
        lowcase=sorted({r["case"] for r in csv.DictReader(panel) if r["panel"] in ("low_overlap_original","supplement")})
    if len(lowcase)!=10 or len(pri)!=27 or len(sup)!=3 or set(pri)&set(sup):raise ValueError(lowcase)
    cases=sorted([*pri,*sup])
    schedule=[(c,s) for c in cases for s in (33001,33002,33003)]
    rng=random.Random(20261120)
    rng.shuffle(schedule)
    perm=ARMS.copy();rng.shuffle(perm)
    blocks=[dict(case=c,seed=s,methods=perm[k%6:]+perm[:k%6]) for k,(c,s) in enumerate(schedule)]
    matrix,meta=package("benchmark01",[base,low],blocks,60)
    write(HERE/"matrix.json",matrix)
    write(HERE/"metadata.json",dict(cases=meta["cases"],primary=list(pri),low_overlap=lowcase))
    dev=["dk_data100_a","xtw_n298_p100","gh_c1_6_1_p100"]
    technical=ARMS if qual=="qual01" else ["RRNCO"]
    q,_=package(qual,[PREV],[dict(case=c,seed=56997,methods=[m]) for c in dev for m in technical],30)
    write(HERE/(qual+".json"),q)


def assets():
    entries=read(HERE/"assets_other.json")
    for file in sorted((HERE/"neural_assets").rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts and file.suffix!=".pyc":
            n=file.relative_to(HERE).as_posix();entries[n]=n
    if len(set(entries.values()))!=len(entries):raise ValueError("Asset path conflict")
    with tarfile.open(HERE/"assets.tar.gz","w:gz",compresslevel=2) as z:
        for n,m in entries.items():z.add(HERE/n,arcname=m)
    print(len(entries),"native files and weights")


if __name__=="__main__":
    if sys.argv[1:]==["assets"]: assets()
    else:plan(*sys.argv[1:])
