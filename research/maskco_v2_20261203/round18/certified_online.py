"""Rank local relocations with a strict improvement certificate and fixed fallback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round16"))
from bound_online import (
    JitOptions, OriginalStateCandidates, PartitionCandidates, ROUND08, block_name, donor,
    evaluate_branch, frozen_model, indexed, local_split_value, np, read, score_moves, staged, write,
)
from state_search import prepare


ARMS = ("guard_neural", "guard_random", "old_neural", "bound_only")
GUARDS = ("guard_neural", "guard_random")
MODEL_ARMS = ("guard_neural", "old_neural")
ORDER_SEED = 72340
EPS = 1e-7


class CertifiedCandidates(OriginalStateCandidates):
    def __init__(self, task, routes, model, timing, rng, reference, events):
        super().__init__(task, routes, None, "distance", timing, rng)
        self.policy = "hybrid"
        if self.base != reference[0]:
            raise ValueError("Certificate must use the audited unedited order")
        if not self.moves:
            return

        start = perf_counter()
        bounds, _ = score_moves(task, routes, self.moves)
        ref_value = reference[1]["strict_U"]
        best_bound = float(np.max(bounds))
        positives = int(np.count_nonzero(bounds > ref_value + EPS))
        bound_seconds = perf_counter() - start
        timing["features_s"] += bound_seconds

        if positives:
            source = "bound"
            scores = bounds
        elif model is not None:
            source = "neural"
            start = perf_counter()
            matrix = prepare(task, self.base).score_moves(np.asarray(self.moves, dtype=np.intp))
            timing["features_s"] += perf_counter() - start
            start = perf_counter()
            scores = model.predict(matrix)
            timing["prediction_s"] += perf_counter() - start
        else:
            source = "random"
            scores = None

        start = perf_counter()
        self.ranks["neural"] = rng.permutation(len(self.moves)) if scores is None else np.argsort(-scores, kind="stable")
        self.cursors["neural"] = 0
        timing["ranking_s"] += perf_counter() - start
        events.append({
            "reference_U": ref_value,
            "reference_audit_error_U": reference[1]["audit_error_U"],
            "max_bound_U": best_bound if np.isfinite(best_bound) else None,
            "positive_certificates": positives,
            "available": len(self.moves),
            "secondary_priority": source,
            "bound_s": bound_seconds,
        })


def run_branch(task, common, arm, model, smoke):
    events = []
    selected_model = model if arm in MODEL_ARMS else None
    if arm in GUARDS:
        original_exact = staged.exact
        reference = None

        def observed_exact(task, order):
            nonlocal reference
            result = original_exact(task, order)
            reference = (order, result)
            return result

        def provider(task, routes, model, policy, timing, rng):
            return CertifiedCandidates(task, routes, model, timing, rng, reference, events)

        with patch.object(staged, "exact", observed_exact), patch.object(staged, "StateCandidates", provider):
            row = evaluate_branch(task, common, "hybrid", selected_model, smoke)
    else:
        candidates = PartitionCandidates if arm == "bound_only" else OriginalStateCandidates
        with patch.object(staged, "StateCandidates", candidates):
            row = evaluate_branch(task, common, "hybrid", selected_model, smoke)
    return dict(row, gate_events=events)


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
    start = perf_counter()
    jit = JitOptions(task)
    local_split_value(jit.nodes, jit.distances, jit.params, np.asarray([1, 2], dtype=np.int32))
    warm_seconds = perf_counter() - start
    del jit
    order = list(ARMS)
    np.random.default_rng(ORDER_SEED + block["index"]).shuffle(order)
    staged.SEED = seed
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        **block, "identity": task.identity(), "common": common, "day": day, "country": country,
        "order": order, "smoke": smoke, "local_jit_warmup_s": warm_seconds,
    })
    for arm in order:
        result = run_branch(task, common, arm, model, smoke)
        row = dict(result, arm=arm, case=case, seed=seed, day=day, country=country,
                   neural_artifact=model_path if arm in MODEL_ARMS else None)
        write(output / f"{arm}.json", row)
        print(case, seed, arm, result["U"], flush=True)
    write(output / "complete.json", {"branches": len(ARMS)})


def worker(blocks, output):
    for block in blocks:
        name = block_name(block)
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", block["case"], "--seed", str(block["seed"]), "--output", str(output / name)]
        with (output / f"{name}.log").open("w", encoding="utf-8") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{name}.exit").write_text(f"{status}\n", encoding="utf-8")
        if status:
            raise RuntimeError(f"Certified block {name} failed; see its log")
        print("Completed", name, "on CPU", block["cpu"], flush=True)


def batch(output):
    blocks = indexed()
    memory = staged.psutil.virtual_memory().available
    if len(blocks) != 30 or memory < 512 * 1024**2:
        raise ValueError("Need thirty registered blocks and 512 MiB available")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    expected = len(blocks) * len(ARMS)
    write(output / "plan.json", {
        "blocks": blocks, "arms": ARMS, "seed_for_order": ORDER_SEED, "seconds": 60,
        "expected_branches": expected, "memory_available_before_bytes": memory,
        "scope": "registered exposed common parents",
    })
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, [b for b in blocks if b["cpu"] == cpu], output) for cpu in (1, 3)]
        for job in jobs:
            job.result()
    branches = sum(read(output / block_name(b) / "complete.json")["branches"] for b in blocks)
    if branches != expected:
        raise ValueError("Incomplete matched certified online results")
    write(output / "complete.json", {"branches": branches, "parents": len(blocks), "elapsed_s": perf_counter() - start})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case")
    parser.add_argument("--seed", type=int, default=72319)
    parser.add_argument("--smoke-seconds", type=float)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case:
        block = next(b for b in indexed() if b["case"] == args.case and b["seed"] == args.seed)
        run_block(block, args.output, args.smoke_seconds)
    elif args.smoke_seconds is not None:
        parser.error("--smoke-seconds requires one registered block")
    else:
        batch(args.output)


if __name__ == "__main__":
    main()
