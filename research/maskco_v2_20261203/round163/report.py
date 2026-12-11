"""Recompute accepted development states locally and aggregate paired effects."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean, median
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
EXT = V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem"
sys.path[:0] = [str(V2 / "round142"), str(V2 / "round153"), str(EXT / "scripts/static_profit")]
from native_size import ProjectionTask
from convergence import Plateau

ARMS = ("nearest", "economic", "heatmap")
SCREEN_ARMS = ("screen_economic", "screen_heatmap", "screen_sparse")
CONTEXT_ARMS = ("screen_heatmap", "screen_visible")
ENGINE_ARMS = ("economic_step", "economic_batch")
PORTFOLIO_ARMS = ("economic", "portfolio_economic", "portfolio_heatmap")
TAIL_ARMS = ("tail_distance", "tail_heatmap")
EXCHANGE_ARMS = ("tail_distance", "tail_swap", "tail_swap_heatmap")
REFERENCE_ARMS = ("economic", "heatmap", "v1", "current_v2", "ALNS+", "NDS-Econ", "PyVRP-HGS")
CANDIDATE_ARMS = ("economic_candidate", *REFERENCE_ARMS[2:])
HUNDRED_ARMS = ("nearest", "economic", "dual_economic", "dual_heatmap", *REFERENCE_ARMS[2:])
HUNDRED_REPEAT_ARMS = ("economic", "dual_economic", "dual_heatmap", "ALNS+")
ATTRIBUTION_ARMS = ("nearest", "economic", "ALNS+")
EXPAND_ARMS = ("economic", "distance18", "heatmap18")
SIZES = (100, 500, 1000)
SEEDS = (73701, 73702)
METRICS = ("construct_U", "U45", "U60", "U90", "U120", "U150", "U180", "terminal_U")


def load(folder):
    for path in sorted(folder.glob("*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            yield json.load(stream)


def check(records, source, name):
    grouped = defaultdict(dict)
    tail_parents = {}
    rows = []
    anytime = name.startswith(("adaptcheck", "adaptive"))
    config = json.loads((HERE / "adaptive.json").read_text()) if anytime else None
    witnessed = {}
    if name.startswith("prefix"):
        with (HERE / "paired01/endpoints.csv").open(encoding="utf-8", newline="") as file:
            witnessed = {r["case"]: float(r["construct_U"]) for r in csv.DictReader(file) if r["arm"] == "economic"}
    routes_checked = states = walk_states = restart_states = max_error = walk_error = 0
    for record in records:
        case, arm, seed = (record[k] for k in ("case", "arm", "seed"))
        policy = record.get("time_policy", "fixed")
        if arm in grouped[case, seed, policy]:
            raise ValueError(f"Duplicate arm: {case} {arm} {seed}")
        row = source[case]
        cap = record["cap_s"]
        convergence = record.get("convergence")
        cutoff = convergence.get("stop_window_s") if convergence else None
        task = ProjectionTask(row)
        last_u, last_t = -float("inf"), -float("inf")
        for event in record["history"]:
            score = task.evaluate(event["routes"], audit=True)
            error = abs(score["net_benefit_U"] - event["U"])
            if error > 1e-6 or not last_t <= event["elapsed_s"] <= (cutoff or cap) or not last_u < event["U"]:
                raise ValueError(f"Independent trace replay failed: {case} {arm} {seed}")
            last_u, last_t = event["U"], event["elapsed_s"]
            max_error = max(max_error, error)
            states += 1
            routes_checked += len(event["routes"])
        if convergence:
            observer = Plateau(0, cap, convergence["threshold_U"], width=convergence["width_s"],
                               consecutive=convergence["consecutive_windows"], minimum=convergence["minimum_s"])
            if convergence["plateau_windows"]:
                observer.check(convergence["plateau_windows"][-1]["end_s"], record["history"])
            if observer.stop_s != cutoff or observer.windows != convergence["plateau_windows"]:
                raise ValueError(f"Adaptive stop did not replay from accepted states: {case} {arm}")
        if last_u != record["terminal_U"]:
            raise ValueError(f"Terminal evidence differs from the accepted history: {case} {arm} {seed}")
        if witnessed:
            if abs(witnessed[case] - last_u) > 1e-6 or len(record["prefix_effects"]) != row["N"]:
                raise ValueError(f"Diagnostic did not follow the complete economic construction: {case}")
        restarted = record.get("restart_history", [])
        if arm == "economic_candidate":
            expected_recipe = "dual_economic" if row["N"] == 100 else "economic"
            if record.get("recipe") != expected_recipe or bool(restarted) != (row["N"] == 100):
                raise ValueError(f"Candidate executed the wrong size-specific recipe: {case}")
        if restarted:
            if restarted[0]["routes"] != row["initial_routes"]:
                raise ValueError(f"Second construction differed from the raw nearest-neighbour witness: {case}")
            previous_u, previous_t = -float("inf"), 29.95
            for event in restarted:
                u = task.evaluate(event["routes"], audit=True)["net_benefit_U"]
                error = abs(u - event["U"])
                if error > 1e-6 or not previous_t <= event["elapsed_s"] <= cap or not previous_u < u:
                    raise ValueError(f"Second search trace failed independent replay: {case} {arm} {seed}")
                max_error = max(max_error, error)
                previous_u, previous_t = u, event["elapsed_s"]
                restart_states += 1
                routes_checked += len(event["routes"])
        if name.startswith(("tail", "exchange")):
            parent = next(e for e in reversed(record["history"]) if e["elapsed_s"] <= 45)
            if parent != tail_parents.setdefault((case, seed), parent):
                raise ValueError(f"Tail variants use different parent fleets: {case} {seed}")
        for event in record.get("alns_walk", []):
            value = task.evaluate(event["routes"], audit=True)["net_benefit_U"]
            difference = abs(value - event["U"])
            if difference > 1e-6 or not 0 <= event["elapsed_s"] <= cap:
                raise ValueError(f"Accepted ALNS walk replay failed: {case} {seed}")
            walk_error = max(walk_error, difference)
            walk_states += 1
            routes_checked += len(event["routes"])
        if arm == "nearest" or arm in REFERENCE_ARMS[2:]:
            first = record["history"][0]
            if first["routes"] != row["initial_routes"] or abs(first["U"] - row["initial_U"]) > 1e-6:
                raise ValueError(f"Rebuilt nearest fleet differed from archived witness: {case}")
        flat = flatten(record)
        grouped[case, seed, policy][arm] = flat
        rows.append(flat)
    selected = source.values()
    if name.startswith(("smoke", "enginecheck")):
        selected = [r for r in selected if r["mother"] in {"C1_10_1", "XLTW-Test-n1421"}]
    elif name.startswith("refcheck"):
        selected = [r for r in selected if r["mother"] == "XLTW-Test-n1421"]
    elif name.startswith("hundred"):
        selected = [r for r in selected if r["N"] == 100]
    elif name.startswith("attribution"):
        selected = [r for r in selected if r["N"] in (500, 1000)]
    elif name.startswith("expand"):
        selected = [r for r in selected if r["N"] == 1000]
    elif anytime:
        selected = [r for r in selected if r["N"] in (500, 1000) and
                    (not name.startswith("adaptcheck") or r["mother"] == "XLTW-Test-n1421")]
    kind = name.rstrip("0123456789")
    if anytime:
        wanted = {"adaptcheck02": ("v1", "current_v2"), "adaptcheck03": ("current_v2",)}.get(name, config["arms"])
        seeds = config["seeds"]
        policies = ("adaptive",) if kind == "adaptcheck" else ("adaptive", "fixed_long")
        equal = tuple(a for a in config["candidate_arms"] if a in wanted)
    else:
        roster = {
            "smoke": (ARMS, SEEDS[:1]),
            "paired": (ARMS, SEEDS),
            "refcheck": (REFERENCE_ARMS, (73711,)),
            "reference": (REFERENCE_ARMS, (73711, 73712)),
            "candidate": (CANDIDATE_ARMS, (73811, 73812)),
            "screen": (SCREEN_ARMS, SEEDS[:1]),
            "context": (CONTEXT_ARMS, SEEDS[:1]),
            "enginecheck": (ENGINE_ARMS, SEEDS[:1]),
            "engine": (ENGINE_ARMS, (73721,)),
            "portfolio": (PORTFOLIO_ARMS, (73731,)),
            "tail": (TAIL_ARMS, (73741,)),
            "exchange": (EXCHANGE_ARMS, (73761,)),
            "hundred": (HUNDRED_ARMS, (73771, 73772)),
            "hundredrep": (HUNDRED_REPEAT_ARMS, (73791, 73792, 73793, 73794)),
            "attribution": (ATTRIBUTION_ARMS, (73781,)),
            "prefix": (("prefix_probe",), (73801,)),
            "expand": (EXPAND_ARMS, (73821,)),
        }
        wanted, seeds = roster[kind]
        policies = ("fixed",)
        equal = ("economic", "heatmap")
        if kind in {"engine", "enginecheck", "screen", "context", "tail", "exchange"}:
            equal = wanted
        elif kind == "portfolio":
            equal = PORTFOLIO_ARMS[1:]
        elif kind in {"hundred", "hundredrep"}:
            equal = ("dual_economic", "dual_heatmap")
        elif kind in {"attribution", "prefix", "candidate"}:
            equal = ()
        elif kind == "expand":
            equal = EXPAND_ARMS[1:]
    expected = {(r["case"], s, p) for r in selected for s in seeds for p in policies}
    if set(grouped) != expected:
        raise ValueError("The comparison has missing or unregistered blocks")
    for (case, seed, _), block in grouped.items():
        if set(block) != set(wanted) or len({r["core"] for r in block.values()}) != 1:
            raise ValueError(f"Comparison block identity differs: {case} {seed}")
        counts = {block[a]["candidates"] for a in equal}
        if len(counts) > 1:
            raise ValueError(f"Constructors did not evaluate the same number of candidates: {case} {seed}")
        if kind in {"engine", "enginecheck"} and len({block[a]["construct_U"] for a in equal}) != 1:
            raise ValueError(f"Engine comparison has different constructions: {case} {seed}")
        if kind in {"tail", "exchange"} and len({block[a]["parent_U"] for a in equal}) != 1:
            raise ValueError(f"Tail comparison has different parents: {case} {seed}")
    return rows, dict(endpoints=len(rows), blocks=len(grouped), states=states, routes=routes_checked,
                      walk_states=walk_states, restart_states=restart_states, maximum_error_U=max_error,
                      alns_walk_maximum_error_U=walk_error)


def flatten(r):
    core_record = {k: r[k] for k in ("N", "source", "case", "mother", "seed", "arm", "construct_s", "first_gain_s",
                                          "terminal_U", "wall_s")}
    score = r["construct_score"]
    convergence = r.get("convergence") or {}
    cost = r["search"]
    prefix = r.get("prefix_effects")
    return dict(**core_record, core=r["core"][0], time_policy=r.get("time_policy", "fixed"),
                recipe=r.get("recipe"),
                **{f"U{t}": r["snapshots"].get(str(t)) for t in (5, 10, 15, 30, 45, 60, 90, 120, 150, 180)},
                construct_U=score["net_benefit_U"], construct_vehicles=score["used_vehicles"],
                first_fleet_s=r.get("first_fleet_s", r["construct_s"]),
                first_fleet_U=r.get("first_fleet_U", score["net_benefit_U"]),
                construct_distance=score["distance_km"], construct_quality_loss=score["quality_loss_value_U"],
                construct_refrigeration=score["refrigeration_cost_U"], selected_s=r["history"][-1]["elapsed_s"],
                cap_s=r["cap_s"], stop_reason=convergence.get("stop_reason"),
                stop_window_s=convergence.get("stop_window_s"), reached_cap=convergence.get("reached_cap"),
                granular_moves=cost.get("granular_moves"), granular_queries=cost.get("granular_queries"),
                parent_U=r.get("parent_U"), tail_gain_U=r.get("tail_gain_U"), tail_heatmap_s=cost.get("heatmap_s"),
                tail_heatmap_passes=cost.get("tail_heatmap_passes"), tail_new_neighbors=cost.get("new_neighbors"),
                exchange_moves=cost.get("exchange_moves"), exchange_prices=cost.get("exchange_prices"),
                second_fleet_s=r["restart_history"][0]["elapsed_s"] if r.get("restart_history") else None,
                second_search_U=r["restart_history"][-1]["U"] if r.get("restart_history") else None,
                prefix_mean_U=fmean(prefix) if prefix else None,
                prefix_wins=sum(x > .01 for x in prefix) if prefix else None,
                prefix_ties=sum(abs(x) <= .01 for x in prefix) if prefix else None,
                prefix_losses=sum(x < -.01 for x in prefix) if prefix else None,
                accepted_states=len(r["history"]), setup_s=r.get("setup_s"),
                **r["construct_stats"])


def write_table(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def aggregate(flat, name):
    rng = np.random.default_rng(73740)
    effects = []
    cells = {(r["case"], r["seed"], r["arm"]): r for r in flat}
    contrasts = [("economic", "nearest"), ("heatmap", "economic"), ("heatmap", "nearest")]
    if name.startswith("screen"):
        contrasts = [("screen_heatmap", "screen_economic"), ("screen_sparse", "screen_economic"),
                     ("screen_sparse", "screen_heatmap")]
    if name.startswith("context"):
        contrasts = [("screen_visible", "screen_heatmap")]
    if name.startswith(("refcheck", "reference")):
        contrasts = [("heatmap", "economic"), *((a, b) for a in REFERENCE_ARMS[:2] for b in REFERENCE_ARMS[2:])]
    if name.startswith("candidate"):
        contrasts = [("economic_candidate", a) for a in CANDIDATE_ARMS[1:]]
    if name.startswith("expand"):
        contrasts = [("distance18", "economic"), ("heatmap18", "economic"), ("heatmap18", "distance18")]
    if name.startswith("engine"):
        contrasts = [("economic_batch", "economic_step")]
    if name.startswith("portfolio"):
        contrasts = [("portfolio_heatmap", "portfolio_economic"), ("portfolio_economic", "economic"),
                     ("portfolio_heatmap", "economic")]
    if name.startswith("tail"):
        contrasts = [("tail_heatmap", "tail_distance")]
    if name.startswith("exchange"):
        contrasts = [("tail_swap", "tail_distance"), ("tail_swap_heatmap", "tail_swap"),
                     ("tail_swap_heatmap", "tail_distance")]
    if name.startswith("hundredrep"):
        contrasts = [("dual_heatmap", "dual_economic"), ("economic", "ALNS+"), ("dual_economic", "ALNS+"),
                     ("dual_heatmap", "ALNS+"), ("dual_economic", "economic"), ("dual_heatmap", "economic")]
    elif name.startswith("hundred"):
        contrasts = [("dual_heatmap", "dual_economic"), *((a, b) for a in HUNDRED_ARMS[:4] for b in HUNDRED_ARMS[4:]),
                     *((a, b) for a in HUNDRED_ARMS[2:4] for b in HUNDRED_ARMS[:2])]
    if name.startswith("attribution"):
        contrasts = [("economic", "nearest"), ("nearest", "ALNS+"), ("economic", "ALNS+")]
    if name.startswith(("adaptcheck", "adaptive")):
        config = json.loads((HERE / "adaptive.json").read_text())
        methods, candidates = config["arms"], config["candidate_arms"]
        contrasts = [(a, b) for a in candidates for b in methods if b not in candidates or a == candidates[-1] and a != b]
    for n in SIZES:
        for candidate, ref in contrasts:
            for measure in METRICS:
                groups = defaultdict(list)
                for (case, seed, arm), r in cells.items():
                    if arm == candidate and r["N"] == n and r[measure] is not None:
                        base = cells[case, seed, ref][measure]
                        if base is not None:
                            groups[r["source"], case].append(r[measure] - base)
                if not groups:
                    continue
                source = {label: [fmean(v) for (s, _), v in groups.items() if s == label]
                          for label in sorted({s for s, _ in groups})}
                values = [fmean(v) for v in groups.values()]
                interval = (None, None)
                if min(map(len, source.values())) >= 2:
                    draws = [rng.choice(v, size=(10000, len(v)), replace=True).mean(axis=1) for v in source.values()]
                    interval = np.percentile(np.mean(draws, axis=0), [2.5, 97.5])
                effects.append(dict(N=n, measure=measure, candidate=candidate, reference=ref,
                                    delta_U=fmean(map(fmean, source.values())),
                                    GH_delta_U=fmean(source["GH"]) if "GH" in source else None,
                                    XLTW_delta_U=fmean(source["XLTW"]) if "XLTW" in source else None,
                                    wins=sum(x > .01 for x in values),
                                    ties=sum(abs(x) <= .01 for x in values), losses=sum(x < -.01 for x in values),
                                    lo_U=interval[0], hi_U=interval[1]))
    return effects


def methods(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["N"], row["time_policy"], row["arm"]].append(row)
    summary = []
    for (n, policy, arm), group in sorted(groups.items()):
        sources = sorted({r["source"] for r in group})
        row = dict(N=n, arm=arm, time_policy=policy, endpoints=len(group),
                   mothers=len({r["mother"] for r in group}), median_first_fleet_s=median(r["first_fleet_s"] for r in group),
                   median_construct_s=median(r["construct_s"] for r in group),
                   median_wall_s=median(r["wall_s"] for r in group),
                   stopped=sum(r["stop_reason"] == "plateau" for r in group),
                   reached_cap=sum(r["reached_cap"] is True for r in group))
        for metric in METRICS:
            values = [[r[metric] for r in group if r["source"] == source] for source in sources]
            row[metric] = fmean(map(fmean, values)) if all(u is not None for g in values for u in g) else None
        summary.append(row)
    return summary


def time_effects(rows):
    grouped = defaultdict(dict)
    for r in rows:
        key = (r["N"], r["arm"], r["source"], r["case"], r["seed"])
        grouped[key][r["time_policy"]] = r
    by_size = defaultdict(list)
    for (n, arm, source, case, seed), block in grouped.items():
        adaptive, fixed = block["adaptive"], block["fixed_long"]
        if adaptive["core"] != fixed["core"]:
            raise ValueError(f"Fixed and adaptive policies used different physical CPUs: {case} {seed} {arm}")
        by_size[n, arm].append(dict(source=source, delta_U=adaptive["terminal_U"] - fixed["terminal_U"],
                                    saved_s=fixed["wall_s"] - adaptive["wall_s"],
                                    stop_reason=adaptive["stop_reason"]))
    out = []
    for (n, arm), records in sorted(by_size.items()):
        by_source = {s: [r["delta_U"] for r in records if r["source"] == s] for s in ("GH", "XLTW")}
        all_values = [r["delta_U"] for r in records]
        out.append(dict(N=n, arm=arm, delta_U=fmean(map(fmean, by_source.values())),
                        GH_delta_U=fmean(by_source["GH"]), XLTW_delta_U=fmean(by_source["XLTW"]),
                        median_saved_s=median(r["saved_s"] for r in records),
                        plateau_stops=sum(r["stop_reason"] == "plateau" for r in records),
                        caps=sum(r["stop_reason"] == "wall_limit" for r in records),
                        wins=sum(u > .01 for u in all_values), ties=sum(abs(u) <= .01 for u in all_values),
                        losses=sum(u < -.01 for u in all_values)))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    args = p.parse_args()
    folder = HERE / args.name
    source = {r["case"]: r for r in json.loads((V2 / "external_scale01/panel.json").read_text())}
    rows, audit = check(load(folder), source, args.name)
    effects = [dict(time_policy=policy, **effect) for policy in sorted({r["time_policy"] for r in rows})
               for effect in aggregate([r for r in rows if r["time_policy"] == policy], args.name)]
    write_table(folder / "endpoints.csv", rows)
    if effects:
        write_table(folder / "effects.csv", effects)
    write_table(folder / "methods.csv", methods(rows))
    if args.name.startswith("adaptive"):
        write_table(folder / "time_effects.csv", time_effects(rows))
    (folder / "independent_audit.json").write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit))
    for n in SIZES:
        learned_arm = "screen_heatmap" if args.name.startswith("screen") else "heatmap"
        learned = [r for r in rows if r["N"] == n and r["arm"] == learned_arm]
        if learned:
            cols = [round(median(r[k] for r in learned), 3) for k in ("construct_s", "heatmap_s", "learned_slots")]
            print(n, "heatmap median construction, heatmap time, substituted slots", *cols)
        for effect in effects:
            if effect["N"] == n and effect["measure"] in ("construct_U", "U60") and effect["reference"] in (
                    "nearest", "economic", "screen_economic", "screen_heatmap", "economic_step", "ALNS+"):
                print(n, effect["time_policy"], effect["measure"], effect["candidate"], effect["reference"],
                      round(effect["delta_U"], 2), f"{effect['wins']}/{effect['ties']}/{effect['losses']}")


if __name__ == "__main__":
    main()
