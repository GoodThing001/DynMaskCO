"""Close a recovered matrix and apply the approved progression thresholds."""
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import random
from statistics import fmean

from stage_plan import save
from make_plan import read

EPS = 1e-7


def comparisons(blocks, left, right):
    cases = defaultdict(list)
    for (geo, case, _), arms in blocks.items():
        a, b = arms[left], arms[right]
        cases[geo, case].append({k: a[k]-b[k] for k in a if k != "ejection"})
    groups = defaultdict(list)
    for (geo, _), rows in cases.items():
        groups[geo].append({k: fmean(r[k] for r in rows) for k in rows[0]})
    return {g: {k: fmean(r[k] for r in rows) for k in rows[0]} for g, rows in groups.items()}


def stats(groups):
    rows = [row for g, row in groups.items() if g.startswith("XTW")]
    values = [row["U"] for row in rows]
    rng = random.Random(20261113)
    draws = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(20_000))
    return dict(mean={k: fmean(r[k] for r in rows) for k in rows[0]},
                improved=sum(v > EPS for v in values), worst=min(values),
                interval=[draws[500], draws[19499]], by_geometry=groups)


def decision(phase, blocks):
    names = ("E1", "E2") if phase == "probe" else ("EJECTION",)
    result = {}
    for name in names:
        actual = sorted({geo for (geo, _, _), arms in blocks.items()
                         if geo.startswith("XTW") and arms[name]["ejection"]})
        direct = stats(comparisons(blocks, name, "INPUT" if phase == "probe" else "TAIL_LABELLED"))
        control = stats(comparisons(blocks, name, "E0"))
        checks = dict(real_ejection=len(actual)>=5, depot=direct["mean"]["depot_km"]<0,
                      control=control["mean"]["U"]>=25 and control["improved"]>=6)
        outcome = dict(direct=direct, control=control, actual_ejection_geometries=actual, checks=checks)
        if phase == "probe":
            checks["gain"] = direct["mean"]["U"]>=100 and sum(
                row["U"]>=5 for g, row in direct["by_geometry"].items() if g.startswith("XTW"))>=6
        else:
            c60 = stats(comparisons(blocks, name, "OFS_C"))
            alns = stats(comparisons(blocks, name, "ALNS"))
            confirm = phase == "confirm"
            wins = 7 if confirm else 8
            checks.update(alns=alns["mean"]["U"]>=25 and alns["improved"]>=wins,
                          c60=c60["mean"]["U"]>=25 and c60["improved"]>=wins and c60["worst"]>=-25,
                          labelled=direct["mean"]["U"]>=10 and direct["improved"]>=(7 if confirm else 6))
            if confirm:
                checks["alns_interval"] = alns["interval"][0]>0
            else:
                checks["original_geometries"] = all(
                    direct["by_geometry"][g]["U"]>=-25 and c60["by_geometry"][g]["U"]>=0
                    for g in ("R", "RC"))
            outcome.update(c60=c60, alns=alns)
        result[name] = outcome
    eligible = [a for a in names if all(result[a]["checks"].values())]
    if phase == "probe":
        best = max((result[a]["direct"]["mean"]["U"] for a in eligible), default=0)
        chosen = next((a for a in eligible if best-result[a]["direct"]["mean"]["U"]<=EPS), None)
        return dict(decision="RUN_DEVELOPMENT" if chosen else "STOP_MECHANISM_SCREEN",
                    selected=chosen, candidates=result)
    return dict(decision=("RUN_CONFIRMATION" if phase=="dev" else
                          "CONFIRMATION_SUPPORTED_ON_10_HELDOUT_GEOMETRIES") if eligible else
                         ("STOP_DEVELOPMENT" if phase=="dev" else "STOP_CONFIRMATION"), candidates=result)


def scores(score, mileage, accepted):
    return dict(U=score["net_benefit_U"], depot_km=mileage["roundtrip_depot_km"],
                internal_km=mileage["customer_internal_km"], quality_U=score["quality_loss_value_U"],
                distance_km=score["distance_km"], refrigeration_U=score["refrigeration_cost_U"],
                vehicles=score["used_vehicles"], ejection=any(h["ejected_chains"] for h in accepted))


def close(folder, phase):
    plan = read(folder / "plan.json")
    recovery = read(folder / "RECOVERY.json")
    out = folder / "recovered/outputs"
    completion = read(out / "completion.json") if (out/"completion.json").is_file() else {}
    failure = read(out / "failure.json") if (out/"failure.json").is_file() else {}
    accounting = completion.get("accounting", {})
    expected = {(k, c["id"]) for k in ("search", "post") for c in plan["cells"]}
    expected |= {("load", "data_admission_"+case) for case in plan["derived_instances"]}
    if phase != "probe":
        expected.add(("load", "f0_r0"))
    actual = {(r["kind"], r["id"]) for r in accounting.get("records", [])}
    blocks, rows = defaultdict(dict), []
    for cell in plan["cells"]:
        cid = cell["id"]
        path = out / "cells" / cid
        row = {k: cell[k] for k in ("id", "case", "geometry", "block_seed", "arm")}
        row["status"] = "NOT_STARTED" if not path.is_dir() else "NOT_COMPLETE"
        files = [path/"controller.json", path/"receipt.json", out/"audit"/(cid+"_receipt.json")]
        if all(p.is_file() and read(p)["status"]=="COMPLETE" for p in files):
            with gzip.open(path/"terminal.json.gz", "rt", encoding="utf-8") as stream:
                terminal = json.load(stream)
            if (not terminal["failure"] and terminal["selected_incumbent_in_budget"]
                    and terminal["final"]["independently_audited"]
                    and terminal["timing"]["budget_s"]==cell["seconds"]
                    and all(h["elapsed_s"]<=cell["seconds"] for h in terminal["history"])):
                addon = terminal.get("ejection") or (terminal.get("tail") or {}).get("ejection", {})
                data = scores(terminal["final"], terminal["distance_decomposition"], addon.get("history", []))
                key = (cell["geometry"], cell["case"], cell["block_seed"])
                blocks[key][cell["arm"]] = data
                row.update(status="COMPLETE", **data, accepted=len(addon.get("history", [])),
                           mechanism_exit=addon.get("exit"), mechanism_counts=json.dumps(addon.get("counts", {})),
                           search_finished_s=terminal["timing"].get("search_finished_s"))
                if phase=="probe":
                    initial = scores(terminal["history"][0]["score"], terminal["initial_distance"], [])
                    if blocks[key].setdefault("INPUT", initial)!=initial:
                        raise ValueError("Replay branches did not use identical input scores")
                    row["gain_U"] = data["U"]-initial["U"]
        rows.append(row)
    valid = sum(r["status"]=="COMPLETE" for r in rows)
    passed = (valid==len(rows) and completion.get("status")=="COMPLETE" and not failure
              and recovery["status"]=="PASS" and recovery["worker_exit"]==0
              and accounting.get("status")=="PASS" and actual==expected
              and len(accounting["records"])==len(expected))
    result = dict(status="COMPLETE" if passed else "NOT_COMPLETE", decision="NOT_COMPLETE",
                  valid=valid, expected=len(rows), accounting=accounting.get("status", "UNKNOWN"),
                  request_totals=accounting.get("known_receipt_totals"),
                  ledger=(completion or failure).get("ledger"), worker_exit=recovery["worker_exit"],
                  failure=failure.get("error"), missing_receipts=sorted(expected-actual))
    if passed:
        result.update(decision(phase, blocks))
    if accounting:
        save(folder/"accounting_reconstruction.json", accounting)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (folder/"matrix_status.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    save(folder/"summary.json", result)
    return result
