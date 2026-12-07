"""Run matched model arms sequentially on assigned logical CPUs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CASES = ("r101", "r112", "r211", "rc101", "rc108", "rc208")


def worker(cases, cpu, output, seconds, solver):
    for case in cases:
        folder = output / case
        command = [sys.executable, "-B", "-X", "utf8", str(HERE / f"{solver}.py"),
                   "--case", case, "--seconds", str(seconds), "--cpu", str(cpu), "--output", str(folder)]
        with (output / f"{case}.log").open("w", encoding="utf-8") as handle:
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT)
        (output / f"{case}.exit").write_text(str(result.returncode) + "\n")
        if result.returncode:
            raise RuntimeError(f"Online worker failed for {case}; inspect its log")
        print(f"Completed {case} on logical CPU {cpu}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--solver", choices=("online", "online_distance", "online_efficient"), default="online")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    arms = ["distance"] if args.solver == "online_distance" else ["distance", "learned_proxy", "learned", "neural"]
    plan = {"cases": CASES, "seeds": [72303], "seconds": args.seconds, "solver": args.solver,
            "arms": arms,
            "cpu_assignments": {"1": CASES[::2], "3": CASES[1::2]},
            "identity": "development comparison on six already exposed fold0 training cases",
            "proposal": "full-fleet directed route-block relocation, 8 distance + 8 sampled candidates",
            "exact_budget": "unedited Split plus four ranked candidates per epoch",
            "start": "archived P7 initial routes, shared within each case",
            "selection": "only strictly audited improvements completed within deadline",
            "model_training": "opposite original geometry only; no online model updates"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, CASES[::2], 1, args.output, args.seconds, args.solver),
                executor.submit(worker, CASES[1::2], 3, args.output, args.seconds, args.solver)]
        for job in jobs:
            job.result()
    (args.output / "complete.json").write_text(json.dumps({"completed_endpoints": len(CASES)*len(arms)}) + "\n")


if __name__ == "__main__":
    main()
