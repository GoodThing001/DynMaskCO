"""Recompute native-prefix endpoints and validate their common acceptance clocks."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

ARMS = ("v1_native60", "v1_native45_bound", "v1_native_D60", "v1_native_D45_bound")
CASES = ("vrppdl_be_fr_2_f_p100", "vrppdl_be_mo_2_f_p100", "vrppdl_nl_fr_2_f_p100", "vrppdl_nl_mo_2_f_p100")
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit_block(folder, factory, inputs, seconds, cpu):
    plan = read(folder / "plan.json")
    case = plan["case"]
    source = inputs["cases"][case]
    if plan["seed"] != 72319 or plan["seconds"] != seconds or plan["cpu"] != [cpu] or (
        plan["initial_routes"] != source["initial_routes"] or plan["identity"] != source["identity"]
        or set(plan["order"]) != set(ARMS) or read(folder / "complete.json")["endpoints"] != 4
    ):
        raise ValueError("Pilot case, seed, CPU, duration, source identity or common initial differs")
    values = {}
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        task = factory(case)
        native, handoff, refinement = row["native"], row["handoff"], row["refinement"]
        allowance = seconds * .5 if seconds == 4 else 45.0
        allowance = allowance if arm.endswith("_bound") else seconds
        if row["arm"] != arm or row["case"] != case or row["seed"] != 72319 or row["cpu"] != [cpu] or (
            row["seconds"] != seconds or row["native_requested_s"] != allowance
            or row["initial_routes"] != source["initial_routes"]
            or abs(row["initial_U"] - source["initial_audit"]["net_benefit_U"]) > EPS
            or not 0 <= handoff["global_elapsed_s"] <= row["selected_s"] <= seconds
            or abs(native["U"] - handoff["U"]) > EPS or native["routes"] != handoff["routes"]
            or native["selected_s"] != handoff["global_elapsed_s"] or native["selected_s"] > allowance
            or row["native_returned_global_s"] < native["selected_s"]
            or native["status"] != "AUDITED" or not native["endpoint"]["independently_audited"]
            or ("_D" in arm and native["forwards"] != 0)
        ):
            raise ValueError("Pilot native phase, model identity, returned time or strict acceptance differs")
        if abs(row["global_deadline_perf_counter"] - row["clock_start_perf_counter"] - seconds) > EPS or (
            abs(row["native_deadline_perf_counter"] - row["clock_start_perf_counter"] - allowance) > EPS
        ):
            raise ValueError("Pilot phases did not share the original native clock")
        handoff_audit = task.evaluate(tuple(map(tuple, handoff["routes"])), audit=True)
        final = task.evaluate(tuple(map(tuple, row["routes"])), audit=True)
        if abs(handoff_audit["net_benefit_U"] - handoff["U"]) > EPS or abs(final["net_benefit_U"] - row["U"]) > EPS:
            raise ValueError("Fresh independent handoff or terminal audit differs")
        if refinement is not None:
            if refinement["started_global_s"] < row["native_returned_global_s"]:
                raise ValueError("Refinement omitted native return and closing time")
            previous_U, previous_time = handoff["U"], handoff["global_elapsed_s"]
            for event in refinement["history"]:
                if event["U"] <= previous_U + 1e-7 or not previous_time <= event["global_elapsed_s"] <= seconds:
                    raise ValueError("Refinement accepted late or non-improving history")
                checked = task.evaluate(tuple(map(tuple, event["routes"])), audit=True)
                if abs(checked["net_benefit_U"] - event["U"]) > EPS:
                    raise ValueError("Accepted refinement route audit differs")
                previous_U, previous_time = event["U"], event["global_elapsed_s"]
            if abs(previous_U - row["U"]) > EPS or previous_time != row["selected_s"]:
                raise ValueError("Terminal route value is inconsistent with accepted history")
        values[arm] = dict(U=row["U"], native_U=handoff["U"], refinement_gain_U=row["U"] - handoff["U"],
                           selected_s=row["selected_s"], native_returned_s=row["native_returned_global_s"],
                           forwards=native["forwards"], split_orders=native["split_orders"])
    return dict(case=case, cpu=cpu, values=values,
                neural_refine_minus_native_U=values[ARMS[1]]["U"] - values[ARMS[0]]["U"],
                distance_refine_minus_native_U=values[ARMS[3]]["U"] - values[ARMS[2]]["U"],
                native_neural_minus_distance_U=values[ARMS[0]]["U"] - values[ARMS[2]]["U"],
                refined_neural_minus_distance_U=values[ARMS[1]]["U"] - values[ARMS[3]]["U"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new audit output")
    sys.path[:0] = [str(args.bundle), "/home/hzeng/project/MASKCO-Main/_maskco_cross_dataset_20261119"]
    import compare as study
    sys.path.insert(0, str(study.REPEAT / study.EXT / "scripts/static_profit"))
    import profit_core as core
    core._v2_export_base = core.ProfitTask
    access, core, _, _ = study.setup("SLOT")
    from exported_task import install
    inputs = read(args.bundle / "development_inputs.json")
    factory = install(core, access, inputs)
    if args.smoke:
        row = read(args.input / "plan.json")
        blocks = [dict(case=row["case"], cpu=row["cpu"][0])]
        seconds = 4.0
    else:
        plan = read(args.input / "plan.json")
        blocks = plan["blocks"]
        if tuple(row["case"] for row in blocks) != CASES or read(args.input / "complete.json")["endpoints"] != 16:
            raise ValueError("Expected the complete four-day sixteen-endpoint pilot")
        seconds = 60.0
    scope = access.Scope("native-economic-pilot-independent", frozenset((0, "development", row["case"]) for row in blocks),
                         frozenset({"initialize", "search"}))
    with access.restricted_scope(scope):
        rows = [audit_block(args.input if args.smoke else args.input / row["case"], factory, inputs, seconds, row["cpu"])
                for row in blocks]
    contrasts = {metric: fmean(row[metric] for row in rows) for metric in (
        "neural_refine_minus_native_U", "distance_refine_minus_native_U", "native_neural_minus_distance_U",
        "refined_neural_minus_distance_U")}
    result = dict(status="PASS", independently_audited_endpoints=4 * len(rows), seconds=seconds,
                  scope="four preselected known development days, seed72319", contrasts_mean_U=contrasts, cases=rows)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(contrasts)


if __name__ == "__main__":
    main()
