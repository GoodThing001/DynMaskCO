"""Replay fresh-mother routes and report paired, mother-level effects."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
SCRIPTS = V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"
sys.path[:0] = list(map(str, (V2 / "round153", V2 / "round142", V2 / "round163", SCRIPTS)))
from native_size import ProjectionTask
from convergence import Plateau
from verify import ADAPTIVE_BATCHES,matrix
import verify


def audit_block(args):
    folder, row, seed, pairs = args
    task = ProjectionTask(row)
    records, counts = [], Counter()
    err = 0.
    economic_open = None
    prices = {}
    for arm, kind in pairs:
        suffix = "" if folder.name == "learn01" else "_" + kind
        path = folder / f"{row['case']}_{seed}_{arm}{suffix}.json.gz"
        with gzip.open(path, "rt") as f:
            rec = json.load(f)
        if any(rec[k] != row[k] for k in ("case","N","mother","source")) or (rec["arm"], rec["seed"], rec["time_policy"]) != (arm, seed, kind):
            raise ValueError(f"Endpoint identity differs: {path.name}")
        cap = 60 if kind == "fixed" else 180
        if rec["cap_s"] != cap or len(rec["core"]) != 1:
            raise ValueError("Clock cap or physical-core assignment differs")
        h = rec["history"]
        conv = rec.get("convergence")
        cutoff = (conv["stop_window_s"] if conv else None) or cap
        if kind == "adaptive":
            replay = Plateau(0., cap, row["N"] * .1)
            if conv["plateau_windows"]:
                replay.check(conv["plateau_windows"][-1]["end_s"], h)
            if replay.stop_s != conv["stop_window_s"] or replay.windows != conv["plateau_windows"]:
                raise ValueError("Plateau stopping did not replay")
        traces = [("accepted", h, True)]
        if rec.get("alns_walk"):
            traces.append(("alns_walk", rec["alns_walk"], False))
        if rec.get("restart_history"):
            second = rec["restart_history"]
            if row["N"] != 100 or second[0]["routes"] != row["initial_routes"] or second[0]["elapsed_s"] < 29.95:
                raise ValueError("Second raw construction did not match the registered policy")
            traces.append(("restart", second, True))
        for phase in rec.get("phases", []):
            if phase["history"][-1]["elapsed_s"] > phase["cap"]:
                raise ValueError("Portfolio accepted a route after its stage budget")
            traces.append(("phase",phase["history"],True))
        if arm in ("v1","current_v2","ALNS+","cached_ALNS","PyVRP-HGS","NDS-Econ","nearest_start"):
            if h[0]["routes"] != row["initial_routes"]:
                raise ValueError("Raw nearest fleet differs from admission")
        elif arm not in ("heatmap_start","permuted_heat"):
            if economic_open is None:
                economic_open = h[0]["routes"]
            elif h[0]["routes"] != economic_open:
                raise ValueError("Paired economic opening changed")
        for key, events, increasing in traces:
            t, u = 0., -float("inf")
            trace_limit = cap if key == "alns_walk" else cutoff
            for e in events:
                val = task.evaluate(e["routes"], audit=True)["net_benefit_U"]
                delta = abs(val - e["U"])
                if delta > 1e-6 or not t <= e["elapsed_s"] <= trace_limit or (increasing and val <= u):
                    raise ValueError(f"Clock or strict replay failure at {path.name}/{key}")
                err = max(delta, err)
                t, u = e["elapsed_s"], val
                counts[key] += 1
                counts["route_occurrences"] += len(e["routes"])
        snapshots = {t:next(e["U"] for e in reversed(h) if e["elapsed_s"] <= t) for t in (45,60)}
        if h[-1]["U"] != rec["terminal_U"] or any(snapshots[t] != rec["snapshots"][str(t)] for t in snapshots):
            raise ValueError("Reported endpoint differs from accepted fleet")
        score = task.evaluate(h[-1]["routes"], audit=True)
        stats = rec.get("construct_stats") or {}
        prices[arm] = stats.get("candidates")
        records.append(dict(case=row["case"], mother=row["mother"], source=row["source"], N=row["N"], seed=seed,
                            arm=arm, kind=kind, core=rec["core"][0], start_U=h[0]["U"], start_s=rec["construct_s"],
                            U45=snapshots[45], U60=snapshots[60], end_U=score["net_benefit_U"],
                            shared_setup_s=rec.get("shared_setup_s"),
                            selected_s=h[-1]["elapsed_s"], wall_s=rec["wall_s"], stop_s=cutoff,
                            reason=conv["stop_reason"] if conv else "fixed", vehicles=score["used_vehicles"],
                            accepted_improvements=len(h)-1, solver_iterations=rec["search"].get("iterations"),
                            forwards=rec["search"].get("forwards"), learned_proposals=rec["search"].get("learned_proposals"),
                            quality_loss=score["quality_loss_value_U"], distance=score["distance_km"],
                            distance_cost=score["distance_km"] * task.c["money"]["distance_U_per_km"],
                            loss_cost=score["equivalent_loss_cost_U"],
                            cold=score["refrigeration_cost_U"], heat_s=stats.get("heatmap_s", 0),
                            prices=prices[arm], restarts=rec["search"].get("restarts"),
                            selection_s=rec["search"].get("selection_s"),
                            selection_calls=rec["search"].get("selection_calls")))
    if len({r["core"] for r in records}) != 1:
        raise ValueError("Arms in a paired block used different cores")
    if "heatmap_start" in prices and (not prices["heatmap_start"] or prices["heatmap_start"] != prices.get("economic",prices.get("reuse"))):
        raise ValueError("Economic and heatmap openings priced different numbers of candidates")
    if "permuted_heat" in prices and prices["permuted_heat"] != prices["heatmap_start"]:
        raise ValueError("Permuted and original heatmaps priced different numbers of candidates")
    return records, counts, err


def effect(a, left, right, field):
    keys = ["source", "mother", "seed"]
    cols = ["arm","kind"]
    pivot = a.pivot(index=keys, columns=cols, values=field)
    diff = (pivot[left] - pivot[right]).groupby(["source","mother"]).mean()
    strata = [d.to_numpy() for _,d in diff.groupby("source")]
    rng = np.random.default_rng(73980)
    sample = np.stack([rng.choice(values, (10000,len(values)), replace=True).mean(axis=1) for values in strata]).mean(axis=0)
    lo, hi = np.quantile(sample, [.025,.975])
    return dict(N=int(a.N.iloc[0]), metric=field, left="/".join(left), right="/".join(right),
                mean=float(diff.groupby("source").mean().mean()), lo=lo, hi=hi, wins=int((diff > .01).sum()),
                ties=int((abs(diff) <= .01).sum()), losses=int((diff < -.01).sum()), **diff.groupby("source").mean().to_dict())


def main(batch):
    study = HERE.parent / "field" if batch in ("field01","fieldadaptive01") else HERE
    if batch=="heat100_01":
        study=HERE.parent/"heat100"
    verify.HERE = study
    folder = study / batch
    work = matrix(batch)
    expected = sum(len(pairs) for r,s,pairs in work)
    if len(list(folder.glob("*.json.gz"))) != expected or json.loads((folder / "receipt.json").read_text())["exit"] != "0":
        raise ValueError("Incomplete received batch")
    rows, counts, max_err = [], Counter(), 0.
    workers = int(os.environ.get("MASKCO_AUDIT_WORKERS","2"))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for output, tally, err in pool.map(audit_block, ((folder, *x) for x in work)):
            rows.extend(output)
            counts.update(tally)
            max_err = max(max_err, err)
    a = pd.DataFrame(rows)
    a.to_csv(folder / "endpoints.csv", index=False)
    groups = ["N","arm","kind"]
    columns = ["start_U","start_s","U45","U60","end_U","wall_s","stop_s","quality_loss","distance","cold","vehicles","heat_s"]
    means = a.groupby(groups + ["source","mother"])[columns].mean().groupby(groups + ["source"]).mean().groupby(groups).mean()
    means.to_csv(folder / "methods.csv")
    effects = []
    for n, sub in a.groupby("N"):
        variants = sorted(set(zip(sub.arm, sub.kind)))
        for left in variants:
            for right in variants:
                if left == right:
                    continue
                if batch in ADAPTIVE_BATCHES and left[0] != right[0] and left[1] != right[1]:
                    continue
                fields = ("U60","end_U","wall_s","stop_s") if batch in ADAPTIVE_BATCHES else ("start_U","U45","U60","end_U")
                for field in fields:
                    effects.append(effect(sub, left, right, field))
    pd.DataFrame(effects).to_csv(folder / "effects.csv", index=False)
    components = []
    for n, sub in a.groupby("N"):
        method_names = sorted(set(zip(sub.arm,sub.kind)))
        for left in method_names:
            for right in method_names:
                if left == right or (batch in ADAPTIVE_BATCHES and left[1] != right[1]):
                    continue
                keys = ["source","mother"]
                def av(pair):
                    return sub[(sub.arm==pair[0]) & (sub.kind==pair[1])].groupby(keys)[
                        ["quality_loss","distance_cost","cold","vehicles","end_U","loss_cost"]].mean()
                l, r = av(left), av(right)
                delta = r - l
                gain = -delta.end_U
                check = delta.quality_loss + delta.distance_cost + delta.cold
                if np.max(np.abs(check - gain)) > 1e-5:
                    raise ValueError("Operating cost and quality savings do not reconcile to benefit")
                components.append(dict(N=n,left="/".join(left),right="/".join(right),
                        mean_gain_U=gain.mean(), quality_saved_U=delta.quality_loss.mean(),
                        distance_saved_U=delta.distance_cost.mean(), cold_saved_U=delta.cold.mean(),
                        vehicles_added=-delta.vehicles.mean(),
                        relative_loss_reduction_pct=(100*gain/r.loss_cost).mean()))
    pd.DataFrame(components).to_csv(folder / "cost_effects.csv", index=False)
    (folder / "audit.json").write_text(json.dumps(dict(counts=counts, endpoints=len(a), max_error_U=max_err), indent=2))
    print(batch, len(a), dict(counts), max_err)


if __name__ == "__main__":
    main(sys.argv[1])
