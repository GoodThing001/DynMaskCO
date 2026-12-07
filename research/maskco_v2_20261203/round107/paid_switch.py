"""Re-run the frozen full-search graph-switch parents under matched 0.8-second clocks."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT / name) for name in ("round102","round99")]
from full_match import SEED,jobs,panel_for
from match_continue import (BUDGET,EPS,audit,call_tail,core,directed_edges,new_exact,np,
                            optimal_order,pack,proposals,run_arm)
from gh_full import cycles

ARMS=("triple","pair","chain_pair","matching_pair")


def donor_rows(source):
    receipt=core.read(source/"complete.json")
    if (receipt["status"],receipt["endpoints"]) != ("COMPLETE",24):
        raise ValueError("The registered round102 full-budget matrix is incomplete")
    if any((source/f"cpu{cpu}.exit").read_text().strip()!="0" for cpu in (3,5,7)):
        raise ValueError("A registered full-run lane did not exit normally")
    original_plan=core.read(source/"plan.json")
    schedule=jobs(False)
    if original_plan["smoke"] or original_plan["seed"]!=SEED or original_plan["jobs"]!=[list(job) for job in schedule]:
        raise ValueError("The original register does not match the full-budget panel")
    for index,(dataset,case,cpu) in enumerate(schedule):
        path=source/f"{dataset}_{case}"/"chain_pair.json"
        row=core.read(path)
        identity=(row["source"],row["case"],row["N"],row["seed"],row["logical_cpus"],row["seconds"],row["mode"])
        if identity!=(dataset,case,500,SEED,[cpu],60.,"chain_pair"):
            raise ValueError("An archived chain arm differs from the preregistered identity")
        switch_U=row["graph_telemetry"]["graph_parent_U"]
        timeline=[row["single_terminal"],*row["tail_history"]]
        if any(after["U"]<=before["U"] for before,after in zip(timeline,timeline[1:])):
            raise ValueError("Archived graph-switch search trajectory is not strictly improving")
        parents=[event for event in timeline if abs(event["U"]-switch_U)<=EPS]
        if len(parents)!=1 or not 0.<=parents[0]["global_elapsed_s"]<=60.:
            raise ValueError("Could not identify the unique original chain-switch parent")
        parent=parents[0]
        yield dict(index=index,case=case,source=dataset,seed=SEED,donor=str(path.relative_to(ROOT)),
                   identity=row["identity"],original_selected_s=parent["global_elapsed_s"],
                   state=dict(U=parent["U"],routes=tuple(map(tuple,parent["routes"])),global_elapsed_s=0.))


def triple_arm(task,state):
    task.route.cache_clear()
    exact=new_exact()
    with core.operation_scope(task):
        started=perf_counter()
        last,history,calls,late=call_tail(task,state,exact,started,started+BUDGET,cycles)
        wall_s=perf_counter()-started
    return dict(best=last,history=history,gain_U=last["U"]-state["U"],tail_calls=calls,late=late,wall_s=wall_s)


def summarize(rows):
    means={m:fmean(r["arms"][m]["gain_U"] for r in rows) for m in ARMS}
    differences={m:[r["arms"]["matching_pair"]["gain_U"]-r["arms"][m]["gain_U"] for r in rows] for m in ARMS[:-1]}
    contrasts={m:dict(mean_U=fmean(ds),wins=sum(d>EPS for d in ds),ties=sum(abs(d)<=EPS for d in ds),
                      losses=sum(d<-EPS for d in ds)) for m,ds in differences.items()}
    wins_fixed=sum(min(a,b)>EPS for a,b in zip(differences["pair"],differences["triple"]))
    wins_original=sum(min(a,b)>EPS for a,b in zip(differences["chain_pair"],differences["triple"]))
    return dict(mothers=len(rows),mean_gain_U=means,contrast=contrasts,wins_both_fixed=wins_fixed,
                wins_chain_and_triple=wins_original,
                graph_gain_U={m:fmean(r["arms"][m]["graph_gain_U"] for r in rows) for m in ARMS[-2:]},
                graph_cost_s={m:fmean(r["arms"][m]["switch_s"] for r in rows) for m in ARMS[-2:]})


def run(source,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    began,cpu_began=perf_counter(),process_time()
    donors=list(donor_rows(source))
    if len(donors)!=8:
        raise ValueError("Expected eight registered mothers")
    output.mkdir(parents=True,exist_ok=False)
    warm_started=perf_counter()
    first=donors[0]
    panel=panel_for(first["source"])
    task,_,_=panel.task(first["case"],500)
    routes=first["state"]["routes"]
    with core.operation_scope(task):
        for proposal in (proposals,cycles):
            next(proposal(task,routes,"tail_economic"),None)
        economic,_=directed_edges(*pack(task,routes))
        optimal_order(economic)
    warm_s=perf_counter()-warm_started
    core.write(output/"plan.json",dict(cpu=cpu,seconds=BUDGET,seed=SEED,arms=ARMS,warm_s=warm_s,
                                       donors=[r["donor"] for r in donors]))
    rows=[]
    for donor in donors:
        panel=panel_for(donor["source"])
        case,state=donor["case"],donor["state"]
        task,_,_=panel.task(case,500)
        verifier,_,_=panel.task(case,500)
        if task.identity()!=donor["identity"] or verifier.identity()!=donor["identity"]:
            raise ValueError("Current original dataset identity differs from the archived graph switch")
        order=np.random.default_rng([72471,donor["index"]]).permutation(ARMS).tolist()
        arms={}
        for mode in order:
            result=triple_arm(task,state) if mode=="triple" else run_arm(task,state,mode,donor["index"])
            with core.operation_scope(verifier):
                result["audits"]=audit(verifier,state,result)
            arms[mode]=result
        row=dict(donor,arms=arms,order=order)
        core.write(output/f"{donor['source']}_{case}_{SEED}.json",row)
        rows.append(row)
        print(donor["source"],case,{m:round(x["gain_U"],6) for m,x in arms.items()},flush=True)
    by_source={s:summarize([r for r in rows if r["source"]==s]) for s in ("GH","XTW")}
    main=by_source["GH"]
    gate=(min(x["mean_U"] for x in main["contrast"].values())>EPS and main["wins_both_fixed"]>=3
          and main["wins_chain_and_triple"]>=3)
    flattened=[arm for r in rows for arm in r["arms"].values()]
    receipt=dict(status="COMPLETE",gate=gate,cpu=cpu,endpoints=len(flattened),parents=len(rows),
                 audits=sum(arm["audits"] for arm in flattened),by_source=by_source,warm_s=warm_s,
                 latest_selected_s=max(arm["best"]["global_elapsed_s"] for arm in flattened),
                 latest_return_s=max(arm["wall_s"] for arm in flattened),
                 late=sum(arm["late"] for arm in flattened),
                 cpu_s=process_time()-cpu_began,wall_s=perf_counter()-began)
    core.write(output/"summary.json",receipt)
    print(gate,by_source,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actual",type=Path,default=ROOT/"round102/actual01")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,default=7)
    parsed=parser.parse_args()
    run(parsed.actual.resolve(),parsed.output,parsed.cpu)
