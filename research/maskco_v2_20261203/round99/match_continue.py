"""Charge optimal directed block pairing and its continuation against strong controls."""

import argparse
from fractions import Fraction
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

import networkx as nx

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"round96"))
from route_order import (COUNT, EPS, MODES as CHAIN_CONTROLS, directed_edges, greedy_chains,
                         matching_bound, registered_states)
from actual_cycles import call_tail, core, proposals
from tail_cycles import new_exact, np, pack

BUDGET=0.8
MODES=("pair","chain_pair","matching_pair")
SOURCES=("VRPPDL","XTW","GH")


def matching_pairs(economic):
    best=[]
    for a in range(len(economic)):
        for b in range(a+1,len(economic)):
            forward,reverse=float(economic[a,b]),float(economic[b,a])
            i,j,val=(a,b,forward) if forward>=reverse else (b,a,reverse)
            if val>EPS:
                numerator,denominator=val.as_integer_ratio()
                best.append((a,b,i,j,numerator,denominator))
    denominator=max((row[-1] for row in best),default=1)
    graph=nx.Graph()
    for a,b,i,j,n,d in best:
        graph.add_edge(a,b,weight=n*(denominator//d),orientation=(i,j))
    selected=[graph[i][j] for i,j in nx.max_weight_matching(graph)]
    gain=float(Fraction(sum(edge['weight'] for edge in selected),denominator))
    return [edge['orientation'] for edge in selected],gain,len(best)


def optimal_order(economic):
    selected,gain,active=matching_pairs(economic)
    pieces,used=[],set()
    for i,j in selected:
        pieces.append((min(i,j),(i,j)))
        used.update((i,j))
    pieces.extend((i,(i,)) for i in range(len(economic)) if i not in used)
    joined=tuple(node for _,piece in sorted(pieces) for node in piece)
    return joined,gain,active,len(selected)


def chain_candidates(economic,distance,index):
    rng=np.random.default_rng([72447,index])
    rng.permutation(CHAIN_CONTROLS)
    starts=rng.permutation(len(economic))
    return greedy_chains(starts,economic,distance,True)


def direct_candidate(task, routes, candidate, bound, exact, parent_u):
    order=tuple(customer for block in candidate for customer in routes[block])
    outcome=exact(task,order)
    strict_gain=outcome["strict_U"]-parent_u
    residual=strict_gain-bound
    if residual < -EPS:
        raise ValueError("A feasible disjoint block-pairing bound failed strict Split")
    return dict(order=candidate,bound_U=bound,strict_gain_U=strict_gain,residual_U=residual,
                strict_U=outcome["strict_U"],routes=outcome["routes"],audit_error_U=outcome["audit_error_U"])


def run_arm(task, state, mode, index):
    routes=state["routes"]
    task.route.cache_clear()
    exact=new_exact()
    graph_s=build_s=split_s=0.0
    candidates=[]
    winning=state
    history=[]
    graph_edges=None
    matching_size=None
    with core.operation_scope(task):
        started=perf_counter()
        if mode!="pair":
            graph_start=perf_counter()
            economic,distance=directed_edges(*pack(task,routes))
            np.fill_diagonal(economic,0.)
            graph_s=perf_counter()-graph_start
            action_start=perf_counter()
            if mode=="chain_pair":
                choices=chain_candidates(economic,distance,index)
                bounds=[matching_bound([float(economic[i,j]) for i,j in zip(v,v[1:])]) for v in choices]
            else:
                variant, bound, graph_edges, matching_size=optimal_order(economic)
                choices,bounds=[variant],[bound]
            build_s=perf_counter()-action_start
            for variant,bound in zip(choices,bounds):
                if perf_counter()>=started+BUDGET:
                    break
                before=perf_counter()
                candidate=direct_candidate(task,routes,variant,bound,exact,state["U"])
                returned=perf_counter()
                split_s+=returned-before
                elapsed=returned-started
                timely=elapsed<=BUDGET
                candidate.update(timely=timely,elapsed_s=elapsed)
                candidates.append(candidate)
                if timely and candidate["strict_U"]>winning["U"]+EPS:
                    winning=dict(U=candidate["strict_U"],routes=candidate["routes"],global_elapsed_s=elapsed)
                    history.append(winning)
        switch_s=perf_counter()-started
        graph_gain=winning["U"]-state["U"]
        final,trace,tail_calls,late=call_tail(task,winning,exact,started,started+BUDGET,proposals)
        history.extend(trace)
        wall_s=perf_counter()-started
    return dict(gain_U=final["U"]-state["U"],graph_gain_U=graph_gain,after_graph_pair_U=final["U"]-winning["U"],
                graph_s=graph_s,build_s=build_s,split_s=split_s,switch_s=switch_s,wall_s=wall_s,
                graph_edges=graph_edges,matching_size=matching_size,
                candidates=candidates,tail_calls=tail_calls,late=late+sum(not c["timely"] for c in candidates),
                history=history,best=final)


def audit(task, state, arm):
    last_t,last_u=0.,-float("inf")
    for row in (state,*arm["history"],arm["best"]):
        score=task.evaluate(row["routes"],audit=True)
        if (not score["independently_audited"] or abs(score["net_benefit_U"]-row["U"])>EPS
            or row["U"]<last_u-EPS or not last_t<=row["global_elapsed_s"]<=BUDGET):
            raise ValueError("Continuation incumbent failed the original independent strict audit")
        last_t,last_u=row["global_elapsed_s"],row["U"]
    return len(arm["history"])+2


def summarize(rows):
    groups=[]
    for case in sorted({r["case"] for r in rows}):
        states=[r for r in rows if r["case"]==case]
        values={m:fmean(r["arms"][m]["gain_U"] for r in states) for m in MODES}
        oracle=fmean(max(r["arms"][m]["gain_U"] for m in MODES[1:]) for r in states)
        groups.append(dict(case=case,states=len(states),gain_U=values,oracle_U=oracle))
    mean={m:fmean(r["gain_U"][m] for r in groups) for m in MODES}
    stronger=max(MODES[1:],key=lambda m:mean[m])
    oracle=fmean(r["oracle_U"] for r in groups)
    margins={}
    for m in MODES[:2]:
        delta=[r["gain_U"]["matching_pair"]-r["gain_U"][m] for r in groups]
        margins[m]=dict(delta_U=fmean(delta),wins=sum(x>EPS for x in delta),
                        ties=sum(abs(x)<=EPS for x in delta),losses=sum(x<-EPS for x in delta))
    timing=("graph_s","build_s","split_s","switch_s","wall_s","graph_gain_U","after_graph_pair_U","tail_calls")
    return dict(states=len(rows),mothers=len(groups),gain_U=mean,margins=margins,
                best_fixed_graph=stronger,oracle_U=oracle,oracle_over_best_graph_U=oracle-mean[stronger],
                oracle_mothers=sum(r["oracle_U"]-r["gain_U"][stronger]>EPS for r in groups),
                timing={m:{k:fmean(r["arms"][m][k] for r in rows) for k in timing} for m in MODES},
                per_mother=groups)


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    began,cpu_began=perf_counter(),process_time()
    donors=list(registered_states())
    if len(donors)!=34:
        raise ValueError("Expected the same 34 registered archive states")
    output.mkdir(parents=True,exist_ok=False)
    donor=donors[0]
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    t0=perf_counter()
    with core.operation_scope(task):
        economic,_=directed_edges(*pack(task,donor["state"]["routes"]))
        optimal_order(economic)
        next(proposals(task,donor["state"]["routes"],"tail_economic"),None)
    warm_s=perf_counter()-t0
    core.write(output/"plan.json",dict(cpu=cpu,budget_s=BUDGET,states=len(donors),modes=MODES,warm_s=warm_s))
    rows=[]
    for index,donor in enumerate(donors):
        case,seed,panel,state=(donor[k] for k in ("case","seed","panel","state"))
        task,_,_=panel.task(case,donor["size"])
        if task.identity()!=donor["identity"]:
            raise ValueError("Actual archive parent no longer resolves to the original instance")
        state=dict(state,global_elapsed_s=0.)
        order=np.random.default_rng([72449,index]).permutation(MODES).tolist()
        arms={m:run_arm(task,state,m,index) for m in order}
        verifier,_,_=panel.task(case,donor["size"])
        with core.operation_scope(verifier):
            audits=sum(audit(verifier,state,arm) for arm in arms.values())
        record=dict(case=case,source=donor["source"],size=donor["size"],seed=seed,parent=state,
                    source_file=donor["history_file"],audits=audits,order=order,arms=arms)
        core.write(output/f"{case}_{seed}.json",record)
        rows.append(record)
        print(case,seed,{m:round(r["gain_U"],6) for m,r in arms.items()},flush=True)
    primary=summarize(rows)
    sources={s:summarize([r for r in rows if r["source"]==s]) for s in SOURCES}
    source_min=[min(d["delta_U"] for d in s["margins"].values()) for s in sources.values()]
    gate=(min(d["delta_U"] for d in primary["margins"].values())>=0.2-EPS
          and min(source_min)>=-EPS and sum(v>EPS for v in source_min)>=2)
    learn=(primary["oracle_over_best_graph_U"]>=0.2-EPS and sum(s["oracle_mothers"]>=2 for s in sources.values())>=2)
    work=[a for row in rows for a in row["arms"].values()]
    candidates=[x for a in work for x in a["candidates"]]
    matching=[x for row in rows for x in row["arms"]["matching_pair"]["candidates"]]
    receipt=dict(status="COMPLETE",gate=gate,learn_gate=learn,cpu=cpu,cpu_s=process_time()-cpu_began,
                 wall_s=perf_counter()-began,warm_s=warm_s,parents=len(rows),endpoints=len(work),
                 audits=sum(r["audits"] for r in rows),strict_candidates=len(candidates),
                 latest_selected_s=max(a["best"]["global_elapsed_s"] for a in work),
                 latest_return_s=max(a["wall_s"] for a in work),late=sum(a["late"] for a in work),
                 max_bound_residual_U=max(abs(x["residual_U"]) for x in candidates),
                 matching_residual_U=dict(min=min(x["residual_U"] for x in matching),
                                          max=max(x["residual_U"] for x in matching),
                                          mean=fmean(x["residual_U"] for x in matching)),
                 primary=primary,sources=sources)
    core.write(output/"summary.json",receipt)
    print(gate,learn,primary["margins"],receipt["cpu_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu",type=int,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    run(args.output,args.cpu)
