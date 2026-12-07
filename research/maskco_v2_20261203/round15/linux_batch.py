"""Run thirty fixed three-arm blocks on two registered Linux cores."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def worker(blocks, bundle, output):
    for block in blocks:
        key = f"{block['case']}_{block['seed']}"
        command = [sys.executable, "-B", str(bundle / "v1_v2_matched.py"), "--case", block["case"],
                   "--seed", str(block["seed"]), "--cpu", str(block["cpu"]), "--block-index", str(block["index"]),
                   "--output", str(output / key)]
        with (output / f"{key}.log").open("w", encoding="utf-8") as log:
            code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (output / f"{key}.exit").write_text(f"{code}\n", encoding="utf-8")
        if code:
            raise RuntimeError(f"Matched block failed: {key}; no retry")
        print("Completed", key, "cpu", block["cpu"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    expected = [(case, seed) for case in sorted(read(args.bundle / "development_inputs.json")["cases"])
                for seed in (72318, 72319, 72320)]
    if [(b["case"], b["seed"]) for b in plan["blocks"]] != expected or len(plan["cpus"]) != 2:
        raise ValueError("Expected fixed thirty development blocks on two cores")
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "plan.json", plan)
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = [executor.submit(worker, [b for b in plan["blocks"] if b["cpu"] == cpu],
                                args.bundle, args.output) for cpu in plan["cpus"]]
        for job in jobs:
            job.result()
    write(args.output / "complete.json", dict(status="COMPLETE", blocks=30, endpoints=90,
                                               elapsed_s=perf_counter() - started))


if __name__ == "__main__":
    main()
