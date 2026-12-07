"""Recompute strict five-arm histories and source-equal paired development effects."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from external_staged import (ARMS, EPS, FIRST, MODEL, MODEL_ARMS, PROJ, ROOT, SECONDS, SEED, SMOKE_CASE,
                             SOURCE_COUNTS, ExposedExternalTask, exposed_cases, ordered_arms,
                             read, registered_geometry, schedule, staged, strict_common, write)
from audit_certified import gate_metrics


CONTRASTS = (("guard_neural", "alns60"), ("guard_random", "alns60"), ("old_neural", "alns60"),
             ("bound_only", "alns60"), ("guard_neural", "old_neural"), ("guard_neural", "guard_random"),
             ("guard_neural", "bound_only"), ("guard_random", "bound_only"), ("bound_only", "old_neural"))
MEASURES = ("delta_U", "handoff_delta_U", "refinement_delta_U", "same_handoff_routes")


def audit_block(folder, job, smoke):
    case, cpu = job
    seconds, first = (2.0, 1.0) if smoke else (SECONDS, FIRST)
    task = ExposedExternalTask(case)
    initial, initial_u = strict_common(task)
    entry = exposed_cases()[case]
    plan = read(folder / "plan.json")
    complete = read(folder / "complete.json")
    if ((plan["case"], plan["cpu"], plan["seed"], plan["source"], plan["mother_geometry"], plan["identity"],
         plan["original_source"], plan["original_projection"], plan["order"], plan["seconds"], plan["first_seconds"],
         plan["smoke"], plan["cooling"], plan["remove_count"], tuple(map(tuple, plan["initial_routes"])), plan["initial_U"]) != (
         case, cpu, SEED, entry["dataset"], entry["geometry"], task.identity(), entry["source_original_reference"],
         entry["path"].relative_to(ROOT).as_posix(), ordered_arms(job), seconds, first, smoke, staged.jit_alns.COOLING,
         staged.jit_alns.REMOVE_COUNT, initial, initial_u)
        or complete != {"status": "COMPLETE", "endpoints": len(ARMS)}
        or (not smoke and (folder.parent / f"{case}.exit").read_text(encoding="utf8").strip() != "0")):
        raise ValueError(f"Recorded block departed from external registration for {case}")
    outputs = {}
    max_error, checks = 0.0, 1
    for arm in ARMS:
        row = read(folder / f"{arm}.json")
        model = MODEL.relative_to(PROJ).as_posix() if arm in MODEL_ARMS else None
        cap = seconds if arm == "alns60" else first
        if (row["case"], row["source"], row["arm"], row["identity"], row["seed"], row["logical_cpus"],
                row["seconds"], row["first_phase_cap_s"], row["model"], row["initial_routes"], row["initial_U"]) != (
                 case, entry["dataset"], arm, task.identity(), SEED, [cpu], seconds,
                 cap, model, plan["initial_routes"], initial_u):
            raise ValueError(f"Case, model or timed common-start registration differs for {case}/{arm}")
        alns = row["phase_one"]
        history = alns["history"]
        if (alns["failure"] or not alns["selected_incumbent_in_budget"] or not history
                or history[0]["routes"] != plan["initial_routes"] or history[0]["score"]["net_benefit_U"] != initial_u):
            raise ValueError(f"Invalid ALNS history for {case}/{arm}")
        last = history[-1]
        selected = handoff = {"routes": last["routes"], "U": last["score"]["net_benefit_U"],
                              "global_elapsed_s": last["global_elapsed_s"]}
        if row["handoff"] != handoff:
            raise ValueError("Recorded handoff differs from the last accepted ALNS incumbent")
        timeline = [(x["global_elapsed_s"], x["score"]["net_benefit_U"], x["routes"], 0.0, cap) for x in history]
        refine = row["refinement"]
        details = {}
        if arm == "alns60":
            if refine is not None or row["gate_events"]:
                raise ValueError("Standalone ALNS must have no refinement")
        else:
            if refine is None or not alns["global_elapsed_s"] <= refine["started_global_s"] <= seconds or (
                refine["started_global_s"] + refine["elapsed_s"] > row["search_finished_s"] + EPS
            ):
                raise ValueError("Refinement did not follow the first phase within the same search clock")
            new = refine["history"]
            if new:
                selected = new[-1]
            timeline.extend((x["global_elapsed_s"], x["U"], x["routes"], refine["started_global_s"], seconds) for x in new)
            details = gate_metrics(row, arm) | {"candidate_calls": refine["calls"]["candidate_calls"]}
        previous_time, previous_value = 0.0, float("-inf")
        for when, value, routes, earliest, deadline in timeline:
            measured = task.evaluate(routes, audit=True)
            error = abs(measured["net_benefit_U"] - value)
            if (not measured["independently_audited"] or error > EPS or value <= previous_value
                    or not max(earliest, previous_time) <= when <= deadline):
                raise ValueError(f"Strict utility, source coverage or incumbent cutoff failed for {case}/{arm}")
            max_error = max(max_error, error)
            previous_time, previous_value = when, value
            checks += 1
        final = task.evaluate(row["routes"], audit=True)
        error = abs(final["net_benefit_U"] - row["U"])
        if ((row["U"], row["routes"], row["selected_s"]) != (selected["U"], selected["routes"], selected["global_elapsed_s"])
            or not final["independently_audited"] or error > EPS
            or abs(row["gain_over_handoff_U"] - (row["U"] - handoff["U"])) > EPS):
            raise ValueError(f"Strict terminal recomputation diverged for {case}/{arm}")
        max_error = max(max_error, error)
        checks += 1
        outputs[arm] = {"U": row["U"], "handoff_U": handoff["U"], "handoff_routes": handoff["routes"],
                        "gain_over_handoff_U": row["gain_over_handoff_U"], "selected_s": row["selected_s"], **details}
    return {"case": case, "cpu": cpu, "seed": SEED, "source": entry["dataset"], "mother_geometry": entry["geometry"],
            "initial_U": initial_u, "arms": outputs, "checked_solutions": checks, "maximum_abs_error_U": max_error}


def macro_compare(records, left, right):
    per_case = defaultdict(list)
    for row in records:
        a, b = (row["arms"][arm] for arm in (left, right))
        per_case[row["source"], row["mother_geometry"], row["case"]].append(
            {"delta_U": a["U"] - b["U"], "handoff_delta_U": a["handoff_U"] - b["handoff_U"],
             "refinement_delta_U": a["gain_over_handoff_U"] - b["gain_over_handoff_U"],
             "same_handoff_routes": a["handoff_routes"] == b["handoff_routes"]})
    by_mother = defaultdict(list)
    for (source, mother, case), pairs in sorted(per_case.items()):
        by_mother[source, mother].append(dict(case=case, **{key: fmean(pair[key] for pair in pairs) for key in MEASURES}))
    by_source = defaultdict(list)
    for (source, mother), cases in sorted(by_mother.items()):
        by_source[source].append({"mother_geometry": mother, "cases": cases,
                                  **{key: fmean(case[key] for case in cases) for key in MEASURES}})
    sources = {source: {"mothers": mothers, **{key: fmean(mother[key] for mother in mothers)
               for key in MEASURES}}
               for source, mothers in by_source.items()}
    return {"equal_source_delta_U": fmean(source["delta_U"] for source in sources.values()),
            "equal_source_handoff_delta_U": fmean(source["handoff_delta_U"] for source in sources.values()),
            "equal_source_refinement_delta_U": fmean(source["refinement_delta_U"] for source in sources.values()),
            "sources": sources}


def audit(source, smoke):
    geometry = registered_geometry()
    jobs = schedule()
    if smoke:
        records = [audit_block(source, next(job for job in jobs if job[0] == SMOKE_CASE), smoke)]
    else:
        plan, complete = read(source / "plan.json"), read(source / "complete.json")
        if ((plan["seed"], plan["jobs"], plan["arms"], plan["seconds"], plan["first_seconds"], plan["geometry_scope"],
             plan["source_counts_case_then_geometry"], plan["planned_endpoints"], complete["status"], complete["endpoints"]) != (
             SEED, [list(job) for job in jobs], list(ARMS), SECONDS, FIRST, geometry,
             {key: list(value) for key, value in SOURCE_COUNTS.items()}, len(jobs) * len(ARMS),
             "COMPLETE", len(jobs) * len(ARMS))):
            raise ValueError("Full endpoint receipt or training/development scope differs")
        records = [audit_block(source / case, (case, cpu), smoke) for case, cpu in jobs]
    return {"status": "PASS", "functional_smoke": smoke, "endpoints": len(records) * len(ARMS),
            "checked_solutions": sum(row["checked_solutions"] for row in records), "geometry_scope": geometry,
            "max_abs_error_U": max(row["maximum_abs_error_U"] for row in records), "records": records,
            "comparisons": {} if smoke else {f"{a}_minus_{b}": macro_compare(records, a, b) for a, b in CONTRASTS}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Select a fresh audit output")
    result = audit(args.input, args.smoke)
    write(args.output, result)
    print(result["status"], result["endpoints"], result["checked_solutions"], flush=True)


if __name__ == "__main__":
    main()
