"""Run or collect a named timing batch on the original holdout host."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "quick_first_holdout_20261210"
sys.path.insert(0, str(HERE.parent / "round163"))
import host

REMOTE = host.BASE / "_maskco_v2_20261208" / HERE.name


def failed_cells():
    with (OLD / "逐运行结果.csv").open(encoding="utf-8-sig", newline="") as src:
        rows = [row for row in csv.DictReader(src)
                if row["arm"] == "V2_quick_first" and row["budget_s"] == "5"
                and row["status"] == "NO_FEASIBLE_INCUMBENT"]
    if len(rows) != 15:
        raise ValueError("Expected the 15 historical five-second misses")
    return [dict(case=r["case"], seed=int(r["seed"]), cpu=int(r["cpu"]),
                 wall_s=float(r["wall_s"]), cutoff=r["constructor_cutoff"] == "True") for r in rows]


def launch(client, sftp, folder, mode):
    resource = json.loads(host.remote_python(client, host.RESOURCE))
    cores = [r["cpu"] for r in resource["cores"] if r["max_sibling_load"] < 35]
    cores = cores[:min(26, max(0, int((resource["available_ram_GiB"] - 12) // 3)))]
    if not cores or resource["free_disk_GiB"] < 4:
        raise ValueError("Insufficient single-core benchmark resources")
    misses = failed_cells()
    if mode == "diag":
        preferred = [r["cpu"] for r in misses if r["cpu"] in cores]
        cores = [*dict.fromkeys(preferred + cores)][:len(misses)]
    host.mkdir(sftp, REMOTE)
    sftp.mkdir(str(folder))
    sftp.put(str(HERE / (mode + ".py")), str(folder / (mode + ".py")))
    if mode == "bench":
        sftp.put(str(HERE / "acceleration.py"), str(folder / "acceleration.py"))
    with sftp.file(str(folder / "inputs.json"), "wx") as out:
        out.write(json.dumps(dict(misses=misses,
                                  eligible=json.loads((OLD / "analysis_membership.json").read_text(
                                      encoding="utf-8"))["eligible"],
                                  cores=cores), ensure_ascii=True))
    command = ["timeout", "-k", "10", "3600", "env", f"PYTHONPATH={host.VENDOR}", "CUDA_VISIBLE_DEVICES=",
               "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
               "JAX_PLATFORMS=cpu", host.PYTHON, "-B", str(folder / (mode + ".py"))]
    script = folder / "launch.sh"
    with sftp.file(str(script), "wx") as out:
        out.write(shlex.join(command) + f" > {folder}/driver.log 2>&1\n"
                  f"code=$?\necho $code > {folder}/exit\nexit $code\n")
    host.transport.remote_exec(client, shlex.join(
        ["tmux", "new-session", "-d", "-s", f"maskco_constructor_{folder.name}", "bash", str(script)]))
    (HERE / f"{folder.name}_resources.json").write_text(json.dumps(
        dict(cores=cores, available_ram_gib=resource["available_ram_GiB"],
             free_disk_gib=resource["free_disk_GiB"])), encoding="utf-8")
    print(json.dumps(dict(mode=mode, cores=cores)))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("launch", "status", "collect"))
    parser.add_argument("mode", choices=("diag", "bench"))
    parser.add_argument("--attempt", type=int, default=1)
    args = parser.parse_args()
    folder = REMOTE / f"{args.mode}{args.attempt:02}"
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "launch":
            launch(client, sftp, folder, args.mode)
            return
        state = json.loads(host.remote_python(client, f"""
from pathlib import Path
import json
folder = Path({str(folder)!r})
flag = folder / 'exit'
print(json.dumps(dict(exit=flag.read_text().strip() if flag.exists() else None,
 rows=len(list(folder.glob('*.json.gz'))),
 errors=[p.read_text(errors='replace')[-1800:] for p in folder.glob('*.log')
         if 'Traceback' in p.read_text(errors='replace')][:3])))
"""))
        print(json.dumps(state, ensure_ascii=False))
        if args.action == "collect" and state["exit"] is not None:
            host.remote_python(client, f"""
from pathlib import Path
import gzip,json
folder=Path({str(folder)!r})
rows=[]
for file in sorted(folder.glob('*.json.gz')):
 if file.name == 'receipts.json.gz': continue
 with gzip.open(file, 'rt', encoding='utf-8') as stream:
  rows.append(json.load(stream))
with gzip.open(folder/'receipts.json.gz', 'wt', encoding='utf-8') as stream:
 json.dump(dict(exit=(folder/'exit').read_text().strip(),rows=rows),stream,allow_nan=False)
""")
            sftp.get(str(folder / "receipts.json.gz"), str(HERE / f"{folder.name}_receipts.json.gz"))


if __name__ == "__main__":
    main()
