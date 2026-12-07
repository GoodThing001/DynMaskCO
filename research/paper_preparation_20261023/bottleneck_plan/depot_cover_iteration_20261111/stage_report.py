"""Close a recovered stage and apply the prespecified branch and business gates."""
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
import random
from statistics import fmean
from pathlib import Path
import sys

from campaign_plan import ARMS, OLD, read, save


C, L, SINGLE, COVER, ALNS = ARMS
METRICS = ("U", "quality_loss", "distance", "refrigeration", "vehicles", "depot", "internal")
EPS = 1e-7


def endpoint(t):
    s = t["final"]
    d = t["distance_decomposition"]
    return dict(zip(METRICS, (s["net_benefit_U"], s["quality_loss_value_U"], s["distance_km"],
                 s["refrigeration_cost_U"], s["used_vehicles"], d["roundtrip_depot_km"],
                 d["customer_internal_km"]), strict=True))


def csv_write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        if rows:
            writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            writer.writeheader()
            writer.writerows(rows)


def average(rows):
    return {k: fmean(r[k] for r in rows) for k in METRICS}


def interval(values):
    rng = random.Random(20261111)
    estimates = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(20_000))
    return [estimates[500], estimates[19_499]]


def decide(phase, external, old, multi_geometries, wider_cells):
    n = len(external[ALNS])
    expected = 10 if phase == "confirm" else 11
    if n != expected:
        raise ValueError("Geometry set differs from preregistered decision")
    k70 = math.ceil(.7*n)
    positive = {a: sum(r["U"] > EPS for r in rows) for a, rows in external.items()}
    mean = {a: average(rows) for a, rows in external.items()}
    checks = {
        "alns": mean[ALNS]["U"] >= 25 and positive[ALNS] >= k70,
        "c60": mean[C]["U"] >= 25 and positive[C] >= k70 and min(r["U"] for r in external[C]) >= -25,
        "labelled": mean[L]["U"] >= 10 and positive[L] >= (7 if phase == "confirm" else 6),
        "single": mean[SINGLE]["U"] >= 5 and positive[SINGLE] >= 6,
        "multi_receivers": len(multi_geometries) >= 3,
        "depot_km": mean[L]["depot"] < 0,
    }
    if phase != "confirm":
        checks["old_geometries"] = all(old[g][L]["U"] >= -25 and old[g][C]["U"] >= 0 for g in ("R", "RC"))
    if all(checks.values()):
        return ("CONFIRMATION_SUPPORTED" if phase == "confirm" else "LOCK_FOR_CONFIRMATION"), checks
    if phase == "dev01" and not checks["alns"] and wider_cells >= 11 and all(
            passed for gate, passed in checks.items() if gate != "alns"):
        return "RUN_DEV02", checks
    return "STOP_FIXED_RECIPE", checks


def close(directory, phase):
    plan = read(directory/"plan.json")
    recovery = read(directory/"RECOVERY.json")
    out = directory/"recovered"/"outputs"
    success = (out/"completion.json").is_file()
    failure = (out/"failure.json").is_file()
    state_file = next((out/name for name in ("completion.json", "failure.json", "progress.json")
                       if (out/name).is_file()), None)
    state = read(state_file) if state_file else {}
    sys.path.insert(0, str(OLD/"report_runtime"))
    import canonical_split_runtime as runtime
    from canonical_split_report import reconstruct
    for attr, key in (("LIMITS", "limits"), ("STAGES", "stage_limits"), ("CELL", "cell_limits"),
                      ("POST", "post_limits"), ("STATE_LIMIT", "state_limits")):
        getattr(runtime, attr).update(plan[key])
    accounting = reconstruct(out, state.get("quota"), plan)
    save(directory/"accounting_reconstruction.json", accounting)
    slots, values = [], {}
    wider_cells = 0
    multi_geometries = set()
    mechanism = defaultdict(Counter)
    for cell in plan["cells"]:
        cid, arm = cell["id"], cell["arm"]
        case, geometry, seed = (cell[k] for k in ("case", "geometry", "block_seed"))
        folder = out/"cells"/cid
        controller, terminal, receipt = (folder/name for name in
                                         ("controller.json", "terminal.json.gz", "receipt.json"))
        post = out/"audit"/(cid+"_receipt.json")
        row = dict(id=cid, case=case, geometry=geometry, block_seed=seed, arm=arm,
                   status="NOT_COMPLETE" if folder.exists() else "NOT_STARTED")
        if all(p.is_file() for p in (controller, terminal, receipt, post)):
            ctl, rec, audit = read(controller), read(receipt), read(post)
            with gzip.open(terminal, "rt", encoding="utf-8") as stream:
                t = json.load(stream)
            valid = (ctl["status"] == rec["status"] == audit["status"] == "COMPLETE"
                     and not t["failure"] and t["selected_incumbent_in_budget"]
                     and t["final"]["independently_audited"] and t["timing"]["budget_s"] == 60
                     and t["anytime"]["60"]["incumbent"]["score"] == t["final"]
                     and all(h["elapsed_s"] <= 60 for h in t["history"]))
            if valid:
                score = endpoint(t)
                row.update(status="AUDITED_COMPLETE", **score, outer_s=ctl["elapsed_s"],
                           online_s=t["timing"]["search_finished_s"],
                           post_states=audit["states"], **rec["cost"])
                values[case, seed, arm] = score
                if arm in (SINGLE, COVER):
                    counters = t["tail"]["depot_cover"]["counts"]
                    mechanism[geometry, arm].update(counters)
                    mechanism[geometry, arm]["cells"] += 1
                    if arm == COVER and geometry.startswith("XTW"):
                        wider_cells += counters.get("complete_with_unvisited_receivers", 0) > 0
                        if counters.get("multi_receiver_accepts", 0) > 0:
                            multi_geometries.add(geometry)
        slots.append(row)
    csv_write(directory/"matrix_status.csv", slots)
    expected = {("load", "f0_r0")} | {("load", "data_admission_"+c) for c in plan["derived_instances"]}
    expected |= {(kind, c["id"]) for c in plan["cells"] for kind in ("search", "post")}
    actual = {(r["kind"], r["id"]) for r in accounting["records"]}
    complete = (success and not failure and state["status"] == "COMPLETE"
                and recovery["status"] == "PASS" and recovery["worker_exit"] == 0
                and accounting["status"] == "PASS" and actual == expected
                and len(values) == len(plan["cells"]))
    result = dict(status="COMPLETE" if complete else "NOT_COMPLETE",
                  decision="NOT_COMPLETE", valid=len(values), cells=len(plan["cells"]),
                  receivers=plan["receivers"], accounting=accounting["status"],
                  worker_exit=recovery["worker_exit"], request_totals=accounting["known_receipt_totals"])
    if complete:
        pairs = []
        groups = defaultdict(list)
        for cell in plan["cells"]:
            arm = cell["arm"]
            if arm == COVER:
                continue
            case, geometry, seed = (cell[k] for k in ("case", "geometry", "block_seed"))
            a, b = values[case, seed, COVER], values[case, seed, arm]
            delta = {k: a[k]-b[k] for k in METRICS}
            if abs(math.fsum(delta[k] for k in ("U", "quality_loss", "distance", "refrigeration"))) > EPS:
                raise ValueError("Economic decomposition does not close")
            pairs.append(dict(case=case, geometry=geometry, block_seed=seed, comparator=arm, **delta))
            groups[case, geometry, arm].append(delta)
        cases = [dict(case=case, geometry=geo, comparator=arm, **average(rows))
                 for (case, geo, arm), rows in groups.items()]
        grouped = defaultdict(list)
        for row in cases:
            grouped[row["geometry"], row["comparator"]].append(row)
        geometries = [dict(geometry=geo, comparator=arm, **average(rows))
                      for (geo, arm), rows in grouped.items()]
        external = {a: [r for r in geometries if r["comparator"] == a and r["geometry"].startswith("XTW")]
                    for a in ARMS if a != COVER}
        old = {g: {r["comparator"]: r for r in geometries if r["geometry"] == g} for g in ("R", "RC")}
        decision, checks = decide(phase, external, old, multi_geometries, wider_cells)
        result.update(decision=decision, checks=checks, old_geometries=old,
                      multi_receiver_geometries=sorted(multi_geometries), wider_cells=wider_cells,
                      paired_external={a: dict(mean=average(rows), ci95_descriptive_U=interval([r["U"] for r in rows]),
                                               improved=sum(r["U"] > EPS for r in rows), worst=min(r["U"] for r in rows))
                                       for a, rows in external.items()})
        csv_write(directory/"paired_by_seed.csv", pairs)
        csv_write(directory/"paired_by_case.csv", cases)
        csv_write(directory/"paired_by_geometry.csv", geometries)
        csv_write(directory/"mechanism.csv", [dict(geometry=g, arm=a, **c) for (g, a), c in mechanism.items()])
    save(directory/"summary.json", result)
    return result


if __name__ == "__main__":
    print(json.dumps(close(Path(sys.argv[1]), sys.argv[2]), ensure_ascii=False))
