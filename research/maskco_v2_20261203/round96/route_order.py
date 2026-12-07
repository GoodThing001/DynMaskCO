"""Compare directed full-route block reordering under equal strict Split calls."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round93", "round73", "round16")]
from alternate_tail import donor_archive
from freight_full import FreightPanel, development_entries
from local_bound import local_split_value, njit
from actual_cycles import core, np
from tail_cycles import new_exact, pack

EPS = 1e-6
COUNT = 8
MODES = ("economic", "distance", "random")
SOURCES = ("VRPPDL", "XTW", "GH")


def registered_states():
    root = ROOT / "round73/actual01"
    from_73 = core.read(root / "complete.json")
    if (from_73["status"],from_73["endpoints"]) != ("COMPLETE", 30):
        raise ValueError("Expected completed VRPPDL200 donor")
    panel = FreightPanel(ROOT / "round70/admission01")
    for case in sorted(development_entries()):
        path = root / case / "alns45_bound_tail.json"
        row = core.read(path)
        if (row["case"],row["N"],row["seed"],row["arm"],row["seconds"],row["actual_alns_rerun"]) != (
            case, 200, 72319, "alns45_bound_tail", 60., True):
            raise ValueError("Unexpected admitted VRPPDL endpoint")
        yield dict(case=case,source="VRPPDL",seed=72319,history_file=path.relative_to(ROOT).as_posix(),
                   identity=row["identity"],size=200,panel=panel,
                   state=dict(U=row["U"],routes=tuple(map(tuple,row["routes"]))))
    for donor in donor_archive():
        yield dict(donor,size=500)


@njit
def directed_edges(nodes, distances, params, order, offsets, references):
    size = len(references)
    utility = np.full((size,size), -np.inf)
    distance = np.full((size,size), -np.inf)
    for a in range(size):
        start,stop = offsets[a],offsets[a+1]
        for b in range(size):
            if a==b:
                continue
            other,final = offsets[b],offsets[b+1]
            giant = np.concatenate((order[start:stop],order[other:final]))
            local_gain = local_split_value(nodes,distances,params,giant)-references[a]-references[b]
            utility[a,b] = max(0.,local_gain)
            tail,head = order[stop-1],order[other]
            distance[a,b] = distances[tail,0]+distances[0,head]-distances[tail,head]
    return utility,distance


def greedy_chains(starts, utility, distance, economic):
    size = len(starts)
    successors = [
        sorted(range(size),key=(lambda j: (-int(round(utility[i,j]/EPS)),-distance[i,j],j))
               if economic else (lambda j: (-distance[i,j],j)))
        for i in range(size)
    ]
    baseline = tuple(range(size))
    chains = []
    for origin in starts:
        route=[int(origin)]
        remaining=set(range(size))
        remaining.remove(route[0])
        while remaining:
            tail=route[-1]
            choice=next(j for j in successors[tail] if j in remaining)
            route.append(choice)
            remaining.remove(choice)
        variant=tuple(route)
        if variant!=baseline:
            chains.append(variant)
        if len(chains)==COUNT:
            break
    return chains


def random_chains(size, count, rng):
    used={tuple(range(size))}
    chains=[]
    while len(chains)<count:
        variant=tuple(map(int,rng.permutation(size)))
        if variant not in used:
            chains.append(variant)
            used.add(variant)
    return chains


def matching_bound(edges):
    second_last=previous=0.
    for value in edges:
        second_last,previous=previous,max(previous,second_last+value)
    return previous


def candidate_features(variant, economic, distance):
    edges=list(zip(variant,variant[1:]))
    utility=[float(economic[a,b]) for a,b in edges]
    road=[float(distance[a,b]) for a,b in edges]
    return dict(directed_economic_U=utility,directed_distance_saving=road,
                sum_economic_U=sum(utility),max_economic_U=max(utility,default=0.),
                positive_edges=sum(value>EPS for value in utility),
                nonoverlap_economic_U=matching_bound(utility),
                sum_distance_saving=sum(road),changed_positions=sum(i!=a for i,a in enumerate(variant)))


def block(donor, index):
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    if task.identity()!=donor["identity"]:
        raise ValueError("Archived instance identity differs")
    state=donor["state"]
    routes=state["routes"]
    exact=new_exact()
    rng=np.random.default_rng([72447,index])
    arm_order=rng.permutation(MODES).tolist()
    with core.operation_scope(task):
        initial=task.evaluate(routes,audit=True)
        if not initial["independently_audited"] or abs(initial["net_benefit_U"]-state["U"])>EPS:
            raise ValueError("Original parent differs on independent strict audit")
        started=perf_counter()
        prices=exact(task,tuple(node for route in routes for node in route))
        baseline_s=perf_counter()-started
        baseline=prices["strict_U"]
        if baseline<state["U"]-EPS:
            raise ValueError("Unchanged giant sequence lacks its original feasible partition")
        began=perf_counter()
        economic,distance=directed_edges(*pack(task,routes))
        graph_s=perf_counter()-began
        size=len(routes)
        np.fill_diagonal(economic,0.)
        starts=rng.permutation(size)
        started=perf_counter()
        e_chain=greedy_chains(starts,economic,distance,True)
        e_s=perf_counter()-started
        started=perf_counter()
        d_chain=greedy_chains(starts,economic,distance,False)
        d_s=perf_counter()-started
        count=min(len(e_chain),len(d_chain))
        started=perf_counter()
        random=random_chains(size,count,rng)
        r_s=perf_counter()-started
        variants=dict(economic=e_chain[:count],distance=d_chain[:count],random=random)
        generation_s=dict(economic=e_s,distance=d_s,random=r_s)
        results={}
        for mode in arm_order:
            candidates=[]
            started=perf_counter()
            for variant in variants[mode]:
                features=candidate_features(variant,economic,distance)
                giant=tuple(node for block in variant for node in routes[block])
                stamp=perf_counter()
                trial=exact(task,giant)
                split_s=perf_counter()-stamp
                value=trial["strict_U"]
                if value+EPS < state["U"]+features["nonoverlap_economic_U"]:
                    raise ValueError("Disjoint feasible boundary gain failed strict lower-bound audit")
                candidates.append(dict(block_order=variant,U=value,gain_U=value-baseline,split_s=split_s,
                                       audit_error_U=trial["audit_error_U"],routes=trial["routes"],features=features))
            results[mode]=dict(candidates=candidates,gain_U=max([0.,*(r["gain_U"] for r in candidates)]),
                               generation_s=generation_s[mode],wall_s=perf_counter()-started)
    return dict(
        source=donor["source"],case=donor["case"],seed=donor["seed"],size=donor["size"],donor=donor["history_file"],
        parent_U=state["U"],baseline_U=baseline,baseline_s=baseline_s,baseline_routes=prices["routes"],
        graph_s=graph_s,route_blocks=len(routes),arm_order=arm_order,candidates_per_arm=count,
        unique_variants=len({v for arm in variants.values() for v in arm}),arms=results,
        strict_audits=2+len(MODES)*count,
        max_error_U=max([prices["audit_error_U"],*(r["audit_error_U"] for arm in results.values() for r in arm["candidates"])]),
    )


def group(rows):
    mothers = []
    for case in sorted({r["case"] for r in rows}):
        content = [r for r in rows if r["case"]==case]
        gains={arm:fmean(r["arms"][arm]["gain_U"] for r in content) for arm in MODES}
        best=fmean(max(v["gain_U"] for v in r["arms"].values()) for r in content)
        mothers.append(dict(case=case,states=len(content),gain_U=gains,oracle_U=best))
    means = {mode:fmean(r["gain_U"][mode] for r in mothers) for mode in MODES}
    marg = {mode:means["economic"]-means[mode] for mode in MODES[1:]}
    oracle=fmean(r["oracle_U"] for r in mothers)
    return dict(mothers=len(mothers),states=len(rows),mean_U=means,margin_U=marg,
                oracle_U=oracle,oracle_over_strongest_U=oracle-max(means.values()),
                economic_wins_both=sum(r["gain_U"]["economic"]>max(r["gain_U"][m] for m in MODES[1:])+EPS for r in mothers),
                graph_s=fmean(r["graph_s"] for r in rows),baseline_s=fmean(r["baseline_s"] for r in rows),
                best_strict_gain_by_mother=mothers,
                arm_s={m:fmean(r["arms"][m]["wall_s"]+r["arms"][m]["generation_s"] for r in rows) for m in MODES})


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    started,cpu_started=perf_counter(),process_time()
    donors=list(registered_states())
    if len(donors)!=34 or len({(r["source"],r["case"],r["seed"]) for r in donors})!=34:
        raise ValueError("Expected all 34 admitted archive states")
    output.mkdir(parents=True,exist_ok=False)
    warm_started=perf_counter()
    donor=donors[0]
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    with core.operation_scope(task):
        directed_edges(*pack(task,donor["state"]["routes"]))
    warm_s=perf_counter()-warm_started
    core.write(output/"plan.json",dict(cpu=cpu,states=len(donors),max_candidates=COUNT,arms=MODES,warm_s=warm_s))
    rows=[]
    for index, donor in enumerate(donors):
        result=block(donor,index)
        core.write(output/f"{donor['case']}_{donor['seed']}.json",result)
        rows.append(result)
    primary, sources=group(rows),{s:group([r for r in rows if r["source"]==s]) for s in SOURCES}
    source_margins=[min(s["margin_U"].values()) for s in sources.values()]
    gate=(min(primary["margin_U"].values())>=0.2-EPS and min(source_margins)>=-EPS
          and sum(x>EPS for x in source_margins)>=2)
    receipt=dict(status="COMPLETE",cpu=cpu,gate=gate,parents=len(rows),
                 strict_audits=sum(r["strict_audits"] for r in rows),
                 strict_variants=sum(r["candidates_per_arm"]*len(MODES) for r in rows),
                 max_audit_error_U=max(r["max_error_U"] for r in rows),
                 warm_s=warm_s,cpu_s=process_time()-cpu_started,wall_s=perf_counter()-started,
                 primary=primary,sources=sources)
    core.write(output/"summary.json",receipt)
    print(gate,primary["margin_U"],{s:x["margin_U"] for s,x in sources.items()},receipt["cpu_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,required=True)
    args=parser.parse_args()
    run(args.output,args.cpu)
