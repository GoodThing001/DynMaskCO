"""Stage, observe, and retrieve the registered policy and fresh-mother batches."""
import argparse
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round163"))
import host

RUNS = {"sample01": ("policy", ("sample.py", "PROTOCOL.md"), 6),
        "horizon01": ("lookahead", ("run.py","rollout.py","head.py","online_methods.json","VERIFY.md"),4),
        "switch01": ("switch", ("label.py", "PROTOCOL.md"), 8),
        "learn01": ("policy", ("online.py", "policy_model.py", "trees.json", "ONLINE.md"), 8),
        "verify01": ("fresh", ("verify.py", "panel.json", "methods.json", "PROTOCOL.md"), 12),
        "field01": ("field", ("verify.py", "panel.json", "methods.json", "PROTOCOL.md"), 8),
        "fieldadaptive01": ("field", ("verify.py","panel.json","methods.json","ADAPTIVE.md"),4),
        "service01": ("deployment",("verify.py","panel.json","methods.json","PROTOCOL.md"),6),
        "extended01": ("extended",("verify.py","panel.json","methods.json","PROTOCOL.md"),8),
        "heat100_01": ("heat100",("verify.py","panel.json","methods.json","PROTOCOL.md"),6),
        "portfolio01": ("portfolio_heat",("run.py","panel.json","PROTOCOL.md"),6),
        "portfolio02": ("portfolio_heat",("run.py","panel.json","PROTOCOL.md"),6),
        "portfolioconfirm01": ("portfolio_heat",("run.py","confirmation_panel.json","PROTOCOL.md"),6),
        "adaptive01": ("fresh", ("verify.py", "panel.json", "methods.json", "PROTOCOL.md"), 12)}


def launch(client, sftp, study, name, files, limit, folder, target):
    resources = json.loads(host.remote_python(client, host.RESOURCE))
    exclude = set()
    for entry in ("online/resources_main01.json", "kernel/resources_medium01.json",
                  "route_online/resources_main01.json", "policy/resources_sample01.json"):
        if entry.startswith("online/") and (HERE/"combined/main01/receipt.json").exists():
            continue
        path = HERE / entry
        if path.exists():
            if name in ("extended01","portfolio01","portfolio02","portfolioconfirm01") and (path.parent/path.stem.removeprefix("resources_")/"receipt.json").exists():
                continue
            exclude.update(json.loads(path.read_text())["cores"])
    if name in ("field01","adaptive01","fieldadaptive01","service01","extended01","portfolio01","portfolio02","portfolioconfirm01","heat100_01"):
        for other, batch in (("fresh","verify01"),("field","field01"),("field","fieldadaptive01"),
                             ("fresh","adaptive01"),("deployment","service01"),("extended","extended01"),
                             ("kernel","refs02"),("portfolio_heat","portfolio01"),("portfolio_heat","portfolio02"),
                             ("portfolio_heat","portfolioconfirm01"),("road","main01"),("road","cap_main01"),("heat100","heat100_01")):
            resource = HERE / other / f"resources_{batch}.json"
            if resource.exists() and not (HERE / other / batch / "receipt.json").exists():
                exclude.update(json.loads(resource.read_text())["cores"])
        road=HERE/"road/resources_main01.json"
        if road.exists() and not (HERE/"road/cap_main01/receipt.json").exists():
            exclude.update(json.loads(road.read_text())["cores"])
    cores = [x["cpu"] for x in resources["cores"] if x["max_sibling_load"] < 35 and x["cpu"] not in exclude]
    if name=="horizon01":
        reserved=set(json.loads((HERE/"hundred/resources_main01.json").read_text())["cores"])
        cores=[x["cpu"] for x in resources["cores"] if x["max_sibling_load"]<35 and x["cpu"] in reserved]
    if name=="heat100_01":
        if not (HERE/"portfolio_heat/portfolio02/audit.json").exists():
            raise ValueError("The registered six physical cores are still occupied")
        reserved=set(json.loads((HERE/"portfolio_heat/resources_portfolio02.json").read_text())["cores"])
        for resource in ("fresh/resources_adaptive01.json","extended/resources_extended01.json",
                         "road/resources_main01.json","field/resources_field01.json","kernel/resources_refs02.json"):
            file=HERE/resource
            if file.exists():
                reserved.difference_update(json.loads(file.read_text())["cores"])
        cores=[x["cpu"] for x in resources["cores"] if x["max_sibling_load"]<40 and x["cpu"] in reserved]
    if name == "adaptive01" and not (folder / "verify01/receipt.json").exists():
        raise ValueError("Collect the 60-second comparison before reusing its CPU lanes")
    if name=="portfolioconfirm01" and not json.loads((folder/"portfolio02/audit.json").read_text())["development_gate"]:
        raise ValueError("The registered third-start development condition was not met")
    cores = cores[:min(limit, max(0, int((resources["available_ram_GiB"] - 8) // 3)))]
    if not cores or resources["free_disk_GiB"] < 2:
        raise RuntimeError("Waiting for an available core, RAM or disk")
    host.mkdir(sftp, target.parent)
    sftp.mkdir(str(target))
    for file in files:
        source = HERE / "fresh" / file if study in ("field","deployment","extended","heat100") and file in ("verify.py","methods.json") else folder / file
        if study=="lookahead" and file=="head.py":
            source=HERE/"insertion"/file
        sftp.put(str(source), str(target / file))
    wall = 7200
    (folder / f"resources_{name}.json").write_text(json.dumps(dict(cores=cores, resources=resources,
                                                                  wall_cap_s=wall), indent=2))
    cmd = ["timeout", "-k", "10", str(wall), "taskset", "-c", ",".join(map(str, cores)), "env",
           "CUDA_VISIBLE_DEVICES=", "JAX_PLATFORMS=cpu", f"PYTHONPATH={host.VENDOR}",
           "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
           host.PYTHON, "-B", str(target / files[0]), name, *map(str, cores)]
    with sftp.file(str(target / "run.sh"), "wx") as stream:
        stream.write(shlex.join(cmd) + f" > {target}/driver.log 2>&1\ncode=$?\necho $code > {target}/exit\nexit $code\n")
    session = f"maskco165_{study}_{name}"
    host.transport.remote_exec(client, shlex.join(["tmux", "new-session", "-d", "-s", session, "bash", str(target / "run.sh")]))
    print(session, cores, flush=True)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("run", "watch", "status"))
    cli.add_argument("name", choices=RUNS)
    args = cli.parse_args()
    study, files, limit = RUNS[args.name]
    folder = HERE / study
    target = host.ROOT.parent / ("round165_" + study) / args.name
    host.HERE = host.transport.LOCAL = folder
    with host.connect() as client, client.open_sftp() as sftp:
        if args.action == "run":
            launch(client, sftp, study, args.name, files, limit, folder, target)
            return
        current = -1
        while True:
            state = host.status(client, target, args.name)
            if current != state["cells"] or state["exit"] is not None:
                print(json.dumps(state), flush=True)
                current = state["cells"]
            if not state["exists"]:
                raise ValueError("Missing registered launch")
            if state["exit"] is not None:
                if args.action == "watch":
                    host.collect(sftp, target, args.name, state)
                return
            if args.action == "status":
                return
            time.sleep(30)


if __name__ == "__main__":
    main()
