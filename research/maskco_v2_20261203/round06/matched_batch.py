"""Run the preregistered same-core ALNS and staged search comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
SEEDS = (72318, 72319, 72320)
ARMS = ("alns", "distance_random", "hybrid")
CPU = (1, 3)
SECONDS = 60.0
FIRST = 45.0


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def cases():
    manifest = read(DATA / "vrppdl_manifest.json")
    selected = {entry["case"]: entry for entry in manifest["cases"] if entry["role"] == "development"}
    if len(selected) != 10:
        raise ValueError("Expected the ten registered development cases")
    return selected


def block_case(case, seed, cpu, seconds, first, output):
    import psutil
    psutil.Process().cpu_affinity([cpu])
    sys.path.insert(0, str(HERE.parent / "round04"))
    import staged

    entries = staged.development_entries()
    entry = entries[case]
    staged.PILOT_DAYS = tuple(val["source_delivery_day"] for val in entries.values())
    staged.SEED = seed
    references = read(DATA / "admission_dev01.json")
    admitted = references["cases"][case]
    initial = tuple(map(tuple, admitted["initial_routes"]))
    alns_first = bool(staged.np.random.default_rng(seed + sorted(entries).index(case)).integers(2))
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "case": case, "country": entry["country"], "day": entry["source_delivery_day"],
        "geometry": admitted["case_identity"]["geometry_sha256"], "seed": seed, "cpu": cpu,
        "seconds": seconds, "first_seconds": first, "alns_before_staged_arms": alns_first,
        "initial_U": admitted["initial_audit"]["net_benefit_U"],
    })

    def baseline():
        row = staged.jit_alns.solve(case, initial, seconds, seed)
        if abs(row["initial_U"] - admitted["initial_audit"]["net_benefit_U"]) > 1e-7:
            raise ValueError("Full-time ALNS started from a different objective")
        row.update(day=entry["source_delivery_day"], country=entry["country"], seconds=seconds)
        write(output / "alns.json", row)
        print(case, seed, "alns", row["U"], flush=True)

    if alns_first:
        baseline()
    staged.run_case(case, output / "staged", cpu=cpu, seconds=seconds, first_seconds=first)
    if not alns_first:
        baseline()
    if not all(path.is_file() for path in (output / "alns.json", *(output / "staged" / f"{arm}.json" for arm in ARMS[1:]))):
        raise ValueError("Missing a staged or standalone endpoint")
    write(output / "complete.json", {"endpoints": len(ARMS)})


def worker(blocks, parent):
    for block in blocks:
        case, seed, cpu = (block[key] for key in ("case", "seed", "cpu"))
        name = f"{case}_{seed}"
        command = [
            sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
            "--case", case, "--seed", str(seed), "--cpu", str(cpu), "--output", str(parent / name),
        ]
        with (parent / f"{name}.log").open("w", encoding="utf-8") as handle:
            status = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT).returncode
        (parent / f"{name}.exit").write_text(f"{status}\n", encoding="utf-8")
        if status:
            raise RuntimeError(f"Matched block {name} failed; inspect its log")
        print("Completed", name, "on CPU", cpu, flush=True)


def batch(output):
    entries = cases()
    workers = {
        cpu: [dict(case=case, seed=seed, cpu=cpu) for case in sorted(entries)[index::len(CPU)] for seed in SEEDS]
        for index, cpu in enumerate(CPU)
    }
    blocks = [block for assigned in workers.values() for block in assigned]
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    write(output / "plan.json", {
        "scope": "exposed VRPPDL development days only", "cases": sorted(entries),
        "seconds": SECONDS, "first_seconds": FIRST,
        "seeds": SEEDS, "arms": ARMS, "blocks": blocks,
        "planned_endpoints": len(blocks) * len(ARMS), "confirmation_days_used": 0,
    })
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=len(CPU)) as pool:
        futures = [pool.submit(worker, assigned, output) for assigned in workers.values()]
        for future in futures:
            future.result()
    count = sum(read(output / f"{b['case']}_{b['seed']}" / "complete.json")["endpoints"] for b in blocks)
    if count != 90:
        raise ValueError("Matched development comparison requires all 90 endpoints")
    write(output / "complete.json", {"blocks": len(blocks), "endpoints": count,
                                     "elapsed_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(cases()))
    parser.add_argument("--seed", type=int, choices=SEEDS, default=SEEDS[0])
    parser.add_argument("--cpu", type=int, default=5)
    parser.add_argument("--seconds", type=float, default=SECONDS)
    parser.add_argument("--first-seconds", type=float, default=FIRST)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.case is not None:
        block_case(args.case, args.seed, args.cpu, args.seconds, args.first_seconds, args.output)
    else:
        if (args.seconds, args.first_seconds) != (SECONDS, FIRST):
            parser.error("adjustable timings require a single-case functional invocation")
        batch(args.output)


if __name__ == "__main__":
    main()
