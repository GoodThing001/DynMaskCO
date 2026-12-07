"""Measure complete-pool exact evaluation against the learned shortlist solvers."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CASES = ("r101", "r112", "r211", "rc101", "rc108", "rc208")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    plan = {"cases": CASES, "arms": ["distance"], "seconds": 60, "seeds": [72303],
            "cpu_assignments": {"7": CASES}, "evaluation_budget": "base plus all16 proposals",
            "role": "development full-pool control, separate batch with same initial routes and efficient kernel",
            "r101_prior_endpoint": "round02/allpool_r101_01/distance.json"}
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    for case in CASES:
        if case == "r101":
            folder = args.output / case
            folder.mkdir()
            shutil.copyfile(HERE / "allpool_r101_01/distance.json", folder / "distance.json")
        else:
            command = [sys.executable, "-B", "-X", "utf8", str(HERE / "online_all.py"),
                       "--case", case, "--cpu", "7", "--seconds", "60", "--output", str(args.output / case)]
            with (args.output / f"{case}.log").open("w", encoding="utf-8") as handle:
                result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT)
            (args.output / f"{case}.exit").write_text(str(result.returncode) + "\n")
            if result.returncode:
                raise RuntimeError(f"Full-pool control failed for {case}")
        print("Completed", case, flush=True)
    (args.output / "complete.json").write_text(json.dumps({"completed_endpoints": len(CASES)}) + "\n")


if __name__ == "__main__":
    main()
