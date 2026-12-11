"""Dispatch only missing cells on the same experiment host."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys


HERE = Path(__file__).resolve().parent
PANEL = HERE.parent / "all_panels_20261210"
PY_RECENT = "/home/hzeng/envs/cc_compare/bin/python"


def read(path):
    with gzip.open(path,"rt",encoding="utf-8") as f:
        return json.load(f)["endpoints"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("cores")
    parser.add_argument("methods",nargs="*")
    args=parser.parse_args()
    data=json.loads((HERE/"missing.json").read_text(encoding="utf-8"))
    rows=json.loads((PANEL/"panel.json").read_text(encoding="utf-8"))
    index={row["case"]:row for row in rows}
    items=[(m,c) for m,c in data if not args.methods or m in args.methods]
    if args.name.startswith("recovery"):
        attempts=[d for d in HERE.iterdir() if d.is_dir() and not d.name.startswith("pilot")]
        items=[(m,c) for m,c in items if any((d/f"{c}_{m}.failure").is_file() for d in attempts)
               and not any((d/f"{c}_{m}.json.gz").is_file() for d in attempts)]
    Random(74701).shuffle(items)
    pilot=args.name.startswith("pilot")
    if pilot:
        def select(method, group, n=None):
            return next((m,c) for m,c in items if m==method and index[c]["group"]==group and
                        (n is None or index[c]["N"]==n) and
                        (group!="雅典四车" or index[c]["source_case"]=="athens_day_9"))
        methods=set(m for m,_ in items)
        items=[select(m,"雅典四车") for m in sorted(methods)]+[
            select(m,"XLTW",1000) for m in sorted(methods-set(("ALNS_plus","NDS_Econ","PyVRP_HGS")))]
    cpus=list(map(int,args.cores.split(",")))
    out=HERE/args.name
    out.mkdir()
    budget=10 if pilot else 60

    def lane(cpu, cells):
        for method,case in cells:
            name=f"{case}_{method}"
            interp=PY_RECENT if method in ("RouteFinder","CaDA","MVMoE","RRNCO") else sys.executable
            command=["timeout","-k","4","150","taskset","-c",str(cpu),interp,"-B",os.environ["MASKCO_ENTRY"],
                     method,case,str(budget),str(out/f"{name}.json.gz")]
            with (out/f"{name}.log").open("x",encoding="utf-8") as log:
                code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
            if code:
                (out/f"{name}.failure").write_text(str(code))

    with ThreadPoolExecutor(max_workers=len(cpus)) as workers:
        jobs=[workers.submit(lane,cpu,items[k::len(cpus)]) for k,cpu in enumerate(cpus)]
        for job in jobs:
            job.result()
    state=dict(expected=len(items),completed=len(list(out.glob("*.json.gz"))),failed=len(list(out.glob("*.failure"))))
    (out/"receipt.json").write_text(json.dumps(state),encoding="utf-8")
    print(state,flush=True)
    raise SystemExit(1 if state["failed"] else 0)


if __name__=="__main__":
    main()
