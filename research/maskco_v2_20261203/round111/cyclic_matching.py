"""Evaluate cyclic route seams under one globally audited Split per proposal."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT/"round109"))
from oriented_matching import (EPS, block_values, core, dp_edges, joint_order,
                               matching_pairs, new_exact, np, pack, registered_states)
from boundary_dp import njit

MODES = ("joint", "four", "all_seams")
LOW_COST = MODES[:2]
SOURCES = ("VRPPDL","GH","XTW")


def cyclic_family(route):
    unique={}
    for direction, sequence in enumerate((route,route[::-1])):
        for shift in range(len(route)):
            variant=sequence[shift:]+sequence[:shift]
            unique.setdefault(variant,(direction,shift))
    return tuple((seq,direction,shift) for seq,(direction,shift) in unique.items())


def pack_variants(families, refs):
    order=[]
    offsets=[0]
    starts=[0]
    reference=[]
    for i,family in enumerate(families):
        for sequence,_,_ in family:
            order.extend(sequence)
            offsets.append(len(order))
            reference.append(refs[i])
        starts.append(len(reference))
    return (np.asarray(order,dtype=np.int32),np.asarray(offsets,dtype=np.int32),
            np.asarray(reference,dtype=np.float64),np.asarray(starts,dtype=np.int32))


def select_four(families, routes, solos, starts):
    result=[]
    for route,family,start in zip(routes,families,starts):
        chosen=[0]
        reverse=next(i for i,v in enumerate(family) if v[0]==route[::-1])
        if reverse!=0:
            chosen.append(reverse)
        extras=[i for i in range(len(family)) if i not in chosen]
        extras.sort(key=lambda i:-round(float(solos[start+i])/EPS))
        chosen.extend(extras[:4-len(chosen)])
        result.append(tuple(family[i] for i in chosen))
    return tuple(result)


@njit
def compress_edges(gains, starts, solo_gain):
    size=len(starts)-1
    joint=np.zeros((size,size),dtype=np.float64)
    chosen=np.zeros((size,size,2),dtype=np.int32)
    for a in range(size):
        for b in range(size):
            if a==b:
                continue
            best=-np.inf
            first,second=starts[a],starts[b]
            for i in range(starts[a],starts[a+1]):
                for j in range(starts[b],starts[b+1]):
                    value=gains[i,j]
                    if value>best:
                        best=value
                        first,second=i,j
            joint[a,b]=best-solo_gain[a]-solo_gain[b]
            chosen[a,b,0],chosen[a,b,1]=first,second
    return joint,chosen


def choose(families, packed, solos, args):
    nodes,distances,params,_,_,_=args
    order,offsets,refs,starts=packed
    t=perf_counter()
    gains,_,feasible,crossings=dp_edges(nodes,distances,params,order,offsets,refs)
    best=[a+int(np.argmax(solos[a:b])) for a,b in zip(starts,starts[1:])]
    solo_gain=np.asarray([solos[j] for j in best])
    joint,chosen=compress_edges(gains,starts,solo_gain)
    graph_s=perf_counter()-t
    t=perf_counter()
    pairs,gain,active=matching_pairs(joint)
    flattened=[variant for family in families for variant in family]
    used=set()
    pieces={}
    for a,b in pairs:
        variants=chosen[a,b]
        pieces[min(a,b)]=tuple(map(int,variants))
        used.update((a,b))
    pieces.update((i,(j,)) for i,j in enumerate(best) if i not in used)
    indices=[v for i in sorted(pieces) for v in pieces[i]]
    original_route=np.repeat(np.arange(len(families)),np.diff(starts))
    selected=[(int(original_route[i]),*flattened[i][1:]) for i in indices]
    sequence=tuple(node for i in indices for node in flattened[i][0])
    solo_total=float(np.sum(solo_gain))
    return sequence,solo_total+gain,selected,dict(
        graph_s=graph_s,matching_s=perf_counter()-t,variants=len(flattened),paired=len(pairs),
        edges=active,screen_feasible=int(feasible),crossings=int(crossings),solo_gain_U=solo_total,
    )


def expanded_proposals(args,routes):
    nodes,distances,params,_,_,refs=args
    t=perf_counter()
    families=tuple(cyclic_family(route) for route in routes)
    packed=pack_variants(families,refs)
    order,offsets,reference,starts=packed
    if len(reference)>2*sum(map(len,routes)):
        raise ValueError("Variant count exceeds the two directed cyclic starts per original customer")
    prefix,_,_=block_values(nodes,distances,params,order,offsets)
    solos=prefix[np.arange(len(reference)),np.diff(offsets)]-reference
    all_solo_s=perf_counter()-t
    t=perf_counter()
    short=select_four(families,routes,solos,starts)
    short_packed=pack_variants(short,refs)
    family_index=[{v[0]:i for i,v in enumerate(f)} for f in families]
    short_scores=np.asarray([solos[a+idx[v[0]]] for a,f,idx in zip(starts,short,family_index) for v in f])
    prune_s=perf_counter()-t
    four=choose(short,short_packed,short_scores,args)
    all_seams=choose(families,packed,solos,args)
    four[3].update(solo_s=all_solo_s,selection_s=prune_s)
    all_seams[3].update(solo_s=all_solo_s,selection_s=0.)
    return four,all_seams


def original_proposal(args,routes):
    t=perf_counter()
    m=len(routes)
    selected,certificate,_,solo,active,pairs=joint_order(args,m)
    blocks=routes+tuple(route[::-1] for route in routes)
    giant=tuple(node for i in selected for node in blocks[i])
    order=[(i%m,i//m,0) for i in selected]
    # The frozen R109 entry point exposes the combined graph and matching time.
    metrics=dict(graph_s=perf_counter()-t,matching_s=0.,solo_s=0.,selection_s=0.,
                 variants=2*m,paired=pairs,edges=active,solo_gain_U=solo)
    return giant,certificate,order,metrics


def evaluate(donor,index):
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    if task.identity()!=donor["identity"]:
        raise ValueError("Original data identity changed")
    state=donor["state"]
    routes=state["routes"]
    with core.operation_scope(task):
        original=task.evaluate(routes,audit=True)
        if not original["independently_audited"] or abs(original["net_benefit_U"]-state["U"])>EPS:
            raise ValueError("An archived parent failed the original independent business objective")
        args=pack(task,routes)
        joint=original_proposal(args,routes)
        four,all_seams=expanded_proposals(args,routes)
        outcomes={}
        exact=new_exact()
        arms=np.random.default_rng([72479,index]).permutation(MODES)
        for mode in arms:
            order,certificate,selection,costs={"joint":joint,"four":four,"all_seams":all_seams}[mode]
            if len(order)!=donor["size"] or set(order)!=set(range(1,donor["size"]+1)):
                raise ValueError("A route-block candidate changes required customer membership")
            t=perf_counter()
            result=exact(task,order)
            delta=result["strict_U"]-state["U"]
            if delta+EPS<certificate:
                raise ValueError("Disjoint oriented-block certificate exceeds the global strict Split")
            costs["split_s"]=perf_counter()-t
            costs["total_s"]=sum(costs[k] for k in ("graph_s","matching_s","solo_s","selection_s","split_s"))
            outcomes[mode]=dict(gain_U=delta,certificate_U=certificate,residual_U=delta-certificate,
                                cut_order=selection,giant_order=order,routes=result["routes"],
                                audit_error_U=result["audit_error_U"],costs=costs)
    durable=ROOT/"round109/strict01"/f"{donor['source']}_{donor['case']}_{donor['seed']}.json"
    earlier=core.read(durable)["outcomes"]["joint"]["gain_U"]
    if abs(earlier-outcomes["joint"]["gain_U"])>EPS:
        raise ValueError("Frozen joint orientation no longer reproduces the archived objective")
    return dict(case=donor["case"],source=donor["source"],seed=donor["seed"],N=donor["size"],
                donor=donor["history_file"],parent_U=state["U"],arms=outcomes,audits=4)


def summarize(rows):
    mothers=[]
    for case in sorted({r["case"] for r in rows}):
        family=[r for r in rows if r["case"]==case]
        means={m:fmean(r["arms"][m]["gain_U"] for r in family) for m in MODES}
        oracle_low=fmean(max(r["arms"][m]["gain_U"] for m in LOW_COST) for r in family)
        oracle=fmean(max(r["arms"][m]["gain_U"] for m in MODES) for r in family)
        mothers.append(dict(case=case,states=len(family),gain_U=means,oracle_low_U=oracle_low,oracle_U=oracle))
    means={m:fmean(r["gain_U"][m] for r in mothers) for m in MODES}
    oracle_low=fmean(r["oracle_low_U"] for r in mothers)
    oracle=fmean(r["oracle_U"] for r in mothers)
    costs=("variants","graph_s","matching_s","solo_s","selection_s","split_s","total_s")
    delta={m:means["all_seams"]-means[m] for m in LOW_COST}
    wins=sum(r["gain_U"]["all_seams"]>max(r["gain_U"][m] for m in LOW_COST)+EPS for r in mothers)
    return dict(states=len(rows),mothers=len(mothers),mean_U=means,delta_U=delta,wins_both=wins,
                gate=min(delta.values())>=1.-EPS and wins>=2,
                low_oracle_over_four_U=oracle_low-means["four"],
                low_oracle_over_best_U=oracle_low-max(means[m] for m in LOW_COST),
                full_oracle_over_all_U=oracle-means["all_seams"],
                costs={m:{key:fmean(r["arms"][m]["costs"][key] for r in rows) for key in costs} for m in MODES},
                per_mother=mothers)


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    started,cpu_started=perf_counter(),process_time()
    donors=list(registered_states())
    if len(donors)!=34:
        raise ValueError("Expected all 34 archived route-block parents")
    if smoke:
        donors=[next(r for r in donors if r["source"]==s) for s in SOURCES]
    output.mkdir(parents=True,exist_ok=False)
    first=donors[0]
    task,_,_=first["panel"].task(first["case"],first["size"])
    t=perf_counter()
    with core.operation_scope(task):
        routes=first["state"]["routes"]
        args=pack(task,routes)
        original_proposal(args,routes)
        expanded_proposals(args,routes)
    warm_s=perf_counter()-t
    core.write(output/"plan.json",dict(cpu=cpu,smoke=smoke,warm_s=warm_s,arms=MODES,
                                       parents=[r["history_file"] for r in donors]))
    rows=[]
    for index,donor in enumerate(donors):
        row=evaluate(donor,index)
        core.write(output/f"{row['source']}_{row['case']}_{row['seed']}.json",row)
        rows.append(row)
        print(row["source"],row["case"],row["seed"],{m:round(r["gain_U"],6) for m,r in row["arms"].items()},flush=True)
    suites={s:summarize([r for r in rows if r["source"]==s]) for s in SOURCES}
    all_arms=[a for r in rows for a in r["arms"].values()]
    receipt=dict(status="COMPLETE",smoke=smoke,gate=not smoke and all(suites[s]["gate"] for s in ("GH","XTW")),
                 parents=len(rows),endpoints=len(all_arms),audits=sum(r["audits"] for r in rows),
                 max_residual_U=max(abs(a["residual_U"]) for a in all_arms),
                 max_exact_U_error=max(a["audit_error_U"] for a in all_arms),
                 max_variants=max(a["costs"]["variants"] for a in all_arms),cpu=cpu,
                 cpu_s=process_time()-cpu_started,wall_s=perf_counter()-started,warm_s=warm_s,by_source=suites)
    core.write(output/"summary.json",receipt)
    print(receipt["gate"],{s:suites[s]["delta_U"] for s in SOURCES},receipt["wall_s"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,default=7)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    run(args.output,args.cpu,args.smoke)
