"""Train seam preferences against exact graph-level add-one matching credit."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"round115"))
from seam_preference import (AXES, EPS, FEATURES, LEARNED, SOURCES, build_inputs,
                             choose, core, dp_edges, fit_outer, new_exact, np, pack, pack_variants,
                             predict, registered_states, selected_variants)
from cyclic_matching import matching_pairs

LEGACY=("solo","physical","uniform","linear","neural")
NEW=("marginal_linear","marginal_neural")
R115=ROOT/"round115/strict01"


def fixed_ids(inputs):
    ids=[]
    starts=inputs["packed"][3]
    for a,b,required in zip(starts,starts[1:],inputs["mandatory"]):
        extra=[i for i in range(b-a) if i not in required]
        extra.sort(key=lambda i:-round(float(inputs["solo"][a+i])/EPS))
        ids.append(a+np.asarray([*required,*extra[:4-len(required)]],dtype=np.int32))
    return ids


def encode_pair_matrix(pair_price,selected):
    combined=np.maximum(pair_price,pair_price.T)
    to_selected=np.column_stack([combined[:,group].max(axis=1) for group in selected])
    base=np.stack([to_selected[group].max(axis=0) for group in selected])
    return to_selected,base


def matching_value(weight):
    return matching_pairs(weight)[1]


def exact_graph_labels(task,routes,inputs):
    nodes,d,params,*_=pack(task,routes)
    order,offsets,refs,starts=inputs["packed"]
    scores,_,_,_=dp_edges(nodes,d,params,order,offsets,refs)
    selected=fixed_ids(inputs)
    site=inputs["solo"]
    route_so=np.asarray([max(site[group]) for group in selected])
    solo_total=float(route_so.sum())
    to_selected,base=encode_pair_matrix(scores,selected)
    base_res=base-route_so[:,None]-route_so[None,:]
    np.fill_diagonal(base_res,0.)
    base_weight=matching_value(base_res)
    labels=np.zeros(len(site))
    cache={}
    branched=0
    audited=None
    m=len(selected)

    def without(*ids):
        key=tuple(sorted(map(int,ids)))
        if key not in cache:
            keep=[i for i in range(m) if i not in key]
            cache[key]=matching_value(base_res[np.ix_(keep,keep)])
        return cache[key]

    for i,(a,b,k) in enumerate(zip(starts,starts[1:],selected)):
        usable=np.asarray([v for v in range(a,b) if v not in k],dtype=np.int32)
        if not len(usable):
            continue
        solo_delta=np.maximum(0.,site[usable]-route_so[i])
        updated_matrix=np.maximum(base[i],to_selected[usable])-route_so[i]-route_so[None,:]
        updated_matrix[:,i]=0.
        changed=np.flatnonzero((solo_delta>EPS)|np.any((updated_matrix>EPS)&(updated_matrix>base_res[i]+EPS),axis=1))
        for idx in changed:
            v=usable[idx]
            increment=float(solo_delta[idx])
            row=updated_matrix[idx]
            best=increment+without(i)
            for j in np.flatnonzero(row-increment>EPS):
                best=max(best,float(row[j])+without(i,j))
            delta=best-base_weight
            branched+=1
            if delta<-EPS:
                raise ValueError("Adding an exact variant weakened the original feasible matching")
            if delta>EPS:
                labels[v]=delta
                if audited is None:
                    trial=base_res.copy()
                    trial[i,:]=trial[:,i]=row-increment
                    trial[i,i]=0.
                    recomputed=increment+matching_value(trial)-base_weight
                    if abs(recomputed-delta)>EPS:
                        raise ValueError("Deleted-node matching formula fails full graph audit")
                    audited=abs(recomputed-delta)
    return labels,dict(base_certificate_U=solo_total+base_weight,positive_variants=int(np.count_nonzero(labels>EPS)),
                       added_candidates=branched,removed_graphs=len(cache),full_recompute_error_U=audited,
                       max_graph_add_U=float(labels.max()))


def gather(output,donors):
    labels_dir=output/"labels"
    labels_dir.mkdir()
    rows=[]
    independent=[]
    for index,d in enumerate(donors):
        t=perf_counter()
        task,_,_=d["panel"].task(d["case"],d["size"])
        routes=d["state"]["routes"]
        stem=f"{d['source']}_{d['case']}_{d['seed']}"
        legacy=core.read(R115/f"{stem}.json")
        with core.operation_scope(task):
            inputs=build_inputs(task,routes)
            labels,receipt=exact_graph_labels(task,routes,inputs)
        with np.load(R115/"labels"/f"{stem}.npz",allow_pickle=False) as original:
            if not np.array_equal(inputs["x"],original["x"]) or not np.array_equal(inputs["packed"][3],original["route_offsets"]):
                raise ValueError("New marginal labels do not use identical original feature vectors and variant groups")
        if abs(legacy["parent_U"]-d["state"]["U"])>EPS or task.identity()!=d["identity"]:
            raise ValueError("Archived forecast controls were not evaluated on the same original state")
        row=dict(case=d["case"],source=d["source"],seed=d["seed"],size=d["size"],index=index,
                 inputs=inputs,labels=np.column_stack((labels,labels)),legacy=legacy,receipt=receipt)
        rows.append(row)
        independent.append({**{k:row[k] for k in ("case","source","seed","size","index")},
                            "source_file":d["history_file"],"label_s":perf_counter()-t,**receipt})
        np.savez_compressed(labels_dir/f"{stem}.npz",marginal_U=labels,route_offsets=inputs["packed"][3],
                            baseline_variants=np.concatenate(fixed_ids(inputs)))
    core.write(output/"label_receipt.json",dict(rows=independent,features=FEATURES,feature_source="round115/strict01/labels"))
    return rows


def label_support(rows):
    output={}
    for source in SOURCES:
        family=defaultdict(list)
        for r in rows:
            if r["source"]==source:
                family[r["case"]].append(r)
        means=[fmean(r["receipt"]["max_graph_add_U"] for r in group) for group in family.values()]
        all_instances=[r for group in family.values() for r in group]
        output[source]=dict(mothers=len(means),positive_mothers=sum(v>EPS for v in means),max_add_mean_U=fmean(means),
                            positive_parents=sum(x["receipt"]["positive_variants"]>0 for x in all_instances),
                            positive_variants=sum(x["receipt"]["positive_variants"] for x in all_instances),
                            variants=sum(len(x["labels"]) for x in all_instances))
    return output


def assess(donor,row,models):
    state=donor["state"]
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    with core.operation_scope(task):
        price=task.evaluate(state["routes"],audit=True)
        if task.identity()!=donor["identity"] or not price["independently_audited"] or abs(price["net_benefit_U"]-state["U"])>EPS:
            raise ValueError("Original state cannot be strictly repriced")
        args=pack(task,state["routes"])
        inputs=row["inputs"]
        exact=new_exact()
        results={}
        for axis in AXES:
            results[axis]={}
            for mode in LEARNED:
                t=perf_counter()
                score=predict(models[axis][row["index"]][mode],inputs["x"])
                inference_s=perf_counter()-t
                t=perf_counter()
                families,solos=selected_variants(inputs,score,mode,row["index"])
                packed=pack_variants(families,args[-1])
                selection_s=perf_counter()-t
                sequence,certificate,selected,cost=choose(families,packed,solos,args)
                if len(sequence)!=row["size"] or set(sequence)!=set(range(1,row["size"]+1)):
                    raise ValueError("Marginal model variant selection changes client coverage")
                t=perf_counter()
                strict=exact(task,sequence)
                split_s=perf_counter()-t
                gain=strict["strict_U"]-state["U"]
                if gain+EPS<certificate:
                    raise ValueError("Full exact Split violates the marginal model proposal certificate")
                charged=inputs["solo_s"]+inputs["feature_s"]+inference_s+selection_s+cost["graph_s"]+cost["matching_s"]+split_s
                results[axis][f"marginal_{mode}"]=dict(gain_U=gain,routes=strict["routes"],seams=selected,
                    variants=cost["variants"],certificate_U=certificate,strict_error_U=strict["audit_error_U"],
                    inference_s=inference_s,feature_s=inputs["feature_s"],graph_s=cost["graph_s"],
                    selection_s=selection_s,split_s=split_s,charged_s=charged)
    legacy={axis:{m:row["legacy"]["fold_arms"][axis][m]["gain_U"] for m in LEGACY} for axis in AXES}
    return dict(case=row["case"],source=row["source"],seed=row["seed"],size=row["size"],parent_U=state["U"],
                original=legacy,new=results,all_seams_U=row["legacy"]["full_gain_U"],audits=5)


def summarize(rows,axis,source):
    families=defaultdict(list)
    for r in rows:
        if r["source"]==source:
            families[r["case"]].append(r)
    by_mother=[]
    for case,group in sorted(families.items()):
        old={m:fmean(r["original"][axis][m] for r in group) for m in LEGACY}
        new={m:fmean(r["new"][axis][m]["gain_U"] for r in group) for m in NEW}
        by_mother.append(dict(case=case,gain_U=dict(old,**new),all_seams_U=fmean(r["all_seams_U"] for r in group)))
    means={m:fmean(r["gain_U"][m] for r in by_mother) for m in (*LEGACY,*NEW)}
    old=max(LEGACY,key=means.get)
    strongest=max((*LEGACY,NEW[0]),key=means.get)
    differences=[r["gain_U"][NEW[1]]-r["gain_U"][strongest] for r in by_mother]
    costs=("inference_s","feature_s","graph_s","selection_s","split_s","charged_s")
    observed=[r for g in families.values() for r in g]
    return dict(mothers=len(by_mother),states=len(observed),gain_U=means,previous_control=old,
                vs_previous={m:means[m]-means[old] for m in NEW},strongest=strongest,marginal_neural_delta_U=fmean(differences),
                wins=sum(d>EPS for d in differences),losses=sum(d<-EPS for d in differences),
                marginal_neural_over_marginal_linear_U=means[NEW[1]]-means[NEW[0]],
                all_seams_U=fmean(r["all_seams_U"] for r in by_mother),per_mother=by_mother,
                costs={m:{k:fmean(r["new"][axis][m][k] for r in observed) for k in costs} for m in NEW})


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    start,cpu_start=perf_counter(),process_time()
    donors=list(registered_states())
    if len(donors)!=34 or len({r["case"] for r in donors})!=18:
        raise ValueError("Expected all 34 archived R115 donor states")
    output.mkdir(parents=True,exist_ok=False)
    label_start=perf_counter()
    rows=gather(output,donors)
    label_s=perf_counter()-label_start
    support=label_support(rows)
    eligible=all(support[s]["positive_mothers"]>=2 and support[s]["max_add_mean_U"]>=0.2-EPS for s in ("GH","XTW"))
    common=dict(status="COMPLETE",cpu=cpu,label_s=label_s,support=support,eligible=eligible,
                parents=len(rows),mothers=len({r["case"] for r in rows}))
    if not eligible:
        core.write(output/"summary.json",dict(common,gate=False,wall_s=perf_counter()-start,cpu_s=process_time()-cpu_start))
        print("LABEL_GATE_FAILED",support,flush=True)
        return
    models,folds={},{}
    weights=output/"weights"
    weights.mkdir()
    for axis in AXES:
        models[axis],folds[axis]=fit_outer(rows,axis,weights)
    core.write(output/"folds.json",folds)
    scored=[]
    for donor,row in zip(donors,rows):
        result=assess(donor,row,models)
        scored.append(result)
        core.write(output/f"{row['source']}_{row['case']}_{row['seed']}.json",result)
        print(row["source"],row["case"],row["seed"],
              {a:round(result["new"][a][NEW[1]]["gain_U"],6) for a in AXES},flush=True)
    metrics={a:{s:summarize(scored,a,s) for s in SOURCES} for a in AXES}
    gate=all(metrics[a][s]["marginal_neural_delta_U"]>EPS and metrics[a][s]["wins"]>=2
             for a in AXES for s in ("GH","XTW"))
    audits=sum(r["audits"] for r in scored)
    result=dict(common,gate=gate,metrics=metrics,audits=audits,full_strict_splits=audits-len(scored),
                folds={a:len(folds[a]) for a in AXES},fit_s=sum(x["fit_s"] for z in folds.values() for x in z),
                max_strict_error_U=max(v["strict_error_U"] for r in scored for z in r["new"].values() for v in z.values()),
                wall_s=perf_counter()-start,cpu_s=process_time()-cpu_start)
    core.write(output/"summary.json",result)
    print(gate,{a:{s:z["marginal_neural_delta_U"] for s,z in m.items()} for a,m in metrics.items()},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--cpu",default=7,type=int)
    args=parser.parse_args()
    run(args.output,args.cpu)
