"""Run all sealed new thousand-customer cases through the registered budget runner."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from random import Random
import subprocess
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"budget_validation_20261210"))
import run

ARMS=("V2_quick_first","MASKCO_V2","ALNS_cached")
SEEDS=(74821,74822)
CAPS=(5,10,30,60)


def jobs():
    panel=json.loads((HERE/"holdout_panel.json").read_text(encoding="utf-8"))
    block=[(r,s,t,ARMS) for r in panel for s in SEEDS for t in CAPS]
    Random(74821).shuffle(block)
    return sorted(block,key=lambda x:x[2],reverse=True)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("holdout01",))
    p.add_argument("cores",nargs="+",type=int)
    p.add_argument("--lane",type=int)
    a=p.parse_args()
    directory=HERE/a.mode
    items=jobs()
    if a.lane is not None:
        run.lane(items[a.lane::len(a.cores)],a.cores[a.lane],directory)
        return
    directory.mkdir()
    def launch(i):
        with (directory/f"lane{i}.log").open("x",encoding="utf-8") as out:
            return subprocess.run([sys.executable,"-B",__file__,a.mode,*map(str,a.cores),"--lane",str(i)],
                                  stdout=out,stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(a.cores)) as workers:
        codes=list(workers.map(launch,range(len(a.cores))))
    completed=len(list(directory.glob("*.json.gz")))
    expected=len(items)*len(ARMS)
    (directory/"receipt.json").write_text(json.dumps(dict(completed=completed,expected=expected,returncodes=codes)),
                                          encoding="utf-8")
    raise SystemExit(0 if completed==expected and not any(codes) else 1)


if __name__=="__main__":
    main()
