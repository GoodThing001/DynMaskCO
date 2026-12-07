"""Compare auditable early acceptance with strict batched pair-tail search."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / folder) for folder in ("round73", "round81", "round63", "round48")]
from feasible_frontier import screened
from freight_full import FreightPanel, development_entries
from gh_full import GHPanel, enrollment
from scale_search import core, new_exact

EPS = 1e-6
BUDGET = 1.2
ARMS = ("batch16", "first_exact", "cert_early")
SOURCES = ("VRPPDL", "XTW", "GH")


def archives():
    result = []
    inputs = (
        ("VRPPDL", 200, 73, 30, sorted(development_entries()), (72319,), "alns45_bound_tail.json",
         FreightPanel(ROOT / "round70/admission01")),
        ("XTW", 500, 68, 18, sorted(case for case, size, _ in core.schedule() if size == 500),
         (72318, 72319, 72320), "pair.json", core.ExposedP10()),
        ("GH", 500, 81, 15, sorted(enrollment()), (72319,), "pair.json",
         GHPanel(ROOT / "round79/admission01")),
    )
    for source, size, round_no, endpoints, cases, seeds, arm, panel in inputs:
        root = ROOT / f"round{round_no}" / "actual01"
        receipt = core.read(root / "complete.json")
        if (receipt["status"], receipt["endpoints"]) != ("COMPLETE", endpoints):
            raise ValueError(f"Required full actual archive is incomplete: {root}")
        for case in cases:
            for seed in seeds:
                folder = f"{case}_{seed}" if source == "XTW" else case
                path = root / folder / arm
                record = core.read(path)
                if (record["case"], record["N"], record["seed"], record["seconds"], record["actual_alns_rerun"]) != (
                    case, size, seed, 60.0, True
                ):
                    raise ValueError(f"Unexpected archived branch at {path}")
                state = record["single_terminal"]
                base = dict(U=state["U"], routes=tuple(map(tuple, state["routes"])), global_elapsed_s=0.0)
                result.append(dict(source=source, case=case, size=size, seed=seed,
                                   donor=str(path.relative_to(ROOT)), identity=record["identity"],
                                   panel=panel, base=base))
    return result


def frontier(task, routes):
    edits, scores = screened(task, routes)
    order = core.np.argsort(-scores, kind="stable")
    return edits, scores, order


def giant_order(routes, edit):
    i, j, k, l = map(int, edit)
    edited = list(routes)
    edited[i] = routes[i][:k] + routes[j][l:]
    edited[j] = routes[j][:l] + routes[i][k:]
    return tuple(node for route in edited for node in route)


def tail(task, parent, exact, mode, start, deadline):
    selected = parent
    history = []
    checked = late = certified = early = builds = 0
    frontier_s = 0.0
    while perf_counter() < deadline:
        routes = tuple(map(tuple, selected["routes"]))
        began = perf_counter()
        edits, scores, ranks = frontier(task, routes)
        frontier_s += perf_counter() - began
        builds += 1
        taken = False
        for left in range(0, len(ranks), 16):
            best = None
            for index in ranks[left:left + 16]:
                order = giant_order(routes, edits[index])
                if perf_counter() >= deadline:
                    break
                candidate = exact(task, order)
                checked += 1
                at = perf_counter()
                if at > deadline:
                    late += 1
                    break
                local = float(scores[index])
                positive = local > EPS
                strict_gain = candidate["strict_U"] - selected["U"]
                if positive:
                    certified += 1
                    if strict_gain + EPS < local:
                        raise ValueError("Feasible local reconstruction failed the global strict lower bound")
                if strict_gain <= EPS:
                    continue
                immediate = mode == "first_exact" or (mode == "cert_early" and positive)
                if immediate or best is None or candidate["strict_U"] > best["U"] + EPS:
                    best = dict(U=candidate["strict_U"], routes=candidate["routes"], global_elapsed_s=at-start,
                                local_gain_U=local if core.np.isfinite(local) else None, early=immediate)
                if immediate:
                    break
            if best is not None:
                selected = best
                history.append(best)
                early += int(best["early"])
                taken = True
                break
            if perf_counter() >= deadline:
                break
        if not taken:
            break
    return dict(best=selected, history=history, calls=checked, late=late, certified_evals=certified,
                early_accepts=early, batch_accepts=len(history)-early, frontier_builds=builds,
                frontier_s=frontier_s)


def strict_audit(task, history):
    max_error = 0.0
    previous_t = 0.0
    previous_u = float("-inf")
    for event in history:
        price = task.evaluate(event["routes"], audit=True)
        error = abs(price["net_benefit_U"] - event["U"])
        max_error = max(error, max_error)
        at = event["global_elapsed_s"]
        if not price["independently_audited"] or error > EPS or not previous_t <= at <= BUDGET or event["U"] < previous_u-EPS:
            raise ValueError("Accepted state failed original task, objective, or cutoff audit")
        previous_t, previous_u = at, event["U"]
    return max_error


def run_arm(row, mode):
    panel, base, case, size = (row[name] for name in ("panel", "base", "case", "size"))
    task, _, _ = panel.task(case, size)
    if task.identity() != row["identity"]:
        raise ValueError(f"Archived task identity changed for {case}")
    exact = new_exact()
    with core.operation_scope(task):
        start = perf_counter()
        result = tail(task, base, exact, mode, start, start+BUDGET)
        result["wall_s"] = perf_counter() - start
    independent, _, _ = panel.task(case, size)
    states = [base, *result["history"], result["best"]]
    with core.operation_scope(independent):
        result["max_error_U"] = strict_audit(independent, states)
    result["audits"] = len(states)
    result["gain_U"] = result["best"]["U"] - base["U"]
    return result


def report_source(rows):
    mothers = []
    for case in sorted({r["case"] for r in rows}):
        group = [r for r in rows if r["case"] == case]
        means = {mode: fmean(r["arms"][mode]["gain_U"] for r in group) for mode in ARMS}
        mothers.append(dict(case=case, seeds=len(group), gain_U=means,
                            cert_over_batch_U=means["cert_early"]-means["batch16"],
                            cert_over_first_U=means["cert_early"]-means["first_exact"]))
    means = {mode: fmean(r["gain_U"][mode] for r in mothers) for mode in ARMS}
    average = {mode: {metric: fmean(r["arms"][mode][metric] for r in rows)
                      for metric in ("calls", "late", "certified_evals", "early_accepts", "batch_accepts",
                                     "frontier_builds", "frontier_s", "wall_s")} for mode in ARMS}
    contrasts = {}
    for baseline, key in (("batch16", "cert_over_batch_U"), ("first_exact", "cert_over_first_U")):
        contrasts[baseline] = dict(delta_U=means["cert_early"]-means[baseline],
                                   wins=sum(r[key] > EPS for r in mothers),
                                   ties=sum(abs(r[key]) <= EPS for r in mothers),
                                   losses=sum(r[key] < -EPS for r in mothers))
    return dict(parents=len(rows), mothers=len(mothers), gain_U=means, contrasts=contrasts,
                mean_work_by_endpoint=average, case_rows=mothers)


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    started = perf_counter()
    donors = archives()
    output.mkdir(parents=True, exist_ok=False)
    warm_start = perf_counter()
    row = donors[0]
    task, _, _ = row["panel"].task(row["case"], row["size"])
    with core.operation_scope(task):
        edits, _, ranks = frontier(task, row["base"]["routes"])
        if len(ranks):
            new_exact()(task,giant_order(row["base"]["routes"], edits[ranks[0]]))
    warm_s = perf_counter() - warm_start
    core.write(output / "plan.json", dict(cpu=cpu, budget_s=BUDGET, parents=len(donors), arms=ARMS, warm_s=warm_s))
    rows = []
    for i, donor in enumerate(donors):
        modes = core.np.random.default_rng([72419,i]).permutation(ARMS).tolist()
        arms = {mode: run_arm(donor, mode) for mode in modes}
        row = {key: val for key,val in donor.items() if key not in ("panel","identity")}
        row.update(order=modes, arms=arms)
        core.write(output / f"{row['case']}_{row['seed']}.json",row)
        rows.append(row)
        print(row["source"], row["case"], row["seed"],
              {mode: round(arms[mode]["gain_U"],6) for mode in ARMS}, flush=True)
    report = {source: report_source([r for r in rows if r["source"] == source]) for source in SOURCES}
    total = report_source(rows)
    per_source = [[x["delta_U"] for x in report[source]["contrasts"].values()] for source in SOURCES]
    gate = (min(x["delta_U"] for x in total["contrasts"].values()) >= 0.2-EPS
            and all(min(values) >= -EPS for values in per_source)
            and sum(min(values) > EPS for values in per_source) >= 2)
    summary = dict(status="COMPLETE", cpu=cpu, budget_s=BUDGET, endpoints=len(rows)*len(ARMS),
                   audits=sum(a["audits"] for r in rows for a in r["arms"].values()),
                   max_audit_error_U=max(a["max_error_U"] for r in rows for a in r["arms"].values()),
                   warm_s=warm_s, wall_s=perf_counter()-started, gate=gate, by_source=report, all=total)
    core.write(output / "summary.json",summary)
    print({source: value["contrasts"] for source,value in report.items()}, total["contrasts"], gate, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output,args.cpu)
