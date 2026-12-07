"""Charge graph-based action selection at identical archived pair-to-cycle states."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / n) for n in ("round81", "round68", "round66")]
from gh_full import GHPanel, enrollment
from actual_cycles import call_tail, core, cycles, proposals
from tail_cycles import arc_values, new_exact, np, pack, rotations, top_cycles

BUDGET = 0.8
EPS = 1e-6
MODES = ("always_cycle", "certificate")


def base(state):
    return dict(U=state["U"], routes=tuple(map(tuple, state["routes"])), global_elapsed_s=0.0)


def split_history(parent, history, switch_U):
    values = [parent, *history]
    matched = [i for i, row in enumerate(values) if abs(row["U"] - switch_U) <= EPS]
    if len(matched) != 1:
        raise ValueError("Archived actual pair-to-cycle switch is ambiguous")
    index = matched[0]
    return values[index], values[index+1:]


def donor_archive():
    p10 = core.ExposedP10()
    gh = GHPanel(ROOT / "round79/admission01")
    gh_cases = sorted(enrollment())
    xtw_cases = sorted(case for case, size, _ in core.schedule() if size == 500)
    records = {}
    for round_no, name, source, cases, seeds, endpoints, panel in (
        (68, "actual01", "XTW", xtw_cases, (72318, 72319, 72320), 18, p10),
        (81, "actual01", "GH", gh_cases, (72319,), 15, gh),
        (87, "paired01", "GH", gh_cases, (72319,), 15, gh),
    ):
        folder = ROOT / f"round{round_no}" / name
        receipt = core.read(folder / ("summary.json" if round_no == 87 else "complete.json"))
        if (receipt["status"], receipt["endpoints"]) != ("COMPLETE", endpoints):
            raise ValueError(f"Incomplete donor archive: {folder}")
        for case in cases:
            for seed in seeds:
                if round_no == 87:
                    path = folder / f"{case}.json"
                    row = core.read(path)
                    arm = row["arms"]["pair2_cycle"]
                    first = arm["first"]["history"]
                    parent, history = (first[-1] if first else row["parent"]), arm["second"]["history"]
                else:
                    case_path = f"{case}_{seed}" if round_no == 68 else case
                    path = folder / case_path / "cycle.json"
                    row = core.read(path)
                    if (row["case"],row["seed"],row["N"],row["seconds"],row["mode"]) != (case,seed,500,60.0,"cycle"):
                        raise ValueError(f"Incorrect actual arm: {path}")
                    tele = row["telemetry" if round_no == 68 else "tail_telemetry"]
                    parent,history = split_history(row["single_terminal"], row["tail_history"],
                                                   row["single_terminal"]["U"] + tele["pair_gain_U"])
                    if abs((row["U"] - parent["U"]) - tele["cycle_gain_U"]) > EPS:
                        raise ValueError(f"Archived switch margin is inconsistent: {path}")
                state = base(parent)
                key = source,case,seed,state["routes"]
                if key not in records:
                    records[key] = dict(source=source,case=case,seed=seed,panel=panel,base=state,origins=[])
                donor = records[key]
                if abs(donor["base"]["U"] - state["U"]) > EPS:
                    raise ValueError("Identical archived switch states differ in strict value")
                donor["origins"].append(dict(round=round_no,path=path.relative_to(ROOT).as_posix(),
                                             parent=parent,history=history))
    return list(records.values())


def graph(task, routes):
    args=pack(task,routes)
    route,cuts,edges=arc_values(*args)
    scores,vertices,viable,arcs=top_cycles(route,edges)
    info=dict(top_U=float(scores[0]) if np.isfinite(scores[0]) else None,
              viable=int(viable),arcs=int(arcs),positive_top128=int(np.count_nonzero(scores>EPS)))
    return info, rotations(routes,route,cuts,args[4],scores,vertices)


def search(task, state, mode):
    task.route.cache_clear()
    exact=new_exact()
    with core.operation_scope(task):
        start=perf_counter()
        info, initial=graph(task,state["routes"])
        graph_s=perf_counter()-start
        positive=info["positive_top128"]>0
        action="cycle" if mode=="always_cycle" or positive else "pair"
        first=True

        def cached(task, routes, method):
            nonlocal first
            if first:
                first=False
                for order,_ in initial:
                    yield order
            else:
                yield from cycles(task,routes,method)

        frontier=cached if action=="cycle" else proposals
        final,history,calls,late=call_tail(task,state,exact,start,start+BUDGET,frontier)
        wall_s=perf_counter()-start
    return dict(action=action,graph=info,graph_s=graph_s,wall_s=wall_s,best=final,
                history=history,gain_U=final["U"]-state["U"],calls=calls,late=late)


def audit(task, states, clock=None):
    prior=-float("inf")
    selected=0.0
    with core.operation_scope(task):
        for item in states:
            score=task.evaluate(item["routes"],audit=True)
            if not score["independently_audited"] or abs(item["U"]-score["net_benefit_U"])>EPS or item["U"]<prior-EPS:
                raise ValueError("Accepted switch or continuation fails independent strict audit")
            if clock is not None and not selected<=item["global_elapsed_s"]<=clock:
                raise ValueError("A new continuation accepted state breached the budget")
            prior,selected=item["U"],item["global_elapsed_s"]
    return len(states)


def marginal(parent, history):
    first=history[0]["U"]-parent["U"] if history else 0.
    total=history[-1]["U"]-parent["U"] if history else 0.
    return dict(accepted=len(history),first_U=first,later_U=total-first,total_U=total)


def report(rows):
    groups=[[row for row in rows if row["case"]==case] for case in sorted({r["case"] for r in rows})]
    detail=[]
    for group in groups:
        detail.append(dict(case=group[0]["case"], n=len(group), gains_U={m:fmean(r["arms"][m]["gain_U"] for r in group) for m in MODES},
                           one_sided_oracle_U=fmean(r["one_sided_oracle_U"] for r in group)))
    deltas=[r["gains_U"]["certificate"]-r["gains_U"]["always_cycle"] for r in detail]
    triple=[r["new_cycle"] for r in rows]
    gain={m:fmean(r["gains_U"][m] for r in detail) for m in MODES}
    return dict(
        states=len(rows),mothers=len(detail),gain_U=gain,delta_U=fmean(deltas),
        wins=sum(d>EPS for d in deltas),ties=sum(abs(d)<=EPS for d in deltas),losses=sum(d<-EPS for d in deltas),
        positive_graph=sum(r["arms"]["certificate"]["action"]=="cycle" for r in rows),
        skipped_gain_count=sum(r["one_sided_oracle_U"]>EPS for r in rows),
        learnable_mothers=sum(r["one_sided_oracle_U"]>EPS for r in detail),
        one_sided_oracle_U=fmean(r["one_sided_oracle_U"] for r in detail),
        graph_s=fmean(r["arms"]["always_cycle"]["graph_s"] for r in rows),
        accepted_actions=sum(r["accepted"] for r in triple),multiple_actions=sum(r["accepted"]>=2 for r in triple),
        new_cycle_gain_total=fmean(r["total_U"] for r in triple),
        new_cycle_gain_after_first=fmean(r["later_U"] for r in triple),
        case_rows=detail,
    )


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    started,cpu_started=perf_counter(),process_time()
    donors=donor_archive()
    output.mkdir(parents=True,exist_ok=False)
    task,_,_=donors[0]["panel"].task(donors[0]["case"],500)
    with core.operation_scope(task):
        warm_begin=perf_counter()
        graph(task,donors[0]["base"]["routes"])
        next(proposals(task,donors[0]["base"]["routes"],"tail_economic"),None)
        warm_s=perf_counter()-warm_begin
    core.write(output/"plan.json",dict(states=len(donors),archived_origins=sum(len(x["origins"]) for x in donors),
                                      budget_s=BUDGET,cpu=cpu,warm_s=warm_s))
    rows=[]
    audits=0
    for i, donor in enumerate(donors):
        panel,case,state=donor["panel"],donor["case"],donor["base"]
        task,_,_=panel.task(case,500)
        order=np.random.default_rng([72429,i]).permutation(MODES).tolist()
        arms={mode:search(task,state,mode) for mode in order}
        if arms["always_cycle"]["graph"]!=arms["certificate"]["graph"]:
            raise ValueError("Same switch parent produced inconsistent certificate frontiers")
        verifier,_,_=panel.task(case,500)
        audits+=audit(verifier,[state])
        for result in arms.values():
            audits+=audit(verifier,[state,*result["history"],result["best"]],BUDGET)
        origins=[]
        for origin in donor["origins"]:
            audits+=audit(verifier,[origin["parent"],*origin["history"]])
            origins.append(dict(round=origin["round"],path=origin["path"],
                                **marginal(origin["parent"],origin["history"])))
        triple=arms["always_cycle"]
        record={k:v for k,v in donor.items() if k not in ("panel","origins")}
        record.update(origins=origins,order=order,arms=arms,new_cycle=marginal(state,triple["history"]),
                      one_sided_oracle_U=max(0.,triple["gain_U"]-arms["certificate"]["gain_U"])
                      if arms["certificate"]["action"]=="pair" else 0.)
        core.write(output/f"{i:02}_{case}_{donor['seed']}.json",record)
        rows.append(record)
    actual=[r for r in rows if any(o["round"]!=87 for o in r["origins"])]
    by_source={s:report([r for r in actual if r["source"]==s]) for s in ("XTW","GH")}
    overall=report(actual)
    gate=(overall["delta_U"]>=0.2-EPS
          and all(s["delta_U"]>=-EPS and s["wins"]>0 for s in by_source.values()))
    learn_gate=(overall["one_sided_oracle_U"]>=1.-EPS and all(s["learnable_mothers"]>=2 for s in by_source.values()))
    archive_marginal={}
    for r in (68,81,87):
        origins=[o for row in rows for o in row["origins"] if o["round"]==r]
        archive_marginal[r]=dict(states=len(origins),multiple_actions=sum(o["accepted"]>=2 for o in origins),
            first_U=fmean(o["first_U"] for o in origins),later_U=fmean(o["later_U"] for o in origins),
            graph_positive=sum(row["arms"]["always_cycle"]["graph"]["positive_top128"]>0 for row in rows
                               for o in row["origins"] if o["round"]==r))
    summary=dict(status="COMPLETE",cpu=cpu,states=len(rows),endpoints=len(rows)*2,audits=audits,
                 gate=gate,learn_gate=learn_gate,actual=overall,by_source=by_source,combined=report(rows),
                 archive_marginal=archive_marginal,cpu_s=process_time()-cpu_started,wall_s=perf_counter()-started)
    core.write(output/"summary.json",summary)
    print(summary["gate"],summary["learn_gate"],summary["actual"]["delta_U"],
          {s:d["delta_U"] for s,d in by_source.items()},summary["cpu_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu",type=int,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    run(args.output,args.cpu)
