"""Measure alternative timed continuations from actual three-route endpoints."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / folder) for folder in ("round81", "round68", "round66")]
from gh_full import GHPanel, enrollment
from actual_cycles import call_tail, core, cycles, proposals
from tail_cycles import new_exact, np

EPS = 1e-6
BUDGET = 1.2
CPU_LIMIT = 120.0
COMMON_SEED = 72319
SCHEDULES = {
    "pair": (("pair", BUDGET),),
    "cycle": (("cycle", BUDGET),),
    "alternate": (("cycle", 0.3), ("pair", 0.6), ("cycle", 0.9), ("pair", BUDGET)),
    "return_pair": (("cycle", 0.6), ("pair", BUDGET)),
}
FRONTIER = {"cycle": cycles, "pair": proposals}


def donor_archive():
    p10 = core.ExposedP10()
    gh = GHPanel(ROOT / "round79/admission01")
    xtw_cases = sorted(case for case, size, _ in core.schedule() if size == 500)
    gh_cases = sorted(enrollment())
    archives = (
        ("XTW", 68, 18, xtw_cases, (72318, 72319, 72320), p10),
        ("GH", 81, 15, gh_cases, (72319,), gh),
        ("GH", 88, 20, gh_cases, (72318, 72320), gh),
    )
    for source, round_no, endpoints, cases, seeds, panel in archives:
        root = ROOT / f"round{round_no}" / "actual01"
        receipt = core.read(root / "complete.json")
        if (receipt["status"], receipt["endpoints"]) != ("COMPLETE", endpoints):
            raise ValueError(f"Expected a completed actual donor archive at {root}")
        for case in cases:
            for seed in seeds:
                key = case if round_no == 81 else f"{case}_{seed}"
                path = root / key / "cycle.json"
                row = core.read(path)
                if (row["case"], row["N"], row["seed"], row["seconds"], row["mode"], row["actual_alns_rerun"]) != (
                        case, 500, seed, 60.0, "cycle", True):
                    raise ValueError(f"Unexpected actual cycle endpoint: {path}")
                if not 0.0 <= row["selected_s"] <= 60.0:
                    raise ValueError("Archived cycle endpoint exceeded its own budget")
                parent = dict(U=row["U"], routes=tuple(map(tuple, row["routes"])), global_elapsed_s=0.0)
                yield dict(source=source, case=case, seed=seed, history_file=path.relative_to(ROOT).as_posix(),
                           identity=row["identity"], state=parent, panel=panel)


def run_arm(task, parent, plan):
    task.route.cache_clear()
    exact = new_exact()
    state = parent
    stages = []
    history = []
    with core.operation_scope(task):
        started = perf_counter()
        for mode, cutoff in plan:
            stage_start = perf_counter() - started
            old_value = state["U"]
            state, trace, calls, late = call_tail(task, state, exact, started, started+cutoff, FRONTIER[mode])
            if any(item["global_elapsed_s"] > cutoff for item in trace):
                raise ValueError("A stage accepted a result after its absolute cutoff")
            stages.append(dict(mode=mode, deadline_s=cutoff, start_s=stage_start,
                               return_s=perf_counter()-started, calls=calls, late=late,
                               accepted=len(trace), gain_U=state["U"]-old_value))
            history.extend(trace)
        wall_s = perf_counter() - started
    return dict(gain_U=state["U"]-parent["U"], best=state, history=history, stages=stages,
                wall_s=wall_s, calls=sum(s["calls"] for s in stages),
                late=sum(s["late"] for s in stages))


def audit(task, states):
    previous_time, previous_u = 0.0, float("-inf")
    maximum = 0.0
    with core.operation_scope(task):
        for item in states:
            check = task.evaluate(item["routes"], audit=True)
            at, value = item["global_elapsed_s"], item["U"]
            error = abs(check["net_benefit_U"]-value)
            maximum = max(maximum, error)
            if (not check["independently_audited"] or error>EPS or
                    not previous_time<=at<=BUDGET or value<previous_u-EPS):
                raise ValueError("Timed continuation failed independent strict audit")
            previous_time, previous_u = at, value
    return len(states), maximum


def compare(rows, modes):
    mothers = []
    for case in sorted({r["case"] for r in rows}):
        family = [r for r in rows if r["case"]==case]
        means = {mode: fmean(r["arms"][mode]["gain_U"] for r in family) for mode in modes}
        mothers.append(dict(case=case, states=len(family), gain_U=means))
    gains = {mode: fmean(r["gain_U"][mode] for r in mothers) for mode in modes}
    margins = {}
    for arm in modes:
        if arm=="alternate":
            continue
        deltas = [r["gain_U"]["alternate"]-r["gain_U"][arm] for r in mothers]
        margins[arm] = dict(delta_U=fmean(deltas), wins=sum(x>EPS for x in deltas),
                            ties=sum(abs(x)<=EPS for x in deltas), losses=sum(x<-EPS for x in deltas))
    return dict(states=len(rows), mothers=len(mothers), gain_U=gains, margins=margins, mother_rows=mothers,
                wins_both=sum(r["gain_U"]["alternate"]>max(r["gain_U"][m] for m in ("pair","cycle"))+EPS for r in mothers),
                calls={m: fmean(r["arms"][m]["calls"] for r in rows) for m in modes},
                accepted={m: sum(len(r["arms"][m]["history"]) for r in rows) for m in modes})


def run(output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    started, cpu_started = perf_counter(), process_time()
    donors = list(donor_archive())
    if len(donors)!=24 or len({(r["source"],r["case"],r["seed"]) for r in donors})!=24:
        raise ValueError("Expected all 24 registered distinct mother-seed actual endpoints")
    output.mkdir(parents=True, exist_ok=False)
    first = donors[0]
    task, _, _ = first["panel"].task(first["case"], 500)
    warm_start = perf_counter()
    with core.operation_scope(task):
        for front in FRONTIER.values():
            next(front(task, first["state"]["routes"], "tail_economic"), None)
    warm_s = perf_counter() - warm_start
    core.write(output/"plan.json",dict(cpu=cpu, budget_s=BUDGET, cpu_limit_s=CPU_LIMIT, modes=SCHEDULES,
                                       warm_s=warm_s, donors=[r["history_file"] for r in donors]))
    rows=[]
    for i, donor in enumerate(donors):
        if process_time()-cpu_started>CPU_LIMIT-7.0:
            raise TimeoutError("Insufficient remaining CPU budget to run the next block")
        case, seed, panel, state = (donor[key] for key in ("case","seed","panel","state"))
        task, _, _ = panel.task(case, 500)
        if task.identity()!=donor["identity"]:
            raise ValueError("Current task identity differs from the archived cycle endpoint")
        modes = list(SCHEDULES) if seed==COMMON_SEED else list(SCHEDULES)[:3]
        order = np.random.default_rng([72443,i]).permutation(modes).tolist()
        arms = {mode:run_arm(task,state,SCHEDULES[mode]) for mode in order}
        check, _, _ = panel.task(case, 500)
        for arm in arms.values():
            arm["audits"],arm["max_error_U"] = audit(check,[state,*arm["history"],arm["best"]])
        record={key:value for key,value in donor.items() if key!="panel"}
        record.update(arms=arms, order=order)
        core.write(output/f"{case}_{seed}.json",record)
        rows.append(record)
    modes = tuple(SCHEDULES)[:3]
    primary = compare(rows,modes)
    source_names = ("XTW","GH")
    groups = {source:compare([r for r in rows if r["source"]==source],modes) for source in source_names}
    return_rows = [r for r in rows if r["seed"]==COMMON_SEED]
    paired_return = compare(return_rows,tuple(SCHEDULES))
    gate = (min(x["delta_U"] for x in primary["margins"].values())>=0.2-EPS
            and all(x["wins_both"]>0 and min(v["delta_U"] for v in x["margins"].values())>=-EPS for x in groups.values()))
    work = [result for r in rows for result in r["arms"].values()]
    cpu_s = process_time()-cpu_started
    if cpu_s>CPU_LIMIT:
        raise TimeoutError("Measured CPU time exceeded the declared budget")
    output_summary = dict(status="COMPLETE",gate=gate,cpu=cpu,cpu_s=cpu_s,wall_s=perf_counter()-started,
                          warm_s=warm_s,parents=len(rows),endpoints=len(work),
                          audits=sum(arm["audits"] for arm in work),
                          max_audit_error_U=max(arm["max_error_U"] for arm in work),
                          latest_selected_s=max(arm["best"]["global_elapsed_s"] for arm in work),
                          latest_return_s=max(arm["wall_s"] for arm in work), late=sum(arm["late"] for arm in work),
                          primary=primary, sources=groups, common_seed=paired_return,
                          common_seed_sources={s:compare([r for r in return_rows if r["source"]==s],tuple(SCHEDULES))
                                               for s in source_names})
    core.write(output/"summary.json",output_summary)
    print(output_summary["gate"],primary["margins"],paired_return["margins"],cpu_s,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,required=True)
    args=parser.parse_args()
    run(args.output,args.cpu)
