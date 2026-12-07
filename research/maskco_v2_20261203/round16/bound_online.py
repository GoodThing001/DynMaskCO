"""Time a local economic-partition priority on the frozen common-prefix blocks."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

from local_bound import JitOptions, local_split_value, np, score_moves

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round13"))
from stage_online import ROUND08, block_name, donor, evaluate_branch, frozen_model, indexed, read, staged, write


ARMS = ("distance_random", "neural_hybrid", "bound_hybrid")
SEED = 72337
OriginalStateCandidates = staged.StateCandidates


class PartitionCandidates(OriginalStateCandidates):
    def __init__(self, task, routes, model, policy, timing, rng):
        super().__init__(task, routes, None, "distance", timing, rng)
        self.policy = "hybrid"
        if self.moves:
            started = perf_counter()
            bounds, _ = score_moves(task, routes, self.moves)
            timing["features_s"] += perf_counter() - started
            started = perf_counter()
            self.ranks["neural"] = np.argsort(-bounds, kind="stable")
            self.cursors["neural"] = 0
            timing["ranking_s"] += perf_counter() - started


def run_block(block, output, smoke=None):
    case, seed, cpu = (block[key] for key in ("case", "seed", "cpu"))
    staged.psutil.Process().cpu_affinity([cpu])
    task = staged.FreightDevTask(case)
    previous = read(ROUND08 / block_name(block) / "plan.json")
    common = donor(task, block)
    if previous["shared"] != common or previous["identity"] != task.identity():
        raise ValueError("Expected the unchanged previously audited common parent")
    day, country = previous["day"], previous["country"]
    model, model_path = frozen_model(day, task.ins["geometry_sha256"])
    began = perf_counter()
    jit = JitOptions(task)
    local_split_value(jit.nodes, jit.distances, jit.params, np.asarray([1, 2], dtype=np.int32))
    warm_seconds = perf_counter() - began
    del jit
    order = list(ARMS)
    np.random.default_rng(SEED + block["index"]).shuffle(order)
    staged.SEED = seed
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {**block, "identity": task.identity(), "common": common, "day": day,
                                "country": country, "order": order, "smoke": smoke,
                                "local_jit_warmup_s": warm_seconds})
    for arm in order:
        provider = PartitionCandidates if arm == "bound_hybrid" else OriginalStateCandidates
        with patch.object(staged, "StateCandidates", provider):
            result = evaluate_branch(task, common, "distance_random" if arm == "distance_random" else "hybrid",
                                     model if arm == "neural_hybrid" else None, smoke)
        write(output / f"{arm}.json", dict(result, arm=arm, case=case, seed=seed, day=day, country=country,
                                           neural_artifact=model_path if arm == "neural_hybrid" else None))
        print(case, seed, arm, result["U"], flush=True)
    write(output / "complete.json", {"branches": 3})


def worker(blocks, output):
    for block in blocks:
        name = block_name(block)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", block["case"], "--seed", str(block["seed"]), "--output", str(output / name)]
        with (output / f"{name}.log").open("w", encoding="utf-8") as handle:
            code = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT).returncode
        (output / f"{name}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Bound block {name} failed; see its log")
        print("Completed", name, "on CPU", block["cpu"], flush=True)


def batch(output):
    work = indexed()
    mem = staged.psutil.virtual_memory().available
    if len(work) != 30 or mem < 512 * 1024**2:
        raise ValueError("Need thirty registered blocks and at least 512 MiB available")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "blocks": work, "arms": ARMS, "seed_for_order": SEED, "seconds": 60, "expected_branches": 90,
        "memory_available_before_bytes": mem, "scope": "only registered exposed common parents",
    })
    start = perf_counter()
    groups = [[b for b in work if b["cpu"] == cpu] for cpu in (1, 3)]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(worker, group, output) for group in groups]
        for job in futures:
            job.result()
    count = sum(read(output / block_name(b) / "complete.json")["branches"] for b in work)
    if count != 90:
        raise ValueError("Incomplete matched bound online results")
    write(output / "complete.json", {"branches": count, "parents": len(work), "elapsed_s": perf_counter() - start})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case")
    parser.add_argument("--seed", type=int, default=72319)
    parser.add_argument("--smoke-seconds", type=float)
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    if opts.case:
        block = next(b for b in indexed() if b["case"] == opts.case and b["seed"] == opts.seed)
        run_block(block, opts.output, opts.smoke_seconds)
    elif opts.smoke_seconds is not None:
        parser.error("--smoke-seconds requires one registered block")
    else:
        batch(opts.output)


if __name__ == "__main__":
    main()
