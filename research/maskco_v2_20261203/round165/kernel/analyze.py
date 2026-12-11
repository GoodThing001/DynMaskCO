"""Replay accepted developments and report mother-paired effects of strict score reuse."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from itertools import takewhile
from pathlib import Path
from statistics import fmean, median
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "round163"))
from report import ProjectionTask, flatten, load, write_table

SEEDS = (73931, 73932)
REFERENCES = ("ALNS+", "current_v2", "v1", "NDS-Econ", "PyVRP-HGS")


def audit(folder, size=None):
    rows = json.loads((V2 / "external_scale01/panel.json").read_text())
    reference = folder.name.startswith("refs")
    sizes = {100,500,1000} if reference else {500} if folder.name == "medium01" else {100,1000}
    if size is not None:
        sizes = {size}
    cases = {r["case"]: r for r in rows if r["N"] in sizes}
    expected_arms = set(REFERENCES if reference else ("original", "reuse"))
    blocks, trajectory = defaultdict(dict), defaultdict(dict)
    counts = defaultdict(int)
    max_error = 0.
    def records():
        if size is None:
            yield from load(folder)
        else:
            for f in sorted(folder.glob(f"*_p{size}_*.json.gz")):
                with gzip.open(f, "rt") as stream:
                    yield json.load(stream)
    for record in records():
        case, seed, arm = (record[k] for k in ("case", "seed", "arm"))
        row = cases[case]
        if (seed not in SEEDS or arm not in expected_arms or arm in blocks[case, seed] or
                record["cap_s"] != 60 or any(row[k] != record[k] for k in ("N","case","mother","source"))):
            raise ValueError(f"Unregistered endpoint {case} {seed} {arm}")
        task = ProjectionTask(row)
        traces = [("accepted_states", record["history"], True)]
        second = record.get("restart_history", [])
        if bool(second) != (not reference and row["N"] == 100):
            raise ValueError("Wrong second start")
        if second:
            if second[0]["routes"] != row["initial_routes"] or second[0]["elapsed_s"] < 29.95:
                raise ValueError("Wrong independent nearest-neighbour fleet")
            traces.append(("restart_states", second, True))
        if arm == "ALNS+":
            traces.append(("alns_walk_states", record["alns_walk"], False))
        for key, events, monotone in traces:
            last_t, last_u = 0., -float("inf")
            for event in events:
                u = task.evaluate(event["routes"], audit=True)["net_benefit_U"]
                err = abs(u - event["U"])
                if err > 1e-6 or not last_t <= event["elapsed_s"] <= 60 or (monotone and u <= last_u):
                    raise ValueError(f"Independent replay failed at {case} {seed} {arm}")
                last_t, last_u = event["elapsed_s"], u
                max_error = max(max_error, err)
                counts[key] += 1
                counts["route_occurrences"] += len(event["routes"])
        history = record["history"]
        for t in (45,60):
            timed = next(e["U"] for e in reversed(history) if e["elapsed_s"] <= t)
            if timed != record["snapshots"][str(t)]:
                raise ValueError("Snapshot does not match accepted trace")
        if record["terminal_U"] != history[-1]["U"]:
            raise ValueError("Wrong strict terminal U")
        flat = flatten(record)
        flat["restarts"] = record["search"].get("restarts")
        terminal = record["terminal_score"]
        flat.update(vehicles=terminal["used_vehicles"], distance_km=terminal["distance_km"],
                    distance_cost_U=terminal["distance_km"] * row["config"]["money"]["distance_U_per_km"],
                    cooling_cost_U=terminal["refrigeration_cost_U"], quality_loss_U=terminal["quality_loss_value_U"])
        blocks[case, seed][arm] = flat
        if not reference:
            trajectory[case, seed][arm] = dict(first=history[0]["routes"],
                                                events=[(v["elapsed_s"],v["U"]) for v in history])
        elif history[0]["routes"] != row["initial_routes"]:
            raise ValueError("Reference used a different start from registered nearest fleet")
        counts["endpoints"] += 1
    if set(blocks) != {(case, s) for case in cases for s in SEEDS}:
        raise ValueError("Missing development blocks")
    for key, block in blocks.items():
        if set(block) != expected_arms or len({a["core"] for a in block.values()}) != 1:
            raise ValueError("Incomplete comparison or unmatched CPU")
        if not reference:
            old, new = (trajectory[key][a] for a in ("original","reuse"))
            if old["first"] != new["first"]:
                raise ValueError("Candidate changed the construction")
            prefix = sum(1 for _ in takewhile(lambda pair: abs(pair[0][1]-pair[1][1]) <= 1e-7,
                                              zip(old["events"], new["events"])))
            for arm, own, other in (("reuse",new,old),("original",old,new)):
                target = other["events"][-1][1]
                block[arm]["reached_other_final_s"] = next((t for t,u in own["events"] if u >= target-.01), None)
                own_target = own["events"][-1][1]
                block[arm]["reached_own_final_s"] = next(t for t,u in own["events"] if u >= own_target-.01)
                block[arm]["shared_incumbent_U_prefix"] = prefix
    independent = dict(**counts, max_error_U=max_error)
    return blocks, independent


def summarize(blocks, reference=False):
    rng = np.random.default_rng(73930)
    effects, mothers = [], []
    for n in sorted({next(iter(b.values()))["N"] for b in blocks.values()}):
        for control in (REFERENCES if reference else ("original",)):
            for metric in ("U45", "U60"):
                differences = defaultdict(list)
                for block in blocks.values():
                    current, base = block["reuse"], block[control]
                    if current["N"] != n:
                        continue
                    if current["core"] != base["core"]:
                        raise ValueError("Reference block used a different physical core")
                    differences[current["source"],current["mother"]].append(current[metric] - base[metric])
                strata = defaultdict(list)
                for (source, mother), values in differences.items():
                    value = fmean(values)
                    strata[source].append(value)
                    mothers.append(dict(N=n, reference=control, metric=metric, source=source, mother=mother, delta_U=value))
                flat = [v for values in strata.values() for v in values]
                draws = [rng.choice(values, size=(10000,len(values)), replace=True).mean(axis=1) for values in strata.values()]
                lo, hi = np.percentile(np.mean(draws, axis=0), [2.5,97.5])
                effects.append(dict(N=n, reference=control, metric=metric, delta_U=fmean(map(fmean,strata.values())),
                                    GH_delta_U=fmean(strata["GH"]), XLTW_delta_U=fmean(strata["XLTW"]),
                                    lower_U=float(lo), upper_U=float(hi),
                                    wins=sum(x>.01 for x in flat), ties=sum(abs(x)<=.01 for x in flat),
                                    losses=sum(x<-.01 for x in flat)))
    return effects, mothers


def factor_timings(folder):
    with (folder / "equivalence.csv").open() as stream:
        records = list(csv.DictReader(stream))
    arms = ("original", "buffers", "buffers_source", "buffers_skip", "reuse")
    output = []
    for n in (100,500,1000):
        group = [r for r in records if int(r["N"]) == n]
        if len({(r["case"],r["cutoff"],r["rep"]) for r in group}) != 128 or len(group) != 128:
            raise ValueError("Incomplete orthogonal microbenchmark")
        for arm in arms:
            original = sum(float(r["original_s"]) for r in group)
            total = sum(float(r[arm+"_s"]) for r in group)
            output.append(dict(N=n, arm=arm, matched_calls=len(group), total_s=total, speedup=original/total,
                               median_paired_speedup=median(float(r["original_s"])/float(r[arm+"_s"]) for r in group)))
    write_table(folder / "timing.csv", output)
    print(json.dumps(output))


def reference_report(folder, size):
    out = folder / f"n{size}"
    out.mkdir(exist_ok=True)
    blocks, independent = audit(folder, size)
    write_table(out / "endpoints.csv", [row for b in blocks.values() for row in b.values()])
    with (HERE / ("medium01" if size==500 else "scales01") / "endpoints.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["arm"] == "reuse" and int(r["N"]) == size:
                blocks[r["case"], int(r["seed"])]["reuse"] = dict(r, N=size, core=int(r["core"]),
                                                                  U45=float(r["U45"]), U60=float(r["U60"]))
    effects, mothers = summarize(blocks, True)
    write_table(out / "effects.csv", effects)
    write_table(out / "mothers.csv", mothers)
    (out / "independent_audit.json").write_text(json.dumps(independent, indent=2))
    print(json.dumps(independent))


def combine_references(folder):
    scopes = [folder / f"n{n}" for n in (100,500,1000)]
    for out in scopes:
        if not (out / "independent_audit.json").exists():
            reference_report(folder, int(out.name[1:]))
    for name in ("endpoints.csv", "effects.csv", "mothers.csv"):
        rows = []
        for out in scopes:
            with (out / name).open() as f:
                rows.extend(csv.DictReader(f))
        write_table(folder / name, rows)
    counts = defaultdict(int)
    for out in scopes:
        for field, value in json.loads((out / "independent_audit.json").read_text()).items():
            if field == "max_error_U":
                counts[field] = max(counts[field], value)
            else:
                counts[field] += value
    (folder / "independent_audit.json").write_text(json.dumps(counts, indent=2))
    print(json.dumps(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=("medium01","scales01","refs02","factor01"))
    parser.add_argument("--size", type=int, choices=(100,500,1000))
    args = parser.parse_args()
    folder = HERE / args.batch
    if args.batch == "factor01":
        factor_timings(folder)
        return
    if args.batch == "refs02":
        if args.size:
            reference_report(folder, args.size)
        else:
            combine_references(folder)
        return
    blocks, independent = audit(folder)
    write_table(folder / "endpoints.csv", [row for b in blocks.values() for row in b.values()])
    (folder / "independent_audit.json").write_text(json.dumps(independent, indent=2))
    effects, mothers = summarize(blocks)
    write_table(folder / "effects.csv", effects)
    write_table(folder / "mothers.csv", mothers)
    if not args.batch.startswith("refs"):
        decomposition = []
        for b in blocks.values():
            old, new = b["original"], b["reuse"]
            components = {k:old[k] - new[k] for k in ("distance_cost_U","cooling_cost_U","quality_loss_U")}
            du = new["U60"] - old["U60"]
            if abs(du - sum(components.values())) > 1e-6:
                raise ValueError("Terminal cost components do not explain net benefit")
            decomposition.append(dict(N=new["N"], source=new["source"], mother=new["mother"], seed=new["seed"],
                                      delta_U=du, saved_distance_cost_U=components["distance_cost_U"],
                                      saved_cooling_cost_U=components["cooling_cost_U"],
                                      saved_quality_loss_U=components["quality_loss_U"],
                                      delta_vehicles=new["vehicles"]-old["vehicles"]))
        write_table(folder / "cost_effects.csv", decomposition)
        with (folder / "equivalence.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        timing = {}
        for n in {int(v["N"]) for v in rows}:
            chosen = [r for r in rows if int(r["N"]) == n]
            if len(chosen) != 128 or len({(r["case"],r["cutoff"],r["rep"]) for r in chosen}) != 128:
                raise ValueError("Incomplete same-parent experiment")
            timing[n] = dict(parents_times_orders=len(chosen), improved=sum(int(v["moved"]) for v in chosen),
                             original_s=sum(float(r["original_s"]) for r in chosen),
                             reuse_s=sum(float(r["reuse_s"]) for r in chosen),
                             paired_median_speedup=median(float(r["original_s"])/float(r["reuse_s"]) for r in chosen))
        (folder / "timing.json").write_text(json.dumps(timing, indent=2))
    print(json.dumps(independent))
    print(json.dumps(effects))


if __name__ == "__main__":
    main()
