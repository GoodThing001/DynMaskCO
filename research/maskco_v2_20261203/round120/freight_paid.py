"""Run matched fixed 0.8-second continuations from archived VRPPDL cut parents."""

import argparse
from functools import partial
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/name) for name in ("round119","round116","round73")]
from freight_full import FreightPanel, development_entries
from paid_screen import screened_price
from paid_seams import BUDGET, EPS, call_tail, core, endpoint, graph_order, new_exact, np, proposals

ARMS=("pair","four","all_seams")
CUTOFF_S=59.2
SEED=72319


def donors():
    root=ROOT/"round73/actual01"
    full=core.read(root/"complete.json")
    if (full["status"],full["endpoints"])!=("COMPLETE",30):
        raise ValueError("All original R73 actual blocks must be complete")
    for case,entry in sorted(development_entries().items()):
        path=root/case/"alns45_bound_tail.json"
        row=core.read(path)
        if (row["case"],row["N"],row["seed"],row["seconds"],row["arm"],row["actual_alns_rerun"])!=(
            case,200,SEED,60.0,"alns45_bound_tail",True
        ):
            raise ValueError("Unexpected identity for the frozen full-budget branch")
        events=[row["single_terminal"],*row["tail_history"]]
        if any(b["global_elapsed_s"]<a["global_elapsed_s"] or b["U"]<=a["U"]
               for a,b in zip(events,events[1:])):
            raise ValueError("Original strict tail history is not chronological and increasing")
        selected=[r for r in events if r["global_elapsed_s"]<=CUTOFF_S][-1]
        if abs(events[-1]["U"]-row["U"])>EPS or events[-1]["routes"]!=row["routes"]:
            raise ValueError("Original recorded terminal disagrees with its trajectory")
        yield dict(case=case,country=entry["country"],seed=SEED,source=path.relative_to(ROOT).as_posix(),
                   identity=row["identity"],parent=dict(U=selected["U"],routes=tuple(map(tuple,selected["routes"])),global_elapsed_s=0.),
                   original_selected_s=selected["global_elapsed_s"],original_final_s=row["selected_s"],
                   original_return_s=row["search_finished_s"],original_final_U=row["U"],
                   original_gain_after_cut_U=row["U"]-selected["U"],age_s=CUTOFF_S-selected["global_elapsed_s"])


def pair_endpoint(task,state):
    task.route.cache_clear()
    exact=new_exact()
    with core.operation_scope(task):
        start=perf_counter()
        best,history,calls,late=call_tail(task,state,exact,start,start+BUDGET,proposals)
        wall_s=perf_counter()-start
    return dict(gain_U=best["U"]-state["U"],graph_gain_U=0.,graph_s=0.,graph_candidate=None,
                history=history,best=best,calls=calls,late=late,wall_s=wall_s)


def verify(task,parent,outcome):
    prev_u,prev_t=parent["U"],0.
    events=(parent,*outcome["history"],outcome["best"])
    with core.operation_scope(task):
        for observation in events:
            observed=task.evaluate(observation["routes"],audit=True)
            u,t=observation["U"],observation["global_elapsed_s"]
            if (not observed["independently_audited"] or abs(observed["net_benefit_U"]-u)>EPS
                or u<prev_u-EPS or not prev_t<=t<=BUDGET):
                raise ValueError("Replayed state failed original objective or actual clock")
            prev_u,prev_t=u,t
    if abs(outcome["gain_U"]-(outcome["best"]["U"]-parent["U"]))>EPS:
        raise ValueError("Strict endpoint increment differs from the archived parent")
    return len(events)


def summarize(rows):
    mean={arm:fmean(r["arms"][arm]["gain_U"] for r in rows) for arm in ARMS}
    differences={arm:[r["arms"]["all_seams"]["gain_U"]-r["arms"][arm]["gain_U"] for r in rows] for arm in ARMS[:-1]}
    contrasts={arm:dict(mean_U=fmean(ds),wins=sum(x>EPS for x in ds),ties=sum(abs(x)<=EPS for x in ds),
                        losses=sum(x<-EPS for x in ds)) for arm,ds in differences.items()}
    wins_both=sum(min(x,y)>EPS for x,y in zip(*differences.values()))
    return dict(days=len(rows),means_U=mean,all_over=contrasts,mothers_improved_both=wins_both,
                original_after_cut_U=fmean(r["original_gain_after_cut_U"] for r in rows),
                restarted_pair_over_original_U=fmean(r["arms"]["pair"]["best"]["U"]-r["original_final_U"] for r in rows),
                ages_s=dict(min=min(r["age_s"] for r in rows),max=max(r["age_s"] for r in rows),mean=fmean(r["age_s"] for r in rows)),
                graph_ms={a:1e3*fmean(r["arms"][a]["graph_s"] for r in rows) for a in ARMS[1:]},
                graph_accepted_timely={a:sum(r["arms"][a]["graph_candidate"]["timely"] for r in rows) for a in ARMS[1:]},
                graph_gain_U={a:fmean(r["arms"][a]["graph_gain_U"] for r in rows) for a in ARMS[1:]},
                tail_calls={a:fmean(r["arms"][a]["calls"] for r in rows) for a in ARMS})


def run(output,cpu,smoke):
    resource=dict(cpu=cpu,cpu_pct=core.psutil.cpu_percent(.7,percpu=True),
                  available_memory_bytes=core.psutil.virtual_memory().available)
    core.psutil.Process().cpu_affinity([cpu])
    start,cpu_start=perf_counter(),process_time()
    all_rows=list(donors())
    if len(all_rows)!=10 or sum(r["country"]=="BE" for r in all_rows)!=5:
        raise ValueError("Expected the original ten days and five days per country")
    selected=[next(r for r in all_rows if r["country"]==c) for c in ("BE","NL")] if smoke else all_rows
    panel=FreightPanel(ROOT/"round70/admission01")
    output.mkdir(parents=True,exist_ok=False)
    graph=partial(graph_order,pricer=screened_price)
    first=selected[0]
    task,_,_=panel.task(first["case"],200)
    warmed=perf_counter()
    with core.operation_scope(task):
        for arm in ARMS[1:]:
            graph(task,first["parent"]["routes"],arm)
        next(proposals(task,first["parent"]["routes"],"tail_economic"),None)
    warm_s=perf_counter()-warmed
    core.write(output/"plan.json",dict(resource=resource,seed=SEED,smoke=smoke,warm_s=warm_s,budget_s=BUDGET,
                                       snapshot_s=CUTOFF_S,arms=ARMS,donors=[r["source"] for r in selected]))
    rows=[]
    for index,r in enumerate(selected):
        task,_,_=panel.task(r["case"],200)
        fresh,_,_=panel.task(r["case"],200)
        if task.identity()!=r["identity"] or fresh.identity()!=r["identity"]:
            raise ValueError("The archived graph-cut parent no longer resolves to the original task")
        order=np.random.default_rng([72489,index]).permutation(ARMS).tolist()
        arms={}
        for arm in order:
            outcome=pair_endpoint(task,r["parent"]) if arm=="pair" else endpoint(task,r["parent"],arm,construct=graph)
            outcome["audits"]=verify(fresh,r["parent"],outcome)
            arms[arm]=outcome
        row=dict(r,order=order,arms=arms)
        rows.append(row)
        core.write(output/f"{row['case']}_{SEED}.json",row)
        print(row["case"],{m:round(x["gain_U"],6) for m,x in arms.items()},flush=True)
    result={country:summarize([r for r in rows if r["country"]==country]) for country in ("BE","NL")}
    total=summarize(rows)
    gate=(not smoke and min(x["mean_U"] for x in total["all_over"].values())>=1.-EPS
          and all(min(v["mean_U"] for v in s["all_over"].values())>=-EPS for s in result.values())
          and total["mothers_improved_both"]>=3 and total["graph_accepted_timely"]["all_seams"]==len(rows))
    work=[x for row in rows for x in row["arms"].values()]
    summary=dict(status="COMPLETE",smoke=smoke,gate=gate,parents=len(rows),endpoints=len(work),audits=sum(x["audits"] for x in work),
                 by_country=result,total=total,cpu=cpu,wall_s=perf_counter()-start,cpu_s=process_time()-cpu_start,warm_s=warm_s,
                 latest_selected_s=max(x["best"]["global_elapsed_s"] for x in work),
                 latest_return_s=max(x["wall_s"] for x in work),late=sum(x["late"] for x in work))
    core.write(output/"summary.json",summary)
    print(gate,total["all_over"],summary["wall_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--cpu",type=int,default=7)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    run(args.output,args.cpu,args.smoke)
