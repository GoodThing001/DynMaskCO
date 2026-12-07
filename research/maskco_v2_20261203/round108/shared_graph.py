"""Evaluate two strict continuations that share one exact directed route-block graph."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round105", "round107", "round99")]
from boundary_dp import dp_edges
from paid_switch import panel_for
from match_continue import (EPS, call_tail, chain_candidates, core, direct_candidate,
                            matching_bound, new_exact, np, optimal_order, pack, proposals)

SEEDS = (72318, 72320)
SOURCES = ("GH", "XTW")
MODES = ("matching", "chain", "split")
FIXED = MODES[:2]
BUDGET_S = 0.8
SNAPSHOT_S = 59.2


def actual_snapshot(path, source, case, seed):
    row = core.read(path)
    if (row["case"],row["seed"],row["N"],row["seconds"],row["mode"],row["actual_alns_rerun"]) != (
        case,seed,500,60.0,"cycle",True
    ):
        raise ValueError("Actual continuation archive does not match the panel identity")
    events = [row["single_terminal"], *row["tail_history"]]
    if any(b["U"] <= a["U"] or b["global_elapsed_s"] < a["global_elapsed_s"] for a,b in zip(events,events[1:])):
        raise ValueError("Actual archived acceptance timeline is not monotone")
    ended = row["search_finished_s"] <= SNAPSHOT_S
    if ended:
        chosen = events[-1]
        if abs(chosen["U"]-row["U"])>EPS or chosen["routes"]!=row["routes"]:
            raise ValueError("The naturally ended archive has a different terminal")
    else:
        chosen = [event for event in events if event["global_elapsed_s"]<=SNAPSHOT_S][-1]
    return dict(panel="validation",source=source,case=case,seed=seed,donor=path.relative_to(ROOT).as_posix(),
                identity=row["identity"],ended_before_snapshot=ended,original_return_s=row["search_finished_s"],
                original_selected_s=chosen["global_elapsed_s"],
                parent=dict(U=chosen["U"],routes=tuple(map(tuple,chosen["routes"])),global_elapsed_s=0.))


def registered():
    development = ROOT/"round107/paired01"
    receipt = core.read(development/"summary.json")
    if (receipt["status"],receipt["parents"],receipt["endpoints"]) != ("COMPLETE",8,32):
        raise ValueError("Expected all eight completed R107 attribution states")
    files = sorted(development.glob("*_72453.json"))
    if len(files)!=8:
        raise ValueError("Unexpected R107 state inventory")
    for source,dirname,total in (("GH","round88",20),("XTW","round68",18)):
        actuality = ROOT/dirname/"actual01"
        full = core.read(actuality/"complete.json")
        if (full["status"],full["endpoints"]) != ("COMPLETE",total):
            raise ValueError("A required actual matrix is incomplete")
        for file in files:
            r = core.read(file)
            if r["source"]!=source:
                continue
            case=r["case"]
            yield dict(panel="development",source=source,case=case,seed=r["seed"],identity=r["identity"],
                       donor=file.relative_to(ROOT).as_posix(),original_selected_s=r["original_selected_s"],
                       parent=dict(U=r["state"]["U"],routes=tuple(map(tuple,r["state"]["routes"])),global_elapsed_s=0.))
            for seed in SEEDS:
                path=actuality/f"{case}_{seed}"/"cycle.json"
                yield actual_snapshot(path,source,case,seed)


def graph_candidates(economic,distance,index,mode):
    if mode=="matching":
        variant, bound, _, _ = optimal_order(economic)
        return [(variant,bound)]
    chains=chain_candidates(economic,distance,index)
    return [(variant,matching_bound([float(economic[i,j]) for i,j in zip(variant,variant[1:])]))
            for variant in chains]


def run_arm(task,parent,mode,index,budget):
    task.route.cache_clear()
    exact=new_exact()
    routes=parent["routes"]
    methods=FIXED if mode=="split" else (mode,)
    evaluated={}
    candidates=[]
    seeds={m:parent for m in methods}
    with core.operation_scope(task):
        start=perf_counter()
        deadline=start+budget
        economic,distance,feasible,crossings=dp_edges(*pack(task,routes))
        np.fill_diagonal(economic,0.)
        graph_s=perf_counter()-start
        for method in methods:
            choices=graph_candidates(economic,distance,index,method)
            for variant,certificate in choices:
                if perf_counter()>=deadline:
                    break
                reused=variant in evaluated
                trial=evaluated.get(variant)
                if trial is None:
                    trial=direct_candidate(task,routes,variant,certificate,exact,parent["U"])
                    evaluated[variant]=trial
                elif trial["strict_gain_U"]+EPS<certificate:
                    raise ValueError("A reused exact Split failed the second branch's certificate")
                elapsed=perf_counter()-start
                timely=elapsed<=budget
                candidates.append(dict(method=method,order=variant,certificate_U=certificate,
                                       gain_U=trial["strict_gain_U"],elapsed_s=elapsed,reused=reused,timely=timely))
                if timely and trial["strict_U"]>seeds[method]["U"]+EPS:
                    seeds[method]=dict(U=trial["strict_U"],routes=trial["routes"],global_elapsed_s=elapsed)
        graph_and_split_s=perf_counter()-start
        same=(mode=="split" and seeds["matching"]["routes"]==seeds["chain"]["routes"])
        runs=(methods[0],) if same else methods
        two=len(runs)==2
        branch_order=list(runs)
        if two and index%2:
            branch_order.reverse()
        remaining=max(0.0,deadline-perf_counter())
        branches={}
        for method in branch_order:
            stop=min(deadline,perf_counter()+remaining/2) if two else deadline
            best,history,calls,late=call_tail(task,seeds[method],exact,start,stop,proposals)
            branches[method]=dict(initial=seeds[method],best=best,history=history,calls=calls,
                                  late=late,cutoff_s=stop-start,continuation_U=best["U"]-seeds[method]["U"])
        wall_s=perf_counter()-start
    final=max((value["best"] for value in branches.values()),key=lambda item:item["U"])
    return dict(arm=mode,U=final["U"],gain_U=final["U"]-parent["U"],best=final,
                graph_s=graph_s,graph_and_split_s=graph_and_split_s,graph_feasible=feasible,
                graph_crossings=crossings,graph_gain_U={m:seeds[m]["U"]-parent["U"] for m in methods},
                graph_candidates=candidates,graph_exact_calls=len(evaluated),same_state=same,
                branches=branches,branch_order=branch_order,wall_s=wall_s)


def verify(task,parent,result,budget):
    audits=0
    with core.operation_scope(task):
        for branch in result["branches"].values():
            previous_t,previous_u=0.,parent["U"]
            for event in (parent,branch["initial"],*branch["history"],branch["best"]):
                official=task.evaluate(event["routes"],audit=True)
                t,u=event["global_elapsed_s"],event["U"]
                if (not official["independently_audited"] or abs(u-official["net_benefit_U"])>EPS
                    or t<previous_t or t>budget or u<previous_u-EPS):
                    raise ValueError("A graph branch failed the original strict route or clock audit")
                previous_t,previous_u=t,u
                audits+=1
        endpoint=task.evaluate(result["best"]["routes"],audit=True)
        if not endpoint["independently_audited"] or abs(endpoint["net_benefit_U"]-result["U"])>EPS:
            raise ValueError("An experimental final endpoint failed the original objective audit")
        audits+=1
    return audits


def summarize(rows):
    mothers=[]
    for case in sorted({r["case"] for r in rows}):
        states=[r for r in rows if r["case"]==case]
        values={m:fmean(r["arms"][m]["gain_U"] for r in states) for m in MODES}
        oracle=fmean(max(r["arms"][m]["gain_U"] for m in FIXED) for r in states)
        mothers.append(dict(case=case,seeds=[r["seed"] for r in states],gain_U=values,oracle_U=oracle))
    means={m:fmean(r["gain_U"][m] for r in mothers) for m in MODES}
    control=max(FIXED,key=means.get)
    split=[r["gain_U"]["split"]-r["gain_U"][control] for r in mothers]
    room=[r["oracle_U"]-r["gain_U"][control] for r in mothers]
    metrics=("graph_s","graph_and_split_s","graph_exact_calls","wall_s")
    costs={m:{k:fmean(r["arms"][m][k] for r in rows) for k in metrics} for m in MODES}
    return dict(states=len(rows),mothers=len(mothers),best_fixed=control,mean_gain_U=means,
                split_margin_U=fmean(split),split_wins=sum(d>EPS for d in split),
                split_ties=sum(abs(d)<=EPS for d in split),split_losses=sum(d<-EPS for d in split),
                oracle_margin_U=fmean(room),oracle_wins=sum(d>EPS for d in room),
                split_same_states=sum(r["arms"]["split"]["same_state"] for r in rows),
                fixed_graph_gain_U={m:fmean(r["arms"][m]["graph_gain_U"][m] for r in rows) for m in FIXED},
                fixed_continuation_U={m:fmean(r["arms"][m]["branches"][m]["continuation_U"] for r in rows) for m in FIXED},
                costs=costs,per_mother=mothers)


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    started,cpu_started=perf_counter(),process_time()
    donors=list(registered())
    if len(donors)!=24 or {(d["panel"],d["source"]):sum(
        (r["panel"],r["source"])==(d["panel"],d["source"]) for r in donors) for d in donors} != {
        ("development","GH"):5,("development","XTW"):3,("validation","GH"):10,("validation","XTW"):6,
    }:
        raise ValueError("Registered development or validation state counts differ")
    size=BUDGET_S if not smoke else 0.2
    indexed=list(enumerate(donors))
    if smoke:
        indexed=[next((i,r) for i,r in indexed if r["source"]==source and r["panel"]=="development")
                 for source in SOURCES]
    output.mkdir(parents=True,exist_ok=False)
    first=indexed[0][1]
    panel=panel_for(first["source"])
    task,_,_=panel.task(first["case"],500)
    with core.operation_scope(task):
        warm=perf_counter()
        dp_edges(*pack(task,first["parent"]["routes"]))
        next(proposals(task,first["parent"]["routes"],"tail_economic"),None)
        warm_s=perf_counter()-warm
    core.write(output/"plan.json",dict(budget_s=size,cpu=cpu,smoke=smoke,warm_s=warm_s,states=len(indexed),
                                       arms=MODES,donors=[r["donor"] for _,r in indexed]))
    rows=[]
    for i,r in indexed:
        panel=panel_for(r["source"])
        task,_,_=panel.task(r["case"],500)
        independent,_,_=panel.task(r["case"],500)
        if task.identity()!=r["identity"] or independent.identity()!=r["identity"]:
            raise ValueError("Current and archived strict instance identities differ")
        order=np.random.default_rng([72473,i]).permutation(MODES).tolist()
        results={}
        for arm in order:
            result=run_arm(task,r["parent"],arm,i,size)
            result["audits"]=verify(independent,r["parent"],result,size)
            results[arm]=result
        row=dict(r,arms=results,order=order)
        rows.append(row)
        core.write(output/f"{r['panel']}_{r['source']}_{r['case']}_{r['seed']}.json",row)
        print(r["panel"],r["source"],r["case"],r["seed"],{m:round(x["gain_U"],6) for m,x in results.items()},flush=True)
    panels={name:{source:summarize([r for r in rows if r["panel"]==name and r["source"]==source])
                  for source in SOURCES} for name in sorted({r["panel"] for r in rows})}
    test=panels.get("validation",{}).values()
    arms=[x for row in rows for x in row["arms"].values()]
    reports=dict(status="COMPLETE",smoke=smoke,cpu=cpu,endpoints=len(arms),parents=len(rows),panels=panels,
                 gate=not smoke and all(x["split_margin_U"]>EPS and x["split_wins"]>=2 for x in test),
                 learn_gate=not smoke and all(x["oracle_margin_U"]>EPS and x["oracle_wins"]>=2 for x in test),
                 audit_calls=sum(a["audits"] for a in arms),warm_s=warm_s,
                 max_selected_s=max(a["best"]["global_elapsed_s"] for a in arms),
                 max_return_s=max(a["wall_s"] for a in arms),late=sum(
                    sum(b["late"] for b in a["branches"].values())+sum(not c["timely"] for c in a["graph_candidates"])
                    for a in arms),wall_s=perf_counter()-started,cpu_s=process_time()-cpu_started)
    core.write(output/"summary.json",reports)
    print(reports["gate"],reports["learn_gate"],reports["endpoints"],reports["wall_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,default=7)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    run(args.output,args.cpu,args.smoke)
