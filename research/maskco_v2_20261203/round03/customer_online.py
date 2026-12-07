"""Timed same-pool customer relocation using held-day economic preference models."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

from customer_training import candidate_pool
from neighborhood_opportunity import DATA, FreightDevTask, development_entries, np, read_json
from neural_preference import PreferenceModel
from incremental_split import split
from vector_features import prepare_features
import online
import psutil

HERE = Path(__file__).resolve().parent
ARMS = ("distance", "neural_uniform", "neural_gap", "all")
PILOT_DAYS = ("BE_FR_2_F", "BE_MO_2_F", "NL_FR_2_F", "NL_MO_2_F")


def pool(task, routes, rng):
    base, orders, _ = candidate_pool(task, routes, rng)
    return base, tuple(orders)


def ranking(model, task, base, candidates, arm):
    if arm in ("distance", "all"):
        return np.arange(len(candidates))
    scored = prepare_features(task, base).score_many(candidates)
    matrix = np.asarray([(d, e, *f) for d, e, f in scored])
    return np.argsort(-model.predict(matrix), kind="stable")


def run_case(case, output, seconds, cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    online.pool, online.exact_split, online.ranked = pool, split, ranking
    entry = development_entries()[case]
    day = entry["source_delivery_day"]
    task = FreightDevTask(case)
    admitted = read_json(DATA / "admission_dev01.json")["cases"][case]
    initial = tuple(map(tuple, admitted["initial_routes"]))
    models = {arm: PreferenceModel.load(HERE / "customer_rankers01" / day / f"{recipe}.npz")
              for arm, recipe in (("neural_uniform", "raw_uniform"), ("neural_gap", "raw_gap"))}
    arms = list(ARMS)
    np.random.default_rng(72318 + sorted(development_entries()).index(case)).shuffle(arms)
    for arm in arms:
        online.EXACT_BUDGET = 32 if arm == "all" else 4
        row = online.solve(task, initial, models.get(arm), arm, 72318, seconds)
        row.update(country=entry["country"], source_delivery_day=day,
                   pool_size=32, exact_budget=online.EXACT_BUDGET,
                   role="four-day development pilot; per-day excluded training")
        (output / f"{arm}.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
        print(case, arm, row["U"], row["exact_calls"], flush=True)


def worker(cases, output, seconds, cpu):
    for case in cases:
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--case", case, "--seconds", str(seconds), "--cpu", str(cpu), "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{case}.exit").write_text(str(status) + "\n")
        if status:
            raise RuntimeError(f"Customer search failed for {case}; inspect its log")
        print("Completed", case, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(development_entries()))
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--cpu", type=int, default=7)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case:
        run_case(args.case, args.output, args.seconds, args.cpu)
        return
    args.output.mkdir(parents=True, exist_ok=False)
    cases = sorted(case for case, entry in development_entries().items() if entry["source_delivery_day"] in PILOT_DAYS)
    plan = {"cases": cases, "days": PILOT_DAYS, "arms": ARMS, "seconds": args.seconds, "seed": 72318,
            "cpu_assignments": {"1": cases[::2], "3": cases[1::2]},
            "role": "first two lexicographic days per country, technical development pilot",
            "neighborhood": "cross-route single-customer relocation; 16 nearest plus16 random",
            "budgets": "4 ranked evaluations; full-pool control32; both include unedited Split",
            "model": "fixed224parameter shared utility trained without its held-out day; raw features",
            "initialization": "registered common nearest-neighbour routes, before search clock"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, cases[::2], args.output, args.seconds, 1),
                executor.submit(worker, cases[1::2], args.output, args.seconds, 3)]
        for job in jobs:
            job.result()
    (args.output / "complete.json").write_text(json.dumps({"endpoints": len(cases)*len(ARMS)}) + "\n")


if __name__ == "__main__":
    main()
