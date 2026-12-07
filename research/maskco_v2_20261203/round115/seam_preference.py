"""Learn cheap directed cyclic-seam filters from exact incident boundary gains."""

import argparse
from collections import defaultdict
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[name]="1"

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"round111"))
from cyclic_matching import (EPS, block_values, choose, core, cyclic_family, dp_edges,
                             new_exact, njit, np, pack, pack_variants, registered_states)

SOURCES=("VRPPDL","GH","XTW")
AXES=("case","source")
FIXED=("solo","physical","uniform")
LEARNED=("linear","neural")
CONTROLS=(*FIXED,"linear")
FEATURES=("solo_gain","solo_regret","length","load_share","direction","shift_fraction",
          "own_boundary_saving","head_depot","tail_depot","head_open","head_close","tail_open","tail_close",
          "head_service","tail_service","in_distance","out_distance","in_saving","out_saving",
          "in_quality_margin","out_quality_margin","in_feasible","out_feasible")


@njit
def bridge_features(nodes,d,params,owner):
    count=len(nodes)
    speed,rate,minimum=params[0],params[1],params[2]
    fallback=np.max(d)+1.
    vin=np.full(count,fallback)
    vout=np.full(count,fallback)
    best_in=np.zeros(count)
    best_out=np.zeros(count)
    qin=np.zeros(count)
    qout=np.zeros(count)
    cin=np.zeros(count)
    cout=np.zeros(count)
    for i in range(1,count):
        for j in range(1,count):
            if owner[i]==owner[j]:
                continue
            travel=d[i,j]/speed
            slack=nodes[j,5]-nodes[i,4]-nodes[i,6]-travel
            quality=1.-minimum-rate*(nodes[i,6]+travel+nodes[j,6])
            if slack<-1e-7 or quality<-1e-7:
                continue
            saving=d[i,0]+d[0,j]-d[i,j]
            cin[j]+=1
            cout[i]+=1
            best_in[j]=max(best_in[j],saving)
            best_out[i]=max(best_out[i],saving)
            if d[i,j]<vin[j]:
                vin[j],qin[j]=d[i,j],quality
            if d[i,j]<vout[i]:
                vout[i],qout[i]=d[i,j],quality
    return vin,vout,best_in,best_out,qin,qout,cin,cout


def build_inputs(task,routes):
    args=pack(task,routes)
    nodes,d,params,_,_,refs=args
    t=perf_counter()
    families=tuple(cyclic_family(route) for route in routes)
    packed=pack_variants(families,refs)
    order,offsets,reference,starts=packed
    prefix,_,_=block_values(nodes,d,params,order,offsets)
    solos=prefix[np.arange(len(reference)),np.diff(offsets)]-reference
    owned=np.repeat(np.arange(len(routes)),np.diff(starts))
    strongest=np.asarray([max(solos[a:b]) for a,b in zip(starts,starts[1:])])
    mandatory=[tuple(dict.fromkeys((0,next(i for i,v in enumerate(f) if v[0]==r[::-1]))))
               for f,r in zip(families,routes)]
    solo_s=perf_counter()-t
    t=perf_counter()
    owner=np.full(len(nodes),-1,dtype=np.int32)
    for i,route in enumerate(routes):
        owner[np.asarray(route)]=i
    vin,vout,best_in,best_out,qin,qout,cin,cout=bridge_features(nodes,d,params,owner)
    flat=[v for family in families for v in family]
    x=np.empty((len(flat),len(FEATURES)))
    for k,(seq,direction,shift) in enumerate(flat):
        head,tail=seq[0],seq[-1]
        route=owned[k]
        x[k]=(solos[k],strongest[route]-solos[k],len(seq),sum(nodes[i,3] for i in seq)/params[6],
              direction,shift/len(seq),d[tail,0]+d[0,head]-d[tail,head],d[0,head],d[tail,0],
              nodes[head,4],nodes[head,5],nodes[tail,4],nodes[tail,5],nodes[head,6],nodes[tail,6],
              vin[head],vout[tail],best_in[head],best_out[tail],qin[head],qout[tail],cin[head],cout[tail])
    feature_s=perf_counter()-t
    physical=np.maximum(x[:,17],x[:,18])
    return dict(families=families,packed=packed,solo=solos,physical=physical,mandatory=mandatory,
                x=np.sign(x)*np.log1p(np.abs(x)),solo_best=strongest,owned=owned,
                solo_s=solo_s,feature_s=feature_s)


def exact_labels(task,routes,inputs):
    nodes,d,params,*_=pack(task,routes)
    order,offsets,refs,starts=inputs["packed"]
    gains,_,_,_=dp_edges(nodes,d,params,order,offsets,refs)
    best=inputs["solo_best"][inputs["owned"]]
    gains-=best[:,None]
    gains-=best[None,:]
    for a,b in zip(starts,starts[1:]):
        gains[a:b,a:b]=0.
    gains[gains<=EPS]=0.
    return np.column_stack((gains.max(axis=0),gains.max(axis=1)))


def train_pairs(rows):
    features=[]
    left=[]
    right=[]
    weights=[]
    mothers=[]
    offset=0
    for row in rows:
        inputs=row["inputs"]
        y=np.max(row["labels"],axis=1)
        rng=np.random.default_rng([72483,row["index"]])
        for a,b,required in zip(inputs["packed"][3],inputs["packed"][3][1:],inputs["mandatory"]):
            pool=np.asarray([i for i in range(b-a) if i not in required],dtype=np.int32)
            n=len(pool)
            if n<2:
                continue
            indices=a+pool
            features.append(inputs["x"][indices])
            i,j=np.triu_indices(n,1)
            differences=y[indices[i]]-y[indices[j]]
            informative=np.flatnonzero(np.abs(differences)>EPS)
            if len(informative)>64:
                informative=rng.choice(informative,64,replace=False)
            i,j,difference=i[informative],j[informative],differences[informative]
            left.extend(offset+np.where(difference>0,i,j))
            right.extend(offset+np.where(difference>0,j,i))
            weights.extend(np.sqrt(np.abs(difference)/row["size"]))
            mothers.extend([row["case"]]*len(difference))
            offset+=n
    if not weights:
        raise ValueError("The training fold contains no strictly different seam labels")
    x=np.concatenate(features)
    left,right=np.asarray(left,dtype=np.int32),np.asarray(right,dtype=np.int32)
    w=np.asarray(weights)
    w=np.minimum(w,np.quantile(w,.9))
    totals=defaultdict(float)
    for mother,value in zip(mothers,w):
        totals[mother]+=value
    w/=np.asarray([totals[m] for m in mothers])
    w/=w.sum()
    center=x.mean(axis=0)
    scale=x.std(axis=0)
    scale[scale<1e-12]=1.
    return ((x-center)/scale,left,right,w,center,scale,len(totals))


def fit(training,neural):
    x,left,right,weight,center,scale,_=training
    d=x.shape[1]
    rng=np.random.default_rng(72485)
    params=([rng.normal(0,1/np.sqrt(d),(d,8)),np.zeros(8),rng.normal(0,1/np.sqrt(8),8)]
            if neural else [np.zeros(d)])
    first=[np.zeros_like(p) for p in params]
    second=[np.zeros_like(p) for p in params]
    for step in range(1,181):
        h=np.tanh(x@params[0]+params[1]) if neural else x
        score=h@params[-1]
        diff=score[left]-score[right]
        error=-weight*np.exp(-np.logaddexp(0.,diff))
        delta=np.bincount(left,weights=error,minlength=len(x))-np.bincount(right,weights=error,minlength=len(x))
        gradients=[h.T@delta+.002*params[-1]]
        if neural:
            dh=(delta[:,None]*params[-1])*(1-h*h)
            gradients=[x.T@dh+.002*params[0],dh.sum(axis=0),*gradients]
        for p,g,m,v in zip(params,gradients,first,second):
            m[:]=.9*m+.1*g
            v[:]=.999*v+.001*g*g
            p-=.02*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    model=dict(center=center,scale=scale,weight=params[-1])
    if neural:
        model.update(hidden=params[0],bias=params[1])
    return model


def predict(model,x):
    z=(x-model["center"])/model["scale"]
    if "hidden" in model:
        z=np.tanh(z@model["hidden"]+model["bias"])
    return z@model["weight"]


def fit_outer(rows,axis,output):
    observations={}
    membership=[]
    for i,held in enumerate(sorted({r[axis] for r in rows})):
        train=[r for r in rows if r[axis]!=held]
        test=[r for r in rows if r[axis]==held]
        train_mothers=sorted({r["case"] for r in train})
        test_mothers=sorted({r["case"] for r in test})
        if set(train_mothers)&set(test_mothers):
            raise ValueError("A mother crosses the declared outer fold")
        t=perf_counter()
        training=train_pairs(train)
        models={m:fit(training,m=="neural") for m in LEARNED}
        fitted_s=perf_counter()-t
        for m,value in models.items():
            np.savez(output/f"{axis}_{i:02d}_{m}.npz",**value)
        for r in test:
            observations[r["index"]]=models
        membership.append(dict(fold=i,held=held,train_mothers=train_mothers,test_mothers=test_mothers,train_states=len(train),
                               test_states=len(test),weighted_mothers=training[-1],training_pairs=len(training[1]),fit_s=fitted_s))
    return observations,membership


def selected_variants(inputs, score, mode, index):
    families=inputs["families"]
    starts=inputs["packed"][3]
    rng=np.random.default_rng([72487,index])
    chosen=[]
    scores=[]
    for a,family,required in zip(starts,families,inputs["mandatory"]):
        extra=[i for i in range(len(family)) if i not in required]
        if mode=="uniform":
            pool=rng.permutation(extra)[:4-len(required)]
        else:
            pool=sorted(extra,key=(lambda i:-round(float(score[a+i])/EPS))
                        if mode=="solo" else (lambda i:-score[a+i]))[:4-len(required)]
        ids=[*required,*map(int,pool)]
        chosen.append(tuple(family[i] for i in ids))
        scores.extend(inputs["solo"][a+np.asarray(ids)])
    return tuple(chosen),np.asarray(scores)


def assess(donor,row,models):
    task,_,_=donor["panel"].task(donor["case"],donor["size"])
    state=donor["state"]
    if task.identity()!=donor["identity"]:
        raise ValueError("Archived task identity changed")
    inputs=row["inputs"]
    with core.operation_scope(task):
        parent=task.evaluate(state["routes"],audit=True)
        if not parent["independently_audited"] or abs(parent["net_benefit_U"]-state["U"])>EPS:
            raise ValueError("Archived parent fails the original business objective")
        args=pack(task,state["routes"])
        exact=new_exact()
        def apply(mode,score,scoring_s):
            t=perf_counter()
            families,solos=selected_variants(inputs,score,mode,row["index"])
            packed=pack_variants(families,args[-1])
            selection_s=perf_counter()-t
            sequence,certificate,selected,cost=choose(families,packed,solos,args)
            if len(sequence)!=row["size"] or set(sequence)!=set(range(1,row["size"]+1)):
                raise ValueError("A screened action changes customer coverage")
            stamp=perf_counter()
            strict=exact(task,sequence)
            split_s=perf_counter()-stamp
            gain=strict["strict_U"]-state["U"]
            if gain+EPS<certificate:
                raise ValueError("A screened action's feasible lower bound fails strict Split audit")
            feature_s=inputs["feature_s"] if mode in (*LEARNED,"physical") else 0.
            charged_s=inputs["solo_s"]+feature_s+scoring_s+selection_s+cost["graph_s"]+cost["matching_s"]+split_s
            return dict(gain_U=gain,certificate_U=certificate,routes=strict["routes"],seams=selected,variants=cost["variants"],
                        solo_s=inputs["solo_s"],feature_s=feature_s,inference_s=scoring_s,
                        selection_s=selection_s,split_s=split_s,graph_s=cost["graph_s"],matching_s=cost["matching_s"],
                        audited_error_U=strict["audit_error_U"],charged_s=charged_s)
        fixed={m:apply(m,inputs[m] if m!="uniform" else None,0.) for m in FIXED}
        evaluation={}
        for axis in AXES:
            evaluation[axis]=dict(fixed)
            for m,model in models[axis][row["index"]].items():
                start=perf_counter()
                score=predict(model,inputs["x"])
                inference_s=perf_counter()-start
                evaluation[axis][m]=apply(m,score,inference_s)
    frozen=ROOT/"round111/strict01"/f"{row['source']}_{row['case']}_{row['seed']}.json"
    original=core.read(frozen)["arms"]
    if abs(fixed["solo"]["gain_U"]-original["four"]["gain_U"])>EPS:
        raise ValueError("The existing strict solo control no longer reproduces R111")
    return dict(case=row["case"],source=row["source"],seed=row["seed"],size=row["size"],
                parent_U=state["U"],full_gain_U=original["all_seams"]["gain_U"],fold_arms=evaluation,
                audits=1+len(FIXED)+len(AXES)*len(LEARNED))


def summarize(rows,axis,source):
    groups=defaultdict(list)
    for row in rows:
        if row["source"]==source:
            groups[row["case"]].append(row)
    mother_rows=[]
    for case,group in sorted(groups.items()):
        gains={m:fmean(r["fold_arms"][axis][m]["gain_U"] for r in group) for m in (*CONTROLS,"neural")}
        mother_rows.append(dict(case=case,gain_U=gains,full_gain_U=fmean(r["full_gain_U"] for r in group)))
    means={m:fmean(r["gain_U"][m] for r in mother_rows) for m in (*CONTROLS,"neural")}
    control=max(CONTROLS,key=means.get)
    deltas=[r["gain_U"]["neural"]-r["gain_U"][control] for r in mother_rows]
    cost_keys=("solo_s","feature_s","inference_s","selection_s","split_s","graph_s","matching_s","charged_s")
    return dict(states=sum(map(len,groups.values())),mothers=len(groups),gain_U=means,control=control,
                neural_delta_U=fmean(deltas),wins=sum(d>EPS for d in deltas),losses=sum(d<-EPS for d in deltas),
                full_gain_U=fmean(r["full_gain_U"] for r in mother_rows),per_mother=mother_rows,
                costs={m:{k:fmean(r["fold_arms"][axis][m][k] for g in groups.values() for r in g) for k in cost_keys}
                       for m in (*CONTROLS,"neural")})


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    started,cpu_started=perf_counter(),process_time()
    donors=list(registered_states())
    if len(donors)!=34 or len({d["case"] for d in donors})!=18:
        raise ValueError("Expected the 34 states and 18 mothers from R111")
    output.mkdir(parents=True,exist_ok=False)
    labels_dir=output/"labels"
    labels_dir.mkdir()
    weights_dir=output/"weights"
    weights_dir.mkdir()
    rows=[]
    t=perf_counter()
    for index,d in enumerate(donors):
        task,_,_=d["panel"].task(d["case"],d["size"])
        routes=d["state"]["routes"]
        with core.operation_scope(task):
            data=build_inputs(task,routes)
            labels=exact_labels(task,routes,data)
        row=dict(case=d["case"],source=d["source"],seed=d["seed"],size=d["size"],index=index,inputs=data,labels=labels)
        rows.append(row)
        suffix=f"{d['source']}_{d['case']}_{d['seed']}"
        directions=np.asarray([[x[1],x[2]] for f in data["families"] for x in f],dtype=np.int32)
        np.savez_compressed(labels_dir/f"{suffix}.npz",x=data["x"],labels_in_out_U=labels,route_offsets=data["packed"][3],
                            directions_shifts=directions,solo_U=data["solo"])
    label_s=perf_counter()-t
    core.write(output/"label_manifest.json",dict(features=FEATURES,labels="incoming,outgoing",
               parents=[{**{k:r[k] for k in ("case","source","seed","size","index")}, "source_file":d["history_file"]}
                        for r,d in zip(rows,donors)]))
    models={}
    folds={}
    for axis in AXES:
        models[axis],folds[axis]=fit_outer(rows,axis,weights_dir)
    core.write(output/"folds.json",folds)
    scored=[]
    for donor,row in zip(donors,rows):
        result=assess(donor,row,models)
        core.write(output/f"{row['source']}_{row['case']}_{row['seed']}.json",result)
        scored.append(result)
        print(row["source"],row["case"],row["seed"],{a:round(result["fold_arms"][a]["neural"]["gain_U"],6) for a in AXES},flush=True)
    measures={axis:{source:summarize(scored,axis,source) for source in SOURCES} for axis in AXES}
    gate=all(measures[a][s]["neural_delta_U"]>EPS and measures[a][s]["wins"]>=2 for a in AXES for s in ("GH","XTW"))
    label_by_source={s:dict(variants=sum(len(r["labels"]) for r in rows if r["source"]==s),
                            positive_variants=sum(int(np.count_nonzero(np.max(r["labels"],axis=1)>EPS)) for r in rows if r["source"]==s),
                            positive_parents=sum(bool(np.any(r["labels"]>EPS)) for r in rows if r["source"]==s))
                     for s in SOURCES}
    summary=dict(status="COMPLETE",gate=gate,parents=len(rows),mothers=len({r["case"] for r in rows}),
                 audits=sum(r["audits"] for r in scored),full_strict_splits=sum(r["audits"]-1 for r in scored),
                 feature_count=len(FEATURES),labels=label_by_source,folds={a:len(value) for a,value in folds.items()},
                 fit_s=sum(f["fit_s"] for fold in folds.values() for f in fold),label_generation_s=label_s,
                 wall_s=perf_counter()-started,cpu_s=process_time()-cpu_started,cpu=cpu,measures=measures)
    core.write(output/"summary.json",summary)
    print(gate,{a:{s:m["neural_delta_U"] for s,m in d.items()} for a,d in measures.items()},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--cpu",type=int,default=7)
    args=parser.parse_args()
    run(args.output,args.cpu)
