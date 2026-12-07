"""Run four matched cached-frontier policies on the four registered development days."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

from state_search import PILOT_DAYS, POLICIES, SEED, development_entries

HERE = Path(__file__).resolve().parent


def worker(cases, output, cpu):
    for case in cases:
        command = [sys.executable, "-B", "-X", "utf8", str(HERE / "state_search.py"),
                   "--case", case, "--seconds", "60", "--cpu", str(cpu), "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{case}.exit").write_text(str(status) + "\n")
        if status:
            raise RuntimeError(f"State-frontier search failed for {case}")
        print("Completed", case, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = sorted(c for c, entry in development_entries().items() if entry["source_delivery_day"] in PILOT_DAYS)
    plan = {"cases": cases, "policies": POLICIES, "seconds": 60, "seed": SEED,
            "cpu_assignments": {"1": cases[::2], "3": cases[1::2]},
            "role": "four-day development pilot, same initial states and per-day excluded models",
            "budget": "16 exact candidate evaluations per block, once per unchanged state, all overhead inside clock",
            "model": "customer raw_gap shared224parameter utility, fixed300Adam epochs",
            "reference": "common non-learning frontier, distance and distance_random policies"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, cases[::2], args.output, 1),
                executor.submit(worker, cases[1::2], args.output, 3)]
        for job in jobs:
            job.result()
    (args.output / "complete.json").write_text(json.dumps({"endpoints": len(cases)*len(POLICIES)}) + "\n")


if __name__ == "__main__":
    main()
