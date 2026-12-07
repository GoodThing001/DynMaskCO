"""Measure operator-choice headroom on archived, route-identical continuation pairs."""

import argparse
import json
from pathlib import Path
from statistics import fmean
from time import perf_counter

import psutil


ROOT = Path(__file__).resolve().parent.parent
EPS = 1e-6
DEADLINE = 4.0
FIRST_DEADLINE = 2.0
ARMS = ("always_pair", "always_cycle", "size_rule", "early_return_rule")
SOURCES = (
    ("XTW", 500, "round67", "round53", 3),
    ("VRPPDL", 200, "round72", "round71", 10),
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, report):
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def checked_events(phase, anchor, close):
    u = anchor["U"]
    accepted_at = anchor["global_elapsed_s"]
    for state in phase["history"]:
        at, value = state["global_elapsed_s"], state["U"]
        if at < accepted_at - EPS or at > close + EPS or value < u + EPS:
            raise ValueError("Archived accepted trajectory fails the declared clock or strict improvement")
        accepted_at, u = at, value


def first_parent(origin, arm):
    phase = arm["first"]
    returned = phase["finish_s"]
    checked_events(phase, origin, min(FIRST_DEADLINE, returned))
    return phase["history"][-1] if phase["history"] else origin


def matched_route(left, right):
    return left["routes"] == right["routes"] and abs(left["U"] - right["U"]) <= EPS


def continuation(arm, first, horizon):
    returned = arm["first"]["finish_s"]
    phase = arm["second"]
    if phase is None or phase["finish_s"] + EPS < returned:
        raise ValueError("Missing or nonchronological archived continuation")
    checked_events(phase, dict(first, global_elapsed_s=returned), min(DEADLINE, phase["finish_s"]))
    end = phase["history"][-1] if phase["history"] else first
    if not matched_route(arm["best"], end):
        raise ValueError("Saved terminal differs from its accepted trajectory")
    return max(
        [0.0, *(state["U"] - first["U"] for state in phase["history"]
                 if state["global_elapsed_s"] - returned <= horizon + EPS)]
    )


def shared_origin(source, label, size):
    if source == "round53":
        return read(ROOT / source / "actual01" / f"{label}_N{size}" / "alns45_bound_tail.json")["single_terminal"]
    return read(ROOT / source / "paired01" / f"{label.removesuffix('p100')}p{size}.json")["parent"]


def diagnose():
    output = []
    for source, size, paired, origin, count in SOURCES:
        root = ROOT / paired / "paired01"
        summary = read(root / "summary.json")
        if summary["status"] != "COMPLETE" or summary["endpoints"] != 3 * count:
            raise ValueError(f"Incomplete paired archive: {root}")
        paths = sorted(root.glob("xtw_*.json" if size == 500 else "vrppdl_*.json"))
        if len(paths) != count:
            raise ValueError(f"Unexpected scope: {root}")
        for path in paths:
            recorded = read(path)
            case = recorded["case"]
            arms = recorded["arms"]
            origin_state = shared_origin(origin, case, size)
            u0 = origin_state["U"]
            common = dict(origin_state, global_elapsed_s=0.0)
            pair, cycle = arms["pair2_pair"], arms["pair2_cycle"]
            pair_first, cycle_first = first_parent(common, pair), first_parent(common, cycle)
            for branch in (pair, cycle):
                if abs(branch["gain_U"] - (branch["best"]["U"] - u0)) > EPS:
                    raise ValueError("Saved full-branch gain disagrees with common starting value")
            pair_t, cycle_t = (state["first"]["finish_s"] for state in (pair, cycle))
            row = dict(
                source=source, size=size, case=case, audit_trajectory_file=str(path.relative_to(ROOT)),
                pair_return_s=pair_t, cycle_return_s=cycle_t, prefix_values_U=[pair_first["U"], cycle_first["U"]],
                prefix_route_identity=pair_first["routes"] == cycle_first["routes"],
                same_cut_state=matched_route(pair_first, cycle_first),
                raw_final_cycle_minus_pair_U=cycle["best"]["U"] - pair["best"]["U"],
            )
            if row["same_cut_state"]:
                horizon = max(0.0, DEADLINE - max(pair_t, cycle_t))
                a, b = continuation(pair, pair_first, horizon), continuation(cycle, cycle_first, horizon)
                choice = a if size == 200 else b
                early = max(pair_t, cycle_t) <= FIRST_DEADLINE - 0.05
                row.update(
                    remaining_s=horizon, cycle_minus_pair_U=b - a,
                    strongest_possible_U=max(a, b), always_pair=a, always_cycle=b, size_rule=choice,
                    early_return_rule=b if early else a, early=early,
                    headroom_over_size_U=max(a, b) - choice,
                )
            output.append(row)
    return output


def contrast(rows):
    checked = [row for row in rows if row["same_cut_state"]]
    n = len(checked)
    out = dict(archived_mothers=len(rows), matched_mothers=n, unmatched_mothers=len(rows) - n)
    if n == 0:
        return out
    means = {arm: fmean(row[arm] for row in checked) for arm in ARMS}
    oracle = fmean(row["strongest_possible_U"] for row in checked)
    margin = fmean(row["headroom_over_size_U"] for row in checked)
    deltas = [row["cycle_minus_pair_U"] for row in checked]
    return dict(
        **out,
        mean_U=means, oracle_U=oracle, oracle_over_strongest_rule_U=oracle - max(means.values()),
        oracle_over_size_rule_U=margin,
        can_improve_size_rule=sum(row["headroom_over_size_U"] > EPS for row in checked),
        both_no_gain=sum(row["strongest_possible_U"] <= EPS for row in checked),
        cycle_wins=sum(delta > EPS for delta in deltas), pair_wins=sum(delta < -EPS for delta in deltas),
        ties=sum(abs(delta) <= EPS for delta in deltas),
        mean_common_remaining_s=fmean(row["remaining_s"] for row in checked),
        min_common_remaining_s=min(row["remaining_s"] for row in checked),
        mean_raw_cycle_minus_pair_U=fmean(row["raw_final_cycle_minus_pair_U"] for row in checked),
    )


def audit_round68_contract():
    root = ROOT / "round68" / "actual01"
    if read(root / "complete.json")["endpoints"] != 18:
        raise ValueError("Round68 full-budget archive is incomplete")
    rows = []
    for path in sorted(root.glob("xtw_*")):
        if not path.is_dir():
            continue
        pair, cycle = (read(path / f"{arm}.json") for arm in ("pair", "cycle"))
        if (pair["case"], pair["seed"]) != (cycle["case"], cycle["seed"]):
            raise ValueError("Unpaired full-budget archive")
        rows.append(dict(
            case=pair["case"], seed=pair["seed"],
            same_alns_handoff=matched_route(pair["handoff"], cycle["handoff"]),
            same_single_handoff=matched_route(pair["single_terminal"], cycle["single_terminal"]),
        ))
    if len(rows) != 9:
        raise ValueError("Unexpected full-budget archive")
    return dict(
        pairs=len(rows), same_alns=sum(row["same_alns_handoff"] for row in rows),
        same_single=sum(row["same_single_handoff"] for row in rows), matched_switch_labels=0,
        rows=rows,
    )


def run(output, cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    rows = diagnose()
    by_source = {source: contrast([row for row in rows if row["source"] == source]) for source, *_ in SOURCES}
    all_rows = contrast(rows)
    alternative_clock = audit_round68_contract()
    sources_per_size = {size: {r["source"] for r in rows if r["same_cut_state"] and r["size"] == size}
                        for _, size, *_ in SOURCES}
    sizes_per_source = {source: {r["size"] for r in rows if r["same_cut_state"] and r["source"] == source}
                        for source, *_ in SOURCES}
    gate = dict(
        matched_support=all(x["matched_mothers"] >= 5 for x in by_source.values()),
        improvement_support=all(x.get("can_improve_size_rule", 0) >= 2 for x in by_source.values()),
        oracle_room=all_rows.get("oracle_over_strongest_rule_U", 0) >= 0.2 - EPS,
        size_source_separable=any(len(xs) >= 2 for xs in sources_per_size.values())
                              and any(len(xs) >= 2 for xs in sizes_per_source.values()),
    )
    result = dict(
        status="COMPLETE", cpu=cpu, train_eligible=all(gate.values()), gate=gate, all=all_rows,
        by_source=by_source, full_budget_contract=alternative_clock, rows=rows, wall_s=perf_counter() - start,
    )
    write(output / "summary.json", result)
    print(json.dumps({k: result[k] for k in ("train_eligible", "gate", "all", "by_source", "wall_s")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output, args.cpu)
