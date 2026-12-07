"""Run the registered 45/60-second staged development comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

from staged import ARMS, PILOT_DAYS, SEED, development_entries

HERE = Path(__file__).resolve().parent


def worker(cases, output, cpu):
    for case in cases:
        command = [sys.executable, "-B", "-X", "utf8", str(HERE / "staged.py"),
                   "--case", case, "--cpu", str(cpu), "--seconds", "60", "--first-seconds", "45",
                   "--output", str(output / case)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as handle:
            status = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT).returncode
        (output / f"{case}.exit").write_text(str(status) + "\n")
        if status:
            raise RuntimeError(f"Staged development search failed for {case}")
        print("Completed", case, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = sorted(case for case, entry in development_entries().items() if entry["source_delivery_day"] in PILOT_DAYS)
    plan = {"cases": cases, "arms": ARMS, "seed": SEED, "seconds": 60, "first_seconds": 45,
            "cpu_assignments": {"1": cases[::2], "3": cases[1::2]},
            "role": "four-day development comparison, same common starts and held-day neural models",
            "clock": "single absolute60second cutoff includes both phases, handoff audits and all search",
            "control": "same45second ALNS recipe plus distance_random refinement; separate full60second ALNS",
            "baseline": "../round03/jit_alns_online01"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, cases[::2], args.output, 1),
                executor.submit(worker, cases[1::2], args.output, 3)]
        for job in jobs:
            job.result()
    (args.output / "complete.json").write_text(json.dumps({"endpoints": len(cases)*len(ARMS)}) + "\n")


if __name__ == "__main__":
    main()
