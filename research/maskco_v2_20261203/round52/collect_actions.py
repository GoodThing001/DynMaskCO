"""Collect matched timed operator gains on the registered development parent states."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import os
from pathlib import Path
import shutil
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / folder) for folder in ("round50", "data", "round19")]
from online_tail import core, local_scores, new_exact, np, proposals, tail
from exposed_external import ExposedExternalTask, exposed_cases
from external_staged import operation_scope as external_scope

read, write = core.read, core.write
ARMS = ("relocation", "macro")
BUDGETS = (0.3, 1.2)
EPS = 1e-6
ORDER_SEED = 72381


def registry():
    jobs = []
    freight = ROOT / "round18/certified_online01"
    for case in sorted(row["case"] for row in read(freight / "plan.json")["blocks"] if row["seed"] == 72319):
        jobs.append(("freight", case, 100))
    jobs += [("external", case, 100) for case in sorted(exposed_cases())]
    jobs += [("scale", case, size) for case, size, _ in core.schedule()]
    if len(jobs) != 43 or len(set(jobs)) != len(jobs):
        raise ValueError("Expected the registered 43 instance projections")
    return jobs


def records(kind, case, size, panel):
    if kind == "freight":
        path = ROOT / "round18/certified_online01" / f"{case}_72319/bound_only.json"
        archived = read(path)
        block = read(path.parent / "plan.json")
        donor = ROOT / block["common"]["source"]
        handoff = archived["common_handoff"]
        prefix = archived["charged_prefix_s"]
        task = core.staged.FreightDevTask(case)
        source, geometry = "VRPPDL", task.ins["geometry_sha256"]
        identity = block["identity"]
        scope = nullcontext()
    elif kind == "external":
        path = ROOT / "round19/external_staged_online01" / case / "bound_only.json"
        archived = read(path)
        donor = path
        handoff = archived["handoff"]
        prefix = archived["phase_one"]["global_elapsed_s"]
        task = ExposedExternalTask(case)
        source, geometry = {"PDPCDPG-D100": "PDPCDPG", "XTW-p100": "XTW", "GH-p100": "GH"}[archived["source"]], task.ins["geometry_sha256"]
        identity = archived["identity"]
        scope = external_scope(task)
    else:
        path = ROOT / "round48/online01" / core.key(case, size) / "fast_bound.json"
        archived = read(path)
        common = archived["common"]
        donor = ROOT / common["donor"]
        prefix, handoff = common["charged_prefix_s"], common["handoff"]
        task, _, _ = panel.task(case, size)
        source, geometry = "XTW", case
        identity = common["identity"]
        scope = core.operation_scope(task)
    donor_phase = read(donor)["phase_one"]
    last = donor_phase["history"][-1]
    if task.identity() != identity or (last["routes"], last["score"]["net_benefit_U"]) != (handoff["routes"], handoff["U"]) or (
        donor_phase["failure"] or not donor_phase["selected_incumbent_in_budget"] or archived["selected_s"] > 60
        or archived["arm"] != ("fast_bound" if kind == "scale" else "bound_only")
    ):
        raise ValueError(f"Parent provenance differs at {case}/{size}")
    history = [(row["global_elapsed_s"], row["score"]["net_benefit_U"]) for row in donor_phase["history"]]
    terminal = archived["refinement"]
    terminal_history = history + [(row["global_elapsed_s"], row["U"]) for row in terminal["history"]]
    finish = archived.get("charged_finish_s", archived.get("search_finished_s"))
    terminal_time = min(60., finish)
    chosen = terminal["history"][-1] if terminal["history"] else handoff
    if (chosen["routes"], chosen["U"]) != (archived["routes"], archived["U"]):
        raise ValueError("Archived terminal is not the last accepted relocation state")
    return task, scope, source, geometry, archived["seed"], [
        ("handoff", handoff["routes"], handoff["U"], donor, history, prefix, False),
        ("terminal", archived["routes"], archived["U"], path, terminal_history, terminal_time,
         terminal["stop_reason"] == "neighborhood_exhausted"),
    ]


def describe_parent(task, routes, size, value, history, decision_time, exhausted):
    capacity = task.c["routing"]["capacity_kg"]
    customer_rows = task.ins["nodes"]
    load = np.asarray([sum(customer_rows[u][3] for u in r) / capacity for r in routes])
    length = np.asarray([len(r) for r in routes])
    margin = [(stop["quality"] - task.model.minimum) / (1 - task.model.minimum)
              for route in routes for stop in task.route(route).stops]
    cutoff = decision_time - 5.
    previous = max((u for t, u in history if t <= cutoff + EPS), default=history[0][1])
    return dict(routes_per_100=100 * len(routes) / size, route_load_mean=float(load.mean()),
                route_load_std=float(load.std()), route_length_mean=float(length.mean()),
                route_length_std=float(length.std()), route_length_max=int(length.max()),
                mean_quality_margin=fmean(margin), recent_gain_per_customer=(value - previous) / size,
                recent_acceptance_count=sum(cutoff < t <= decision_time + EPS for t, _ in history[1:]),
                prior_frontier_exhausted=bool(exhausted))


def macro_search(task, parent, exact, start, deadline):
    import online_tail

    screens, screened_routes = [], []

    def tracked(task, routes, method):
        opened = perf_counter()
        cuts = [len(route) - 1 for route in routes]
        total = (sum(cuts)**2 - sum(cut**2 for cut in cuts)) // 2
        counts = dict(available=total, yielded=0, evaluated=0, ranking_s=0., exhausted=False)
        screens.append(counts)
        screened_routes.append(routes)
        iterator = proposals(task, routes, method)
        first = next(iterator, None)
        counts["ranking_s"] = perf_counter() - opened
        if first is not None:
            counts["yielded"] += 1
            yield first
            for order in iterator:
                counts["yielded"] += 1
                yield order
        counts["exhausted"] = True

    selected, history = parent, []
    reference_calls = 0
    late_reference = 0
    if perf_counter() < deadline:
        row = exact(task, tuple(node for r in parent["routes"] for node in r))
        completed = perf_counter()
        reference_calls = 1
        late_reference = int(completed > deadline)
        if not late_reference and row["strict_U"] > parent["U"] + core.staged.TOLERANCE:
            selected = dict(U=row["strict_U"], routes=row["routes"], global_elapsed_s=completed - start, origin="unedited")
            history.append(selected)
    def count_candidate(task, order):
        row = exact(task, order)
        screens[-1]["evaluated"] += 1
        return row

    with patch.object(online_tail, "proposals", tracked):
        selected, moves, calls, late = tail(task, selected, "tail_economic", count_candidate, start, deadline)
    history.extend(moves)
    for state in screens:
        state["timely"] = state["evaluated"]
    if late:
        screens[-1]["timely"] -= late
    present = bool(screens and screened_routes[-1] == tuple(map(tuple, selected["routes"])))
    remaining = screens[-1]["available"] - screens[-1]["timely"] if present else None
    exhausted = present and screens[-1]["exhausted"] and remaining == 0
    return selected, history, dict(candidate_calls=calls, timely_calls=calls-late, late_calls=late+late_reference,
        frontier_exhausted=exhausted, frontier_remaining=remaining,
        stop_reason="neighborhood_exhausted" if exhausted else "deadline",
        reference_calls=reference_calls, ranking_s=sum(row["ranking_s"] for row in screens), states=screens)


def branch(task, kind, routes, value, arm, budget, seed):
    task.route.cache_clear()
    exact = new_exact()
    core.staged.SEED = seed
    parent = dict(U=value, routes=routes, global_elapsed_s=0.0, origin="parent")
    if arm == "macro":
        start = perf_counter()
        selected, history, counts = macro_search(task, parent, exact, start, start + budget)
        wall = perf_counter() - start
    else:
        attempted_routes = []

        def provider(task, routes, model, policy, timing, rng):
            attempted_routes.append(tuple(map(tuple, routes)))
            return core.PartitionCandidates(task,routes,model,policy,timing,rng)

        with patch.object(core.staged, "StateCandidates", provider), patch.object(core.staged, "exact", exact):
            start = perf_counter()
            deadline = start + budget
            if kind == "scale":
                generator = core.SparseNeighborhood(task, seed)
                with patch.object(core.state_search, "neighborhood", generator):
                    refinement = core.staged.refine(task, routes, value, None, "hybrid", start, deadline)
            else:
                refinement = core.staged.refine(task, routes, value, None, "hybrid", start, deadline)
            wall = perf_counter() - start
        history = refinement["history"]
        selected = history[-1] if history else parent
        calls, states = refinement["calls"], refinement["states"]
        last = states[-1] if states else None
        present = bool(last and last["available"] and attempted_routes and attempted_routes[-1] == tuple(map(tuple, selected["routes"])))
        remaining = last["available"] - last["timely"] if present else None
        counts = dict(candidate_calls=calls["candidate_calls"], timely_calls=sum(s["timely"] for s in states),
                      late_calls=calls["late_calls"], frontier_exhausted=refinement["stop_reason"]=="neighborhood_exhausted",
                      frontier_remaining=remaining, stop_reason=refinement["stop_reason"], reference_calls=calls["reference_calls"],
                      states=states, timing=refinement["timing"])
    last_t, last_u = 0., value
    for item in history or (selected,):
        audited = task.evaluate(item["routes"], audit=True)
        if abs(audited["net_benefit_U"] - item["U"]) > EPS or not audited["independently_audited"] or (
            not last_t <= item["global_elapsed_s"] <= budget or item["U"] < last_u + (core.staged.TOLERANCE if history else -EPS)
        ):
            raise ValueError("Accepted incumbent disagrees with the qualified clock or independent evaluation")
        last_t, last_u = item["global_elapsed_s"], item["U"]
    return dict(**counts, gain_U=selected["U"] - value, U=selected["U"], routes=selected["routes"],
                selected_s=selected["global_elapsed_s"], wall_s=wall, accepted_count=len(history), history=history)


def lane(output, cpu, indices):
    core.psutil.Process().cpu_affinity([cpu])
    entries = registry()
    panel = core.ExposedP10() if any(entries[i][0] == "scale" for i in indices) else None
    warm = core.JitOptions(core.staged.FreightDevTask(entries[0][1]))
    started = perf_counter()
    core.local_split_value(warm.nodes, warm.distances, warm.params, np.asarray([1,2], dtype=np.int32))
    local_scores(warm.nodes, warm.distances, warm.params, np.asarray([1,2,3,4], dtype=np.int32),
                 np.asarray([[0,1,1,1]], dtype=np.int32), np.asarray([0,2,4], dtype=np.int32), np.zeros(2))
    write(output / f"warm_cpu{cpu}.json", dict(cpu=cpu, wall_s=perf_counter()-started))
    for index in indices:
        kind, case, size = entries[index]
        task, scope, source, geometry, seed, parents = records(kind, case, size, panel)
        with scope:
            for phase, parent, value, path, history, moment, exhausted in parents:
                routes = tuple(map(tuple, parent))
                observed = task.evaluate(routes, audit=True)
                if not observed["independently_audited"] or abs(observed["net_benefit_U"]-value)>EPS:
                    raise ValueError("Paired starting state differs from original strict audit")
                parent_id=f"{case}_N{size}_{phase}"
                features = describe_parent(task, routes, size, value, history, moment, exhausted)
                order = [(b,a) for b in BUDGETS for a in ARMS]
                np.random.default_rng([ORDER_SEED,index,int(phase=="terminal")]).shuffle(order)
                results = {(b,a):branch(task, kind, routes, value, a, b, seed) for b,a in order}
                rows = []
                for budget in BUDGETS:
                    rel, mac = (results[budget,a] for a in ARMS)
                    rows.append(dict(parent_id=parent_id, case=case, geometry=geometry, source=source, N=size,
                        phase=phase, budget_s=budget, parent_U=value, parent_routes=routes, source_seed=seed,
                        seed=seed, cpu=cpu, source_parent=path.relative_to(ROOT).as_posix(), features=features,
                        parent_decision_time_s=moment, arm_order=order, relocation=rel, macro=mac,
                        macro_minus_relocation_U=mac["gain_U"]-rel["gain_U"]))
                write(output / f"{parent_id}.json", rows)
        print(case, size, flush=True)


def worker(output, cpu, indices):
    with (output / f"cpu{cpu}.log").open("x", encoding="utf-8") as handle:
        subprocess.run([sys.executable,"-B","-X","utf8",str(Path(__file__).resolve()),"--output",str(output),
                        "--lane",str(cpu),*map(str,indices)], stdout=handle, stderr=subprocess.STDOUT, check=True)


def controls(rows):
    summary = {}
    for key, matches in (("all", rows), *( (source, [r for r in rows if r["source"]==source])
            for source in sorted({r["source"] for r in rows}) )):
        buckets=defaultdict(list)
        for row in matches:
            buckets[row["geometry"]].append(row)
        metrics = []
        for bucket in buckets.values():
            gains = defaultdict(list)
            for r in bucket:
                rel, mac = r["relocation"]["gain_U"], r["macro"]["gain_U"]
                gains["always_relocation"].append(rel)
                gains["always_macro"].append(mac)
                gains["terminal_switch"].append(mac if r["phase"]=="terminal" else rel)
                gains["frontier_exhausted_switch"].append(mac if r["features"]["prior_frontier_exhausted"] else rel)
                gains["no_recent_improvement_switch"].append(mac if r["features"]["recent_acceptance_count"]==0 else rel)
                gains["oracle"].append(max(rel,mac))
            metrics.append({k:fmean(v) for k,v in gains.items()})
        summary[key]=dict(geometries=len(buckets), rows=len(matches), **{k:fmean(r[k] for r in metrics) for k in metrics[0]})
    return summary


def batch(output, cpus, smoke):
    jobs = registry()
    indices = list(range(len(jobs))) if not smoke else [0, len(jobs)-1]
    available = core.psutil.virtual_memory().available
    loads = core.psutil.cpu_percent(interval=1.,percpu=True)
    disk = shutil.disk_usage(output.parent).free
    if available<1024**3 or any(c not in core.psutil.Process().cpu_affinity() for c in cpus):
        raise RuntimeError("Insufficient memory or selected affinity unavailable")
    output.mkdir(parents=True,exist_ok=False)
    write(output/"plan.json",dict(jobs=[jobs[i] for i in indices],cpus=cpus,seed_for_order=ORDER_SEED,budgets=BUDGETS,
        resources=dict(memory_available_bytes=available,cpu_percent=loads,free_disk_bytes=disk),smoke=smoke))
    start=perf_counter()
    with ThreadPoolExecutor(max_workers=len(cpus)) as slots:
        tasks=[slots.submit(worker,output,cpu,indices[j::len(cpus)]) for j,cpu in enumerate(cpus)]
        for task in tasks: task.result()
    rows=[]
    for i in indices:
        _,case,size=jobs[i]
        for phase in ("handoff","terminal"):
            rows.extend(read(output/f"{case}_N{size}_{phase}.json"))
    if len(rows)!=len(indices)*4 or len({(r["parent_id"],r["budget_s"]) for r in rows})!=len(rows):
        raise RuntimeError("The required paired labels are incomplete")
    import json
    with (output/"labels.jsonl").open("x",encoding="utf-8") as handle:
        for row in rows: handle.write(json.dumps(row,allow_nan=False)+"\n")
    report=dict(status="COMPLETE",parents=len(rows)//2,pairs=len(rows),endpoints=2*len(rows),elapsed_s=perf_counter()-start,
        opportunity={str(b):controls([r for r in rows if r["budget_s"]==b]) for b in BUDGETS})
    write(output/"summary.json",report)
    print(report,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpus",type=int,nargs="+",default=[1,7])
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--lane",type=int,nargs="+")
    args=parser.parse_args()
    if args.lane:
        lane(args.output,args.lane[0],args.lane[1:])
    else:
        batch(args.output.resolve(),args.cpus,args.smoke)
