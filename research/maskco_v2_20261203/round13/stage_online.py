"""Compare the original and new phase-trained policies on identical frozen parents."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round08"))
from common_prefix import block_name, donor, evaluate_branch, frozen_model, read, registered_blocks, staged, write


ARMS = ("distance_random", "old_raw_gap", "stage_blend")
ORDER_SEED = 72333
MODEL = HERE / "stage_blend01"
LABELS = HERE / "search_phase_labels01"
ROUND08 = HERE.parent / "round08/common_prefix01"


def new_model(day, geometry):
    metadata = read(MODEL / "metrics.json")
    fold = next(item for item in metadata["folds"] if item["held_out_day"] == day)
    saved = read(MODEL / day / "fit.json")
    if metadata["status"] != "COMPLETE" or fold != saved or fold["held_out_geometry"] != geometry:
        raise ValueError("Phase policy did not hold out the registered geometry")
    # The owning trainer excludes the holdout in both of its nine-day sources.
    if any(fold["sources"][key]["cases"] != 9 for key in ("early", "phase")):
        raise ValueError("Phase checkpoint requires nine training days in each freight pool")
    path = MODEL / fold["artifact"]
    return staged.PreferenceModel.load(path), path.relative_to(HERE.parent).as_posix()


def indexed():
    blocks = registered_blocks()
    for index, block in enumerate(blocks):
        block["index"] = index
    return blocks


def run_block(block, output, smoke_seconds=None):
    case, seed, cpu = (block[key] for key in ("case", "seed", "cpu"))
    staged.psutil.Process().cpu_affinity([cpu])
    task = staged.FreightDevTask(case)
    shared = donor(task, block)
    previous = read(ROUND08 / block_name(block) / "plan.json")
    if previous["shared"] != shared or previous["identity"] != task.identity():
        raise ValueError("The audited Round08 frozen parent is not identical")
    day, country = previous["day"], previous["country"]
    geometry = task.ins["geometry_sha256"]
    old, old_path = frozen_model(day, geometry)
    new, new_path = new_model(day, geometry)
    models = {"distance_random": (None, None), "old_raw_gap": (old, old_path), "stage_blend": (new, new_path)}
    rng = staged.np.random.default_rng(ORDER_SEED + block["index"])
    order = list(ARMS)
    rng.shuffle(order)
    staged.SEED = seed
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {**block, "day": day, "country": country, "identity": task.identity(),
                                "common": shared, "order": order, "smoke_seconds": smoke_seconds})
    for arm in order:
        model, path = models[arm]
        result = evaluate_branch(task, shared, "distance_random" if model is None else "hybrid", model, smoke_seconds)
        write(output / f"{arm}.json", dict(result, arm=arm, case=case, seed=seed, day=day, country=country,
                                           neural_artifact=path))
        print(case, seed, arm, result["U"], flush=True)
    write(output / "complete.json", {"branches": 3})


def worker(blocks, output):
    for block in blocks:
        name = block_name(block)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", block["case"], "--seed", str(block["seed"]), "--output", str(output / name)]
        with (output / f"{name}.log").open("w", encoding="utf-8") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{name}.exit").write_text(f"{status}\n", encoding="utf-8")
        if status:
            raise RuntimeError(f"Phase-policy block {name} failed, see its log")
        print("Completed", name, "on CPU", block["cpu"], flush=True)


def batch(output):
    blocks = indexed()
    known = read(LABELS / "metrics.json")
    if known["status"] != "COMPLETE" or len(blocks) != 30:
        raise ValueError("Complete phase corpus and thirty matched blocks required")
    resources = staged.psutil.virtual_memory()
    if resources.available < 512 * 1024**2:
        raise ValueError("Less than 512 MiB available for two timed workers")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "blocks": blocks, "arms": ARMS, "order_seed": ORDER_SEED, "limit_s": 60,
        "planned_branches": 90, "available_memory_before_bytes": resources.available,
        "scope": "existing development days; no physical ALNS repeats; independent timed suffixes",
    })
    started = perf_counter()
    groups = [[block for block in blocks if block["cpu"] == cpu] for cpu in (1, 3)]
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, group, output) for group in groups]
        for job in jobs:
            job.result()
    count = sum(read(output / block_name(b) / "complete.json")["branches"] for b in blocks)
    if count != 90:
        raise ValueError("Expected all ninety branch outputs")
    write(output / "complete.json", {"branches": count, "common_parent_blocks": 30,
                                     "elapsed_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case")
    parser.add_argument("--seed", type=int, default=72319)
    parser.add_argument("--smoke-seconds", type=float)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case:
        block = next(b for b in indexed() if (b["case"], b["seed"]) == (args.case, args.seed))
        run_block(block, args.output, args.smoke_seconds)
    else:
        if args.smoke_seconds is not None:
            parser.error("--smoke-seconds requires --case")
        batch(args.output)


if __name__ == "__main__":
    main()
