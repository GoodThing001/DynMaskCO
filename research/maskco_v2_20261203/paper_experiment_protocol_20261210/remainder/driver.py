"""Execute pre-registered blocks in isolated, pinned worker lanes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "p0_1_objective_20261210/run02"
sys.path.insert(0,str(PREVIOUS))
from campaign import bind, read, runtime, write


def worker(stage, cpu, blocks, rows):
    bind(cpu)
    method = importlib.import_module(stage)
    if hasattr(method, "environment"):
        helpers = method.environment()
    else:
        helpers = runtime()
    for cells in blocks:
        row = rows[cells[0]["source_case_id"]]
        for result in method.run(row, cells, cpu, helpers):
            cell = next(c for c in cells if c["cell_id"]==result["cell_id"])
            path = HERE/"cells"/f"{cell['index']:04}.json.gz"
            write(path,result)
            print(cell["cell_id"],result.get("status"),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu",type=int)
    args=parser.parse_args()
    packet=read(HERE/"inputs.json")
    stage=packet["stage"]
    rows={r["case"]:r for r in read(HERE/"panel.json")}
    if args.cpu is not None:
        worker(stage,args.cpu,packet["lanes"][str(args.cpu)],rows)
        return
    method = importlib.import_module(stage)
    cpus=list(map(int,packet["lanes"]))
    previous=HERE/"previous_qualification.json"
    if previous.is_file():
        test=read(previous)
    elif hasattr(method,"qualify"):
        test=method.qualify(read(HERE/"qualification_panel.json"),cpus[0])
    elif stage=="factor":
        test=method.factor_screen(read(HERE/"qualification_panel.json"),cpus[0])
    else:
        test={}
    (HERE/"qualification.json").write_text(json.dumps(test,allow_nan=False),encoding="utf-8")
    (HERE/"cells").mkdir()

    def child(cpu):
        with (HERE/f"lane{cpu:02}.log").open("x",encoding="utf-8") as log:
            return subprocess.run([sys.executable,"-B",__file__,"--cpu",str(cpu)],stdout=log,
                                  stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        codes=list(pool.map(child,cpus))
    count=len(list((HERE/"cells").glob("*.json.gz")))
    (HERE/"completion.json").write_text(json.dumps(dict(count=count,expected=packet["expected"],codes=codes)),
                                      encoding="utf-8")
    if any(codes) or count!=packet["expected"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
