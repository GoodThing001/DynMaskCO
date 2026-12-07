"""Run the JIT full-objective ALNS control on the four-day state-search pilot panel."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from jit_alns import COOLING, METHOD, REMOVE_COUNT, FreightDevTask, solve

import numba
import psutil


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PILOT = HERE / "state_online01/plan.json"
ADMISSION = HERE.parent / "data/admission_dev01.json"
PINS = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/SOURCE_PINS.json"
CPU = 7
TOLERANCE_U = 1e-7


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2, allow_nan=False) + "\n", encoding="utf8")


def verify(case, row, admitted, seconds):
    task = FreightDevTask(case)
    if task.identity() != row["task"] or task.identity() != admitted["case_identity"]:
        raise ValueError("Development case and canonical evaluator identity differ")
    initial = task.evaluate(row["initial_routes"], audit=True)
    final = task.evaluate(row["routes"], audit=True)
    if abs(initial["net_benefit_U"] - row["initial_U"]) > TOLERANCE_U or (
        abs(initial["net_benefit_U"] - admitted["initial_audit"]["net_benefit_U"]) > TOLERANCE_U
    ) or abs(final["net_benefit_U"] - row["U"]) > TOLERANCE_U:
        raise ValueError("Fresh strict initial or final audit objective differs")
    events = row["history"]
    times = [entry["elapsed_s"] for entry in events]
    values = [entry["score"]["net_benefit_U"] for entry in events]
    if row["cpu_affinity"] != [CPU] or row["selected_s"] != times[-1] or (
        times != sorted(times) or not all(0 <= value <= seconds for value in times)
    ) or any(right <= left + TOLERANCE_U for left, right in zip(values, values[1:])):
        raise ValueError("Paired endpoint affinity, clock or monotone incumbent evidence differs")
    if events[-1]["routes"] != row["routes"] or abs(values[-1] - row["U"]) > TOLERANCE_U:
        raise ValueError("Reported endpoint differs from the last in-budget incumbent")
    return {"initial": initial, "final": final, "checked_incumbent_events": len(events)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    process = psutil.Process()
    affinity_before = process.cpu_affinity()
    process.cpu_affinity([CPU])
    pilot = read(PILOT)
    admission = read(ADMISSION)
    seconds, seed, cases = pilot["seconds"], pilot["seed"], pilot["cases"]
    if seconds != 60 or seed != 72318 or len(cases) != 4 or any(
        admission["cases"][case]["status"] != "PASS" for case in cases
    ):
        raise ValueError("JIT classical comparison requires the registered four-day state-search plan")
    source = next(row for row in read(PINS) if row["name"] == "ALNS")
    args.output.mkdir(parents=True, exist_ok=False)
    plan = {
        "role": "development pilot classical comparison; sequential CPU7 control",
        "method": METHOD, "cooling": COOLING, "remove_count": REMOVE_COUNT, "numba_version": numba.__version__,
        "source_pin": source, "pilot": PILOT.relative_to(ROOT).as_posix(),
        "admission": ADMISSION.relative_to(ROOT).as_posix(),
        "seed": seed, "cases": cases, "seconds_per_case": seconds,
        "process_affinity_before": affinity_before, "process_affinity": process.cpu_affinity(),
        "timing": "Pinned library loading and JIT warmup are measured in setup. "
                   "The outer search clock retains only independently audited in-budget incumbents.",
    }
    write(args.output / "plan.json", plan)
    started = perf_counter()
    completions = {}
    for case in cases:
        admitted = admission["cases"][case]
        initial = tuple(tuple(route) for route in admitted["initial_routes"])
        row = solve(case, initial, seconds, seed)
        row["fresh_audit"] = verify(case, row, admitted, seconds)
        write(args.output / f"{case}.json", row)
        completions[case] = {key: row[key] for key in ("U", "initial_U", "setup_s", "cpu_s", "iterations",
                                                        "selected_s", "jit_insertion_calls", "jit_route_requests")}
        print(f"{case}: U={row['U']:.6f}; selected={row['selected_s']:.6f} s", flush=True)
    summary = {"status": "COMPLETE", "endpoints": completions, "checked_fresh": len(completions),
               "elapsed_s": perf_counter() - started}
    write(args.output / "summary.json", summary)


if __name__ == "__main__":
    main()
