"""Compare frozen leave-one-day-out models in strict timed development search."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

import online
import online_efficient
from neural_preference import PreferenceModel
from rank_normalized_replay import rank_design

import joblib
import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "data"))
from admission_dev import FreightDevTask, development_entries

ARMS = ("distance", "learned", "neural", "neural_rank")


class RankModel:
    def __init__(self, model):
        self.model = model

    def predict(self, X):
        return self.model.predict(rank_design(X))


def ranking(model, task, base, candidates, arm):
    feature_arm = "neural" if arm == "neural_rank" else arm
    return online_efficient.ranked(model, task, base, candidates, feature_arm)


def run_day(case, output, seconds, cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    online.pool = online_efficient.pool
    online.exact_split = online_efficient.split
    online.ranked = ranking
    entry = development_entries()[case]
    models_path = HERE / "multigeometry01" / entry["source_delivery_day"]
    task = FreightDevTask(case)
    admitted = json.loads((HERE.parent / "data/admission_dev01.json").read_text())["cases"][case]
    if admitted["status"] != "PASS":
        raise ValueError("Development day did not pass registered strict admission")
    initial = tuple(tuple(route) for route in admitted["initial_routes"])
    models = {"learned": joblib.load(models_path / "mixed_tree_full.joblib"),
              "neural": PreferenceModel.load(models_path / "mixed_neural_full.npz"),
              "neural_rank": RankModel(PreferenceModel.load(HERE / "rank_normalized01/old_rank_full.npz"))}
    arms = list(ARMS)
    index = sorted(development_entries()).index(case)
    np.random.default_rng(72316 + index).shuffle(arms)
    for arm in arms:
        row = online.solve(task, initial, models.get(arm), arm, 72316, seconds)
        row.update(source_delivery_day=entry["source_delivery_day"], country=entry["country"],
                   model_directory=("rank_normalized01/old_rank_full.npz" if arm == "neural_rank"
                                    else str(models_path.relative_to(HERE))),
                   role="leave-one-development-day-out online evaluation")
        (output / f"{arm}.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
        print(case, arm, row["U"], row["exact_calls"], flush=True)


def worker(cases, output, seconds, cpu):
    for case in cases:
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", case, "--seconds", str(seconds), "--cpu", str(cpu),
                   "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        (output / f"{case}.exit").write_text(str(result.returncode) + "\n")
        if result.returncode:
            raise RuntimeError(f"Freight online endpoint failed for {case}; inspect its log")
        print("Completed", case, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(development_entries()))
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case:
        run_day(args.case, args.output, args.seconds, args.cpu)
        return
    args.output.mkdir(parents=True, exist_ok=False)
    cases = sorted(development_entries())
    plan = {"cases": cases, "arms": ARMS, "seconds": args.seconds, "seed": 72316,
            "role": "ten registered development days; per-day held-out models, already used for offline comparison",
            "models": "neural/tree use half old source and half other nine development days; rank neural uses only old source; fixed 300-epoch recipe",
            "cpu_assignments": {"1": cases[::2], "3": cases[1::2]},
            "comparison": "same efficient pool/Split, shared initial routes, randomized arm order",
            "initialization": "registered nearest-neighbour initialization outside search budget",
            "budget": "model-ready search including feature extraction and independent offer audit, seconds as registered"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(worker, cases[::2], args.output, args.seconds, 1),
                   executor.submit(worker, cases[1::2], args.output, args.seconds, 3)]
        for future in futures:
            future.result()
    (args.output / "complete.json").write_text(json.dumps({"endpoints":len(cases)*len(ARMS)}) + "\n")


if __name__ == "__main__":
    main()
