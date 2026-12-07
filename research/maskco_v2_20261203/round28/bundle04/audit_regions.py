"""Rebuild selected spatial pools and independently audit full native endpoints."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys

CASES = ("vrppdl_be_fr_2_f_p100", "vrppdl_be_mo_2_f_p100", "vrppdl_nl_fr_2_f_p100", "vrppdl_nl_mo_2_f_p100")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit(folder, factory, inputs, seconds, cpu):
    from region_search import POLICIES, RegionSelector
    plan = read(folder / "plan.json")
    case = plan["case"]
    if plan["seconds"] != seconds or plan["cpu"] != [cpu] or plan["seed"] != 72319 or set(plan["policies"]) != set(POLICIES):
        raise ValueError("Expected four preselected rule policies on one registered case and clock")
    task = factory(case)
    if plan["initial_routes"] != inputs["cases"][case]["initial_routes"] or task.identity() != plan["identity"]:
        raise ValueError("Original case identity or common initial changed")
    result = {}
    checks = 0
    for policy in POLICIES:
        row = read(folder / f"{policy}.json")
        task = factory(case)
        if row["policy"] != policy or row["case"] != case or row["seed"] != 72319 or row["method"] != "ORDER_SPLIT" or (
            row["cpu"] != [cpu] or row["seconds"] != seconds or row["selected_s"] > seconds
            or abs(row["global_deadline_perf_counter"] - row["clock_start_perf_counter"] - seconds) > 1e-6
            or row["initial_routes"] != plan["initial_routes"] or row["forwards"] < 1
            or not row["native_loop_invariant"]["original_statements_unchanged"]
        ):
            raise ValueError("Native clock, parameter identity or original loop changed")
        independent = task.evaluate(row["routes"], audit=True)
        if abs(independent["net_benefit_U"] - row["U"]) > 1e-6:
            raise ValueError("Fresh strict terminal audit differs")
        history = row["accepted_history"]
        if not history or history[-1]["routes"] != row["routes"] or history[-1]["elapsed_s"] != row["selected_s"]:
            raise ValueError("Selected native incumbent differs from its acceptance history")
        last = None
        for event in history:
            if not 0 <= event["elapsed_s"] <= seconds or last and (
                event["elapsed_s"] < last["elapsed_s"] or event["score"]["net_benefit_U"] <= last["score"]["net_benefit_U"] + 1e-7
            ):
                raise ValueError("Late or non-improving native accepted state")
            checked = task.evaluate(event["routes"], audit=True)
            if abs(checked["net_benefit_U"] - event["score"]["net_benefit_U"]) > 1e-6:
                raise ValueError("Native accepted state failed independent strict audit")
            last = event
        if policy == "native" and row["region_calls"]:
            raise ValueError("Frozen native baseline used a new region selector")
        for record in row["region_calls"]:
            selector = RegionSelector(policy)
            task.evaluate(record["parent_routes"], audit=True)
            selector(task, tuple(map(tuple, record["parent_routes"])), 72319, record["epoch"])
            replay = selector.records[0]
            for key in ("pool_index", "customers", "source_customer_ids", "X12", "scores"):
                if replay[key] != record[key]:
                    raise ValueError("Actual shared spatial candidates, parent-only features or tie order changed")
            checks += 1
        if seconds == 4 and policy != "native" and not row["region_calls"]:
            raise ValueError("Functional smoke did not exercise a non-bundle region choice")
        result[policy] = dict(U=row["U"], selected_s=row["selected_s"], forwards=row["forwards"],
                              split_orders=row["split_orders"], region_calls=len(row["region_calls"]),
                              region_timing=row["region_timing"])
    return dict(case=case, cpu=cpu, policies=result, replayed_region_calls=checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report")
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
        plan = read(args.input / "plan.json")
        blocks = [dict(case=plan["case"], cpu=plan["cpu"][0])]
        seconds = 4.0
    else:
        plan = read(args.input / "plan.json")
        blocks, seconds = plan["blocks"], 60.0
        if read(args.input / "complete.json")["endpoints"] != 16:
            raise ValueError("All sixteen endpoints required")
    scope = access.Scope("native-rule-regions-independent", frozenset((0, "development", b["case"]) for b in blocks),
                         frozenset({"initialize", "search"}))
    with access.restricted_scope(scope):
        rows = [audit(args.input if args.smoke else args.input / b["case"], factory, inputs, seconds, b["cpu"]) for b in blocks]
    from region_search import POLICIES
    means = {policy: fmean(row["policies"][policy]["U"] for row in rows) for policy in POLICIES}
    report = dict(status="PASS", endpoints=4 * len(rows), seconds=seconds, cases=rows, mean_U=means,
                  rule_minus_native_mean_U={policy: means[policy] - means["native"] for policy in POLICIES[1:]})
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["rule_minus_native_mean_U"])


if __name__ == "__main__":
    main()
