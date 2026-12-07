"""Close a recovered matrix and apply the approved progression thresholds."""
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import random
from statistics import fmean

from stage_plan import save
from contract import PREVIOUS, SOURCE, read

EPS = 1e-7


def comparisons(blocks, left, right):
    cases = defaultdict(list)
    for (geo, case, _), arms in blocks.items():
        a, b = arms[left], arms[right]
        cases[geo, case].append({k: a[k]-b[k] for k in a if k not in ("ejection", "withdrawal")})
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


def meets(stats, mean, count):
    return stats["mean"]["U"] >= mean and stats["improved"] >= count


def online_decision(phase, blocks):
    actual = sorted({g for (g, _, _), arms in blocks.items()
                     if g.startswith("XTW") and arms["EJECTION"]["withdrawal"]})
    metrics = {arm: stats(comparisons(blocks, "EJECTION", arm))
               for arm in ("ALNS", "OFS_C", "TAIL_LABELLED", "E0")}
    alns, c60, labelled, control = (metrics[a] for a in ("ALNS", "OFS_C", "TAIL_LABELLED", "E0"))
    confirm = phase == "confirm"
    wins = 7 if confirm else 8
    checks = dict(alns=meets(alns, 25, wins), c60=meets(c60, 25, wins) and c60["worst"] >= -25,
                  labelled=meets(labelled, 25, 7 if confirm else 6), control=meets(control, 25, 6),
                  withdrawal=len(actual) >= 5, depot=labelled["mean"]["depot_km"] < 0)
    if confirm:
        checks["alns_interval"] = alns["interval"][0] > 0
    else:
        checks["original_geometries"] = all(
            labelled["by_geometry"][g]["U"] >= -25 and c60["by_geometry"][g]["U"] >= 0
            for g in ("R", "RC"))
    passed = all(checks.values())
    if confirm:
        name = "CONFIRMATION_SUPPORTED_ON_10_HELDOUT_GEOMETRIES" if passed else "STOP_CONFIRMATION"
    else:
        name = "RUN_CONFIRMATION" if passed else "STOP_DEVELOPMENT"
    return dict(decision=name, comparisons=metrics, checks=checks, withdrawal_geometries=actual)


def scores(score, mileage, accepted):
    return dict(U=score["net_benefit_U"], depot_km=mileage["roundtrip_depot_km"],
                internal_km=mileage["customer_internal_km"], quality_U=score["quality_loss_value_U"],
                distance_km=score["distance_km"], refrigeration_U=score["refrigeration_cost_U"],
                vehicles=score["used_vehicles"])


def endpoint(terminal):
    return scores(terminal["final"], terminal["distance_decomposition"], terminal["ejection"]["history"])


def baseline(terminal):
    return scores(terminal["history"][0]["score"], terminal["initial_distance"], [])


def history_screen(blocks, arm):
    direct = stats(comparisons(blocks, arm, "INPUT"))
    control = stats(comparisons(blocks, arm, "E0"))
    geos = {g for (g, _, _), arms in blocks.items() if g.startswith("XTW") and arms[arm]["ejection"]}
    checks = dict(gain=direct["mean"]["U"] >= 100 and
                       sum(v["U"] >= 5 for v in direct["by_geometry"].values()) >= 6,
                  control=meets(control, 25, 6), depot=direct["mean"]["depot_km"] < 0,
                  real_ejection=len(geos) >= 5)
    return dict(passed=all(checks.values()), checks=checks, direct=direct, control=control,
                actual_ejection_geometries=sorted(geos))


def historical_blocks():
    plan = read(PREVIOUS/"probe/plan.json")
    blocks = defaultdict(dict)
    for cell in plan["cells"]:
        if not cell["geometry"].startswith("XTW"):
            continue
        path = PREVIOUS/"probe/recovered/outputs/cells"/cell["id"]/"terminal.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            terminal = json.load(stream)
        key = (cell["geometry"], cell["case"], cell["block_seed"])
        blocks[key][cell["arm"]] = endpoint(terminal)
        if blocks[key].setdefault("INPUT", baseline(terminal)) != baseline(terminal):
            raise ValueError("Historical branches have different inputs")
    return blocks


def truncation_report(cells, terminals, folder):
    original = historical_blocks()
    pairs = defaultdict(dict)
    for cell in cells:
        key = (cell["depth"], cell["repeat"], cell["geometry"], cell["case"], cell["block_seed"])
        pairs[key][cell["arm"]] = terminals[cell["id"]]
    results, summaries = [], {}
    for depth in (1, 2):
        arm = f"E{depth}"
        changes = []
        for repeat in range(3):
            trial = {name: {key: dict(arms) for key, arms in original.items()}
                     for name in ("old", "fixed", "without_retained")}
            for (d, rep, *rest), versions in pairs.items():
                if (d, rep) != (depth, repeat):
                    continue
                key = tuple(rest)
                old, fixed = versions["old"], versions["fixed"]
                if baseline(old) != baseline(fixed) or baseline(old) != original[key]["INPUT"]:
                    raise ValueError("Truncation pair input differs from archived source")
                old_end, fixed_end = endpoint(old), endpoint(fixed)
                trial["old"][key][arm] = old_end
                trial["fixed"][key][arm] = fixed_end
                trial["without_retained"][key][arm] = fixed_end
                history = fixed["ejection"]["history"]
                first = next((i for i, h in enumerate(history) if h.get("retained_after_cut")), None)
                if first is not None:
                    before = history[first-1] if first else fixed["history"][0]
                    # Remove this acceptance and the subsequent trajectory that depended on it.
                    # The sensitivity gate uses the recorded economics before that acceptance.
                    if first:
                        mileage = history[first].get("previous_distance")
                        if mileage is None:
                            raise ValueError("Missing pre-acceptance mileage")
                    else:
                        mileage = fixed["initial_distance"]
                    trial["without_retained"][key][arm] = scores(before["score"], mileage, history[:first])
                results.append(dict(depth=depth, repeat=repeat, geometry=key[0], case=key[1],
                                    block_seed=key[2], original_U=original[key][arm]["U"],
                                    old_U=old_end["U"], fixed_U=fixed_end["U"],
                                    fixed_minus_old_U=fixed_end["U"]-old_end["U"],
                                    retained_accepts=sum(bool(h.get("retained_after_cut")) for h in history),
                                    old_counts=json.dumps(old["ejection"]["counts"]),
                                    fixed_counts=json.dumps(fixed["ejection"]["counts"]),
                                    fixed_cuts=json.dumps(fixed["ejection"]["cuts"])))
            screens = {name: history_screen(block, arm) for name, block in trial.items()}
            contributes = not screens["without_retained"]["passed"]
            changes.append(dict(repeat=repeat, **screens, changed=not screens["old"]["passed"]
                                and screens["fixed"]["passed"] and contributes))
        summaries[arm] = dict(repeats=changes, changed=sum(x["changed"] for x in changes)>=2)
    with (folder/"truncation_pairs.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    return summaries


def probe_decision(cells, terminals, folder):
    groups = defaultdict(dict)
    for cell in cells:
        if cell["group"] != "reinsertion":
            continue
        terminal = terminals[cell["id"]]
        key = (cell["geometry"], cell["case"], cell["block_seed"])
        groups[key][cell["arm"]] = endpoint(terminal)
        if groups[key].setdefault("INPUT", baseline(terminal)) != baseline(terminal):
            raise ValueError("Screening pair input differs")
    direct = stats(comparisons(groups, "EXPANDED", "INPUT"))
    control = stats(comparisons(groups, "EXPANDED", "E0"))
    e0 = stats(comparisons(groups, "E0", "INPUT"))
    n5 = sum(v["U"] >= 5 for g, v in direct["by_geometry"].items() if g.startswith("XTW"))
    checks = dict(gain=direct["mean"]["U"] >= 110 and n5 >= 6, control=meets(control, 25, 6),
                  depot=direct["mean"]["depot_km"] < 0, hard_cases=any(
                      direct["by_geometry"][g]["U"] >= 25 for g in ("XTW-n125", "XTW-n129")))
    with (SOURCE/"matrix_status.csv").open(encoding="utf-8-sig") as stream:
        archived = {(r["geometry"], r["case"], int(r["block_seed"])): float(r["U"])
                    for r in csv.DictReader(stream) if r["arm"]=="ALNS"}
    differences = defaultdict(lambda: defaultdict(list))
    for key, arms in groups.items():
        if key[0].startswith("XTW"):
            for name, value in arms.items():
                differences[name][key[0]].append(value["U"]-archived[key])
    gaps = {name: fmean(fmean(v) for v in by_geo.values()) for name, by_geo in differences.items()}
    truncation = truncation_report([c for c in cells if c["group"]=="truncation"], terminals, folder)
    return dict(decision="RUN_DEVELOPMENT" if all(checks.values()) else "STOP_MECHANISM_SCREEN",
                screening=dict(direct=direct, control=control, E0=e0, checks=checks,
                               direct_geometries_ge5=n5, archived_ALNS_gap_U=gaps),
                truncation=truncation)


def close(folder, phase):
    plan = read(folder / "plan.json")
    recovery = read(folder / "RECOVERY.json")
    out = folder / "recovered/outputs"
    completion = read(out / "completion.json") if (out/"completion.json").is_file() else {}
    failure = read(out / "failure.json") if (out/"failure.json").is_file() else {}
    accounting = completion.get("accounting", {})
    expected = {(k, c["id"]) for k in ("search", "post") for c in plan["cells"]}
    expected |= {("load", "data_admission_"+case) for case in plan["derived_instances"]}
    if plan["checkpoints"]:
        expected.add(("load", "f0_r0"))
    actual = {(r["kind"], r["id"]) for r in accounting.get("records", [])}
    blocks, rows, terminals = defaultdict(dict), [], {}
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
                calls = terminal.get("economic_calls", [])
                accepted = sum(call.get("accepted", 0) for call in calls)
                addon = {}
                data = scores(terminal["final"], terminal["distance_decomposition"], addon.get("history", []))
                key = (cell["geometry"], cell["case"], cell["block_seed"])
                if phase != "probe":
                    blocks[key][cell["arm"]] = data
                terminals[cid] = terminal
                row.update(status="COMPLETE", **data, accepted=accepted, feedback_mode=terminal.get("feedback_mode"),
                           scheduled_windows=len(calls),
                           economic_calls=sum(call.get("status") == "COMPLETE" for call in calls),
                           skipped_windows=sum(call.get("skipped", False) for call in calls),
                           best_replacements=sum(call.get("feedback", {}).get("best_replaced", False) for call in calls),
                           current_replacements=sum(call.get("feedback", {}).get("current_replaced", False) for call in calls),
                           mechanism_exit=addon.get("exit"), mechanism_counts=json.dumps(addon.get("counts", {})),
                           search_finished_s=terminal["timing"].get("search_finished_s"))
                if phase=="probe":
                    initial = scores(terminal["history"][0]["score"], terminal["initial_distance"], [])
                    row.update(group=cell["group"], repeat=cell["repeat"], depth=cell["depth"],
                               source_cell=cell["source_cell"],
                               retained_accepts=sum(h.get("retained_after_cut", False) for h in addon["history"]),
                               cuts=json.dumps(addon.get("cuts", [])), gain_U=data["U"]-initial["U"])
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
        result.update(probe_decision(plan["cells"], terminals, folder) if phase=="probe" else online_decision(phase, blocks))
    if accounting:
        save(folder/"accounting_reconstruction.json", accounting)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (folder/"matrix_status.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    save(folder/"summary.json", result)
    return result
