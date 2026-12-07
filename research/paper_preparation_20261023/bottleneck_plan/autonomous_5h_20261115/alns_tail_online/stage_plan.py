"""Bind the registered matrices to the existing frozen case identities."""
import csv
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil

from contract import ARMS, BASE, HERE, KEYS, SOURCE, read

REMOTE = PurePosixPath("/home/hzeng/project/MASKCO-Main")
SEALED = BASE / "depot_cover_iteration_20261111" / "confirmation_inputs"
FILES = ("pilot_worker.py", "native_screen.py", "native_tail.py", "regroup.cpp",
         "xtw_adapter.py", "tail_kernel.py", "kernel.py", "round02_kernel.py",
         "fixed_count_regroup.py", "checkpoint_catalog.json")


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_plan(phase, folder, depth, resource):
    probe = phase == "probe"
    stage = read(HERE / "budget_request.json")["stages"][phase]
    old = read(SOURCE / "plan.json")
    by_case = {c["case"]: c for c in old["cells"]}
    by_id = {c["id"]: c for c in old["cells"]}
    folder.joinpath("originals").mkdir()
    derived = old["derived_instances"] if phase != "confirm" else {}
    cells = []
    with (HERE / f"matrix_{phase}.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        case = row["case"]
        if phase == "confirm" and case not in by_case:
            source = SEALED / (row["geometry"] + ".vrp")
            frozen = SEALED / (case + ".json")
            data = read(frozen)
            if sha(source) != data["source_sha256"]:
                raise ValueError("Sealed original identity differs")
            geom = hashlib.sha256(json.dumps([r[1:3] for r in data["nodes"]],
                                             separators=(",", ":")).encode()).hexdigest()
            entry = dict(file=frozen.name, sha256=sha(frozen), source_name=row["geometry"],
                         geometry_sha256=geom)
            derived[case] = entry
            by_case[case] = dict(fold=0, role="validation", task_identity=dict(
                old["cells"][0]["task_identity"], case=case, role="validation",
                source_sha256=entry["sha256"], geometry_sha256=geom))
        base = by_id[row["source_cell"]] if probe else by_case[case]
        cell = {k: base[k] for k in ("fold", "role", "task_identity")}
        cell.update(id=row["id"], case=case, geometry=row["geometry"], block_seed=int(row["block_seed"]))
        if probe:
            if base["arm"] != "TAIL_LABELLED" or base["case"] != case:
                raise ValueError("Replay source differs")
            source = f"originals/{base['id']}.json"
            path = folder / source
            if not path.exists():
                terminal = SOURCE / "recovered/outputs/cells" / base["id"] / "terminal.json.gz"
                audit = terminal.parents[2] / "audit" / (base["id"] + "_receipt.json")
                with gzip.open(terminal, "rt", encoding="utf-8") as archive:
                    data = json.load(archive)
                if (read(audit)["status"] != "COMPLETE" or data["failure"]
                        or not data["final"]["independently_audited"]
                        or not data["selected_incumbent_in_budget"]):
                    raise ValueError("Archived source not audited")
                save(path, dict(routes=data["routes"], final=data["final"],
                                search_finished_s=data["timing"]["search_finished_s"]))
            original = read(path)
            seconds = max(0, min(5, 60-original["search_finished_s"]))
            if abs(seconds-float(row["replay_seconds"])) > 1e-10:
                raise ValueError("Replay budget differs")
            cell.update(arm=row["variant"], seconds=seconds, source=source,
                        source_cell=base["id"], depth=int(row["original_depth"]),
                        group=row["group"], repeat=int(row["repeat"]))
        else:
            cell.update(arm=row["arm"], seconds=int(row["seconds"]), search_seed=int(row["search_seed"]))
        cells.append(cell)
    if len(cells) != stage["cells"] or len({c["id"] for c in cells}) != len(cells):
        raise ValueError("Matrix size or IDs differ")
    arms = tuple(dict.fromkeys(c["arm"] for c in cells))
    cell_limits = {a: stage["cell_limits"] for a in arms} if probe else stage["cell_limits"]
    post_limits = {a: stage["post_limits"] for a in arms} if probe else stage["post_limits"]
    stages = {"load": stage["load_limits"]}
    for name, caps in (("online", cell_limits), ("post", post_limits)):
        stages[name] = {k: sum(caps[c["arm"]].get(k, 0) for c in cells) for k in KEYS}
    limits = {k: sum(s.get(k, 0) for s in stages.values()) for k in KEYS}
    if any(limits[k] != stage["pools"][k] for k in KEYS):
        raise ValueError("Stage pools differ from approved budget")
    limits["total"] = sum(limits[k] for k in KEYS[:-1])
    if limits["total"] != stage["pools"]["total_route_request_pools"]:
        raise ValueError("Combined request pools differ")
    remote = REMOTE / f"_autonomous5h_alnstail_{phase}_20261115"
    scope = read(SOURCE / "scope.json")
    allowed = {(c["fold"], c["role"], c["case"]) for c in cells}
    if probe or phase == "dev":
        scope["artifacts"] = []
    else:
        allowed.add((0, "train", "r101"))
    scope.update(scope_id=f"autonomous5h_alnstail_{phase}_20261115", allowed=[
        dict(fold=f, role=r, case=c) for f, r, c in sorted(allowed)])
    plan = dict(frozen_root=old["frozen_root"], dependencies=old["dependencies"], cells=cells,
                checkpoints={} if probe or phase == "dev" else old["checkpoints"], depth=depth, runtime=resource,
                limits=limits, stage_limits=stages, cell_limits=cell_limits, post_limits=post_limits,
                state_limits={a: post_limits[a]["independent"]//100 for a in arms},
                paths=dict(root=str(remote), workspace=str(remote)), scope_file=str(remote/"scope.json"),
                derived_instances=derived,
                worker_entry=str(remote / ("probe_worker.py" if probe else "ejection_worker.py")))
    inputs = ((HERE if name == "pilot_worker.py" else SOURCE) / name
              for name in (("xtw_adapter.py",) if probe else FILES))
    for path in inputs:
        shutil.copyfile(path, folder / path.name)
    shutil.copyfile(BASE / "route_ejection_prepared_20261113" / "ejection.py", folder / "ejection.py")
    for name in ("reinsertion.py", "swap_economic.py", "iter_candidate.py", "selected.json", "probe_worker.py" if probe else "ejection_worker.py"):
        shutil.copyfile(HERE / name, folder / name)
    for entry in derived.values():
        source_dir = SEALED if phase == "confirm" else SOURCE
        path = source_dir / entry["file"]
        if sha(path) != entry["sha256"]:
            raise ValueError("Frozen projection identity differs")
        shutil.copyfile(path, folder / path.name)
        name = entry["source_name"] + ".vrp"
        shutil.copyfile(source_dir / ("" if phase == "confirm" else "originals") / name,
                        folder / "originals" / name)
    save(folder / "plan.json", plan)
    save(folder / "scope.json", scope)
    return plan
