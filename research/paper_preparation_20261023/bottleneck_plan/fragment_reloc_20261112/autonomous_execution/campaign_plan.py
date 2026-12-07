"""Build dedicated FRAGMENT_RELOC stage plans from the locked identities."""
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent  # bottleneck_plan
OLD = BASE / "tail_labelled_xtw_multigeometry_20261111"
ONE = BASE / "xtw_n101_tail_labelled_case_20261111" / "attempt02"
TRAIN = BASE / "fixed_count_regroup_20261110" / "round13_native_online"
CONFIRM = BASE / "depot_cover_iteration_20261111" / "confirmation_inputs"
REMOTE_ROOT = PurePosixPath("/home/hzeng/project/MASKCO-Main")
ARMS = ("OFS_C", "TAIL_LABELLED", "TAIL_ABLATION", "TAIL_CANDIDATE", "ALNS")
PHASES = {
    "dev01": dict(seeds=(9200, 9201, 9202), blocks=71, post=1800),
    "dev02": dict(seeds=(9220, 9221, 9222), blocks=71, post=1800),
    "dev03": dict(seeds=(9240, 9241, 9242), blocks=71, post=1800),
    "confirm": dict(seeds=(9300, 9301, 9302, 9303, 9304), blocks=50, post=1200),
}
PREFLIGHT = 600
LOAD = 600
RECOVERY = 1800
TRANSPORT = 300
OUTER = 68
SHELL_MARGIN = 60
INITIAL_PREP = 3600
ACTIVATION_PREP = 1800
TOKEN = "APPROVE_FRAGMENT_RELOC_AUTONOMOUS_20261112"
DEPENDENCIES = ("pilot_worker.py", "native_screen.py", "native_tail.py", "regroup.cpp",
                "xtw_adapter.py", "tail_kernel.py", "kernel.py", "round02_kernel.py",
                "fixed_count_regroup.py", "checkpoint_catalog.json")


def fragment_config(phase, locked=None):
    """Finite per-phase mechanism config keyed by the tail MODE string
    (``arm.removeprefix('TAIL_')``), i.e. ``ABLATION`` / ``CANDIDATE``."""
    if phase in ("dev02", "dev03") or (phase == "confirm" and locked == "H2"):
        return {
            "ABLATION": {"whole_only": False, "dual": False, "neighbors": 4},   # H1 frozen
            "CANDIDATE": {"whole_only": False, "dual": True, "neighbors": 1},   # H2 dual-source
        }
    return {
        "ABLATION": {"whole_only": True, "dual": False, "neighbors": 4},        # donor ablation
        "CANDIDATE": {"whole_only": False, "dual": False, "neighbors": 4},      # H1 single-source
    }


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def save(file, value):
    with file.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def bounds(phase):
    spec = PHASES[phase]
    cells = spec["blocks"] * len(ARMS)
    worker = LOAD + cells * OUTER + spec["post"]
    return dict(cells=cells, worker=worker, shell=worker + SHELL_MARGIN,
                phase=PREFLIGHT + worker + SHELL_MARGIN + RECOVERY + TRANSPORT)


TOTAL = INITIAL_PREP + ACTIVATION_PREP + sum(bounds(p)["phase"] for p in PHASES)


def per_phase_budget(cells):
    import fragment_worker
    fragment_worker.worker.ARMS = ARMS
    return fragment_worker.budget(cells)


def cases_for(phase, staging=None):
    old = read(OLD / "plan.json")
    if phase == "confirm":
        sealed = CONFIRM
        rows = read(sealed / "admission_static.json")["fields_and_space"]
        cases, derived = {}, {}
        for record in rows:
            case = record["case"]
            data = read(sealed / (case + ".json"))
            geometry = data["source_name"]
            source = sealed / (geometry + ".vrp")
            if sha(source) != record["source_sha256"]:
                raise ValueError("Confirmation source changed after field admission")
            entry = dict(file=case + ".json", sha256=sha(sealed / (case + ".json")),
                         source_name=geometry,
                         geometry_sha256=hashlib.sha256(json.dumps(
                             [r[1:3] for r in data["nodes"]], separators=(",", ":")).encode()).hexdigest())
            identity = dict(old["cells"][0]["task_identity"], case=case,
                            source_sha256=entry["sha256"], geometry_sha256=entry["geometry_sha256"])
            cases[case] = dict(case=case, geometry=geometry, fold=0, role="validation",
                               data_role="external_confirmation_projection", task_identity=identity)
            derived[case] = entry
            if staging is not None:
                shutil.copyfile(sealed / (case + ".json"), staging / entry["file"])
                shutil.copyfile(source, staging / "originals" / source.name)
        return cases, derived

    one = read(ONE / "plan.json")["cells"][0]
    cases = {c["case"]: c for c in [*read(TRAIN / "plan.json")["cells"], one, *old["cells"]]}
    cases[one["case"]] = dict(one, geometry="XTW-n101")
    derived = dict(old["derived_instances"])
    identity = one["task_identity"]
    derived[one["case"]] = dict(file="derived_instance.json", source_name="XTW-n101",
                                sha256=identity["source_sha256"], geometry_sha256=identity["geometry_sha256"])
    if staging is not None:
        for case, item in derived.items():
            directory = ONE if case == one["case"] else OLD
            source_name = item["source_name"] + ".vrp"
            source = directory / "originals" / source_name
            if case == one["case"]:
                source = BASE / "tail_labelled_geometry_confirmation_20261111/source_file_review01/originals" / source_name
            shutil.copyfile(directory / item["file"], staging / item["file"])
            shutil.copyfile(source, staging / "originals" / source_name)
    return cases, derived


def matrix(phase, cases):
    cells = []
    seeds = PHASES[phase]["seeds"]
    keys = ("case", "geometry", "fold", "role", "task_identity")
    for i, case in enumerate(cases.values()):
        for j, block_seed in enumerate(seeds[:1] if case["role"] == "train" else seeds):
            offset = (i + j) % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                row = {k: case[k] for k in keys}
                row.update(arm=arm, seconds=60, block_seed=block_seed,
                           search_seed=block_seed * 10 + ARMS.index(arm),
                           id=f"FR_{row['case']}_{block_seed}_{arm}")
                cells.append(row)
    if len(cells) != bounds(phase)["cells"] or len({r["id"] for r in cells}) != len(cells):
        raise ValueError("Preregistered matrix size or identities differ")
    return cells


def stage_plan(phase, locked, staging):
    old = read(OLD / "plan.json")
    cases, derived = cases_for(phase, staging)
    cells = matrix(phase, cases)
    remote = REMOTE_ROOT / f"_fra_{phase}_20261112"
    plan = {k: old[k] for k in ("dependencies", "frozen_root", "checkpoints", "runtime")}
    plan.update(cells=cells, fragment_config=fragment_config(phase, locked),
                locked_version=locked, worker_entry=str(remote / "fragment_worker.py"),
                paths=dict(root=str(remote), workspace=str(remote)),
                scope_file=str(remote / "scope.json"), derived_instances=derived,
                **per_phase_budget(cells))
    scope = read(OLD / "scope.json")
    scope.update(scope_id=f"maskco_fra_{phase}_20261112",
                 allowed=[dict(fold=c["fold"], role=c["role"], case=c["case"]) for c in cases.values()])
    warmup = dict(fold=0, role="train", case="r101")
    if warmup not in scope["allowed"]:
        scope["allowed"].append(warmup)
    save(staging / "plan.json", plan)
    save(staging / "scope.json", scope)
    for file in DEPENDENCIES:
        shutil.copyfile(OLD / file, staging / file)
    for file in ("fragment_worker.py", "fragment_reloc.py"):
        shutil.copyfile(HERE / file, staging / file)
    for item in derived.values():
        if sha(staging / item["file"]) != item["sha256"]:
            raise ValueError("Staged derived identity differs")
    return plan


def draft():
    totals = {}
    for phase in PHASES:
        cases, _ = cases_for(phase)
        cells = matrix(phase, cases)
        pools = per_phase_budget(cells)["limits"]
        pools["native_prefixes"] = 500_000 * sum(c["arm"].startswith("TAIL_") for c in cells)
        totals[phase] = dict(**bounds(phase), pools=pools)
        with (HERE / f"matrix_{phase}.csv").open("w", encoding="utf-8", newline="") as stream:
            columns = ("id", "case", "geometry", "role", "block_seed", "search_seed", "arm", "seconds")
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(cells)
    keys = totals["dev01"]["pools"]
    pool_totals = {k: sum(v["pools"][k] for v in totals.values()) for k in keys}
    save(HERE / "budget_request.json", dict(status="AUTHORIZED", approval_token=TOKEN, wall_s=TOTAL,
         preparation_s=INITIAL_PREP, activation_preparation_s=ACTIVATION_PREP,
         stages=totals, max_search_starts=sum(v["cells"] for v in totals.values()), max_loads=3,
         max_method_versions=2, max_owned_workers=3, training=0, request_pools=pool_totals))
    print(TOTAL, pool_totals)


if __name__ == "__main__":
    draft()
