"""Launch and recover the registered P0-1 batch on the existing CPU host."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import json
from math import ceil
from pathlib import Path
import shlex
import sys
import tarfile
from random import Random

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
REPO = V2.parents[1]
sys.path.insert(0, str(V2 / "round163"))
import host

REMOTE = host.BASE / "_maskco_v2_20261208" / "p0_1_objective_20261210"


def staged_material():
    with (HERE.parent / "运行登记.csv").open(encoding="utf-8-sig", newline="") as src:
        cells = [r for r in csv.DictReader(src) if r["experiment"] == "P0-1" and r["role"] == "NEW"]
    by_block = defaultdict(list)
    for row in cells:
        by_block[row["execution_block"]].append(row)
    blocks = [sorted(block, key=lambda r: int(r["order_in_block"])) for block in by_block.values()]
    Random(75100).shuffle(blocks)
    chosen = {r["source_case_id"] for r in cells}
    panel = [row for row in json.loads((V2 / "all_panels_20261210/panel.json").read_text(encoding="utf-8"))
             if row["case"] in chosen]
    if len(cells) != 456 or len(blocks) != 114 or len(panel) != 38 or any(len(b) != 4 for b in blocks):
        raise ValueError("P0-1 manifest is incomplete")
    native_root = REPO / "research/paper_preparation_20261023/bottleneck_plan/supplementary_20261127/factorial_confirm01"
    base = (native_root / "masked_repair.cpp").read_text(encoding="utf-8")
    tokens = {"constexpr int customers = 100;": "constexpr int customers = P01_CUSTOMERS;",
              "101": "(customers + 1)",
              "revenue += p[3] * node(i, 3) * quality;":
                  "revenue += p[3] * node(i, 3) * (p[7] ? quality : 1.0);"}
    for before, after in tokens.items():
        if before not in base:
            raise ValueError(f"Missing frozen native source literal {before}")
        base = base.replace(before, after)
    tails = (V2 / "round159/neighborhood.cpp", V2 / "round160/regret.cpp",
             V2 / "round163/descent.cpp", V2 / "round163/exchange.cpp", V2 / "round165/kernel/reuse.cpp")
    probe = """
EXPORTED double p01_score_route(const double* nodes, const double* dist, const double* params,
                                const int* route, int length) {
    Economy e{nodes, dist, params};
    return e.value(Route(route, route + length));
}
"""
    cpp = "\n".join([base, *(p.read_text(encoding="utf-8") for p in tails), probe])
    return blocks, panel, cpp


def launch(client, sftp, folder):
    resource = json.loads(host.remote_python(client, host.RESOURCE))
    cores = [r["cpu"] for r in resource["cores"] if r["max_sibling_load"] < 35]
    cores = cores[:min(38, max(0, int((resource["available_ram_GiB"]-12)//2)))]
    if not cores or resource["free_disk_GiB"] < 4:
        raise ValueError("No admitted single-core runtime capacity on the benchmark host")
    blocks, panel, cpp = staged_material()
    host.mkdir(sftp, REMOTE)
    sftp.mkdir(str(folder))
    sftp.put(str(HERE / "campaign.py"), str(folder / "campaign.py"))
    development = json.loads((V2 / "external_scale01/panel.json").read_text(encoding="utf-8"))
    qualification = [dict(r, K=r["N"]) for r in development if r["case"] in ("C1_10_1_p500","C1_10_1_p1000")]
    if len(qualification) != 2:
        raise ValueError("Missing the two archived development qualification fixtures")
    for name, data in (
        ("inputs.json", json.dumps(dict(cores=cores, blocks=blocks), ensure_ascii=True)),
        ("panel.json", json.dumps(panel, ensure_ascii=True)),
        ("qualification_panel.json", json.dumps(qualification, ensure_ascii=True)),
        ("objective.cpp", cpp),
    ):
        with sftp.file(str(folder/name), "wx") as handle:
            handle.write(data)

    launcher = [
        ["g++", "-O3", "-std=c++17", "-shared", "-fPIC", f"-DP01_CUSTOMERS={n}",
         str(folder/"objective.cpp"), "-o", str(folder/f"objective{n}.so")]
        for n in (500, 1000)]
    cap = ceil(len(blocks)/len(cores))*240 + 1200
    solve = ["timeout", "-k", "10", str(cap), "env", f"PYTHONPATH={host.VENDOR}", "CUDA_VISIBLE_DEVICES=",
             "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
             "JAX_PLATFORMS=cpu", host.PYTHON, "-B", str(folder/"campaign.py")]
    run = " && ".join(shlex.join(cmd) for cmd in [*launcher, solve])
    script = folder/"launch.sh"
    with sftp.file(str(script), "wx") as handle:
        handle.write(f"({run}) > {folder}/driver.log 2>&1\n"
                     f"code=$?\necho $code > {folder}/exit\nexit $code\n")
    record = dict(cores=cores, ram_GiB=resource["available_ram_GiB"],
                  free_disk_GiB=resource["free_disk_GiB"], cap_s=cap,
                  endpoints=456, remote=str(folder))
    (HERE/f"{folder.name}_resources.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    host.transport.remote_exec(client, shlex.join(
        ["tmux", "new-session", "-d", "-s", f"maskco_p01_{folder.name}", "bash", str(script)]))
    print(json.dumps(record))


def inspect(client, folder):
    return json.loads(host.remote_python(client, f"""
from pathlib import Path
from collections import Counter
import json
p=Path({str(folder)!r})
flag=p/'exit'
cells=list((p/'cells').glob('*.json.gz'))
errors=[]
if flag.exists() and flag.read_text().strip() != '0':
 for file in [p/'driver.log',*p.glob('parents_*.log'),*p.glob('cells_*.log')]:
  content=file.read_text(errors='replace')
  if file.name=='driver.log' or 'Traceback' in content:
   errors.append((file.name,content[-1500:]))
print(json.dumps(dict(exists=p.is_dir(),parents=len(list((p/'parents').glob('*.json.gz'))),
                      cells=len(cells),sizes=Counter('500' if '_p500_' in x.name else '1000' for x in cells),
                      exit=flag.read_text().strip() if flag.exists() else None,
                      qualification=(p/'qualification.json').exists(),errors=errors[:4])))
"""))


def collect(client, sftp, folder, state):
    archive = folder / "evidence.tar"
    host.remote_python(client, f"""
from pathlib import Path
import tarfile
p=Path({str(folder)!r})
with tarfile.open(p/'evidence.tar','w') as tar:
 for name in ['exit','complete.json','qualification.json','driver.log','parents','cells']:
  path=p/name
  if path.exists(): tar.add(path,arcname=name)
 for file in sorted(p.glob('*.log')):
  if file.name!='driver.log': tar.add(file,arcname=file.name)
""")
    out = HERE / folder.name
    out.mkdir(exist_ok=False)
    sftp.get(str(archive), str(out/"evidence.tar"))
    with tarfile.open(out/"evidence.tar") as data:
        data.extractall(out, filter="data")
    (out/"collection.json").write_text(json.dumps(state), encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("launch", "status", "collect"))
    parser.add_argument("attempt", type=int, default=1, nargs="?")
    args = parser.parse_args()
    target = REMOTE/f"run{args.attempt:02}"
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "launch":
            launch(client, sftp, target)
            return
        state = inspect(client, target)
        print(json.dumps(state))
        if args.action == "collect" and state["exit"] is not None:
            collect(client, sftp, target, state)


if __name__ == "__main__":
    main()
