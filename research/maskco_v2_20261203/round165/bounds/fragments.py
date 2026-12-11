"""Two-delivery fragment relaxation and full-graph integer dual certificates."""
import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from calculate import HERE, V2, ProjectionTask
from capacity import min_routes

UNIT=1_000_000


def fragments(row):
    task=ProjectionTask(row)
    n=row["N"]
    nodes=np.asarray(row["nodes"],float)
    demand,a,b,service=nodes[:,3],nodes[:,4],nodes[:,5],nodes[:,6].copy()
    service[0]=0
    km=np.asarray(task.ins["distance"])
    time=km/task.c["routing"]["speed_km_per_min"]
    fare=km*task.c["money"]["distance_U_per_km"]+time*task.model.cold
    quality=demand*task.model.price*task.model.rate
    p,i=np.indices((n+1,n))
    i=i+1
    elapsed=time[0,p]+service[p]+time[p,i]+service[i]
    latest=np.minimum.reduce([np.full_like(elapsed,b[0]),b[p]-time[0,p],b[i]-elapsed+service[i],
                              b[0]-elapsed-time[i,0]])
    wait=np.maximum(0.,a[i]-b[p]-service[p]-time[p,i])
    age=np.maximum(elapsed+wait,a[i]+service[i]-latest)
    first_cost=fare[p,i]+task.model.cold*(wait+service[i])+quality[i]*age
    # Omitting infeasible paths only requires necessary feasibility tests.
    earliest=np.maximum(a[i],np.maximum(a[p],a[0]+time[0,p])+service[p]+time[p,i])
    cap=task.c["routing"]["capacity_kg"]+1.e-7
    valid=(p!=i)&(demand[p]+demand[i]<=cap)&(earliest<=b[i]+1.e-7)
    def down(x):
        return np.floor((x-1.e-7)*UNIT).astype(np.int64)
    customers=np.arange(1,n+1)
    # p is the boundary before a fragment, i and j are newly visited customers.
    # A zero j terminates at the depot, and i=j=0 is an empty final return.
    parts=[(customers,np.zeros(n,int),np.zeros(n,int),down(fare[1:,0]))]
    parts.append((p[valid],i[valid],np.zeros(valid.sum(),int),down((first_cost+fare[i,0])[valid])))
    for j in customers:
        end_age=elapsed+time[i,j]+service[j]
        last_depart=np.minimum.reduce([latest,b[j]-end_age+service[j],b[0]-end_age-time[j,0]])
        wait_j=np.maximum(0.,a[j]-b[i]-service[i]-time[i,j])
        age_j=np.maximum(age+time[i,j]+wait_j+service[j],a[j]+service[j]-last_depart)
        delta=fare[i,j]+task.model.cold*(wait_j+service[j])+quality[j]*age_j
        ok=valid&(p!=j)&(i!=j)&(demand[p]+demand[i]+demand[j]<=cap)&(earliest+service[i]+time[i,j]<=b[j]+1.e-7)
        parts.append((p[ok],i[ok],np.full(ok.sum(),j),down((first_cost+delta)[ok])))
    return tuple(np.concatenate(x) for x in zip(*parts))


def design(p,i,j,n):
    cols=np.arange(len(i))
    rows,columns,data=[],[],[]
    for indices,offset,sign in ((i,0,1),(j,0,1),(p,n,1),(j,n,-1)):
        keep=indices!=0
        rows.append(indices[keep]-1+offset)
        columns.append(cols[keep])
        data.append(np.full(keep.sum(),sign))
    return coo_matrix((np.concatenate(data),(np.concatenate(rows),np.concatenate(columns))),
                      shape=(2*n,len(i))).tocsc()


def dual_bound(graph,alpha,beta):
    p,i,j,cost=graph
    n=len(alpha)-1
    # All fragment walks start and end at depot. Boundary prices cancel.
    empty=i==0
    beta=beta.copy()
    beta[p[empty]]=np.minimum(beta[p[empty]],cost[empty])
    excess=alpha[i]+alpha[j]+beta[p]-beta[j]-cost
    adjust=np.zeros(n+1,np.int64)
    np.maximum.at(adjust,i,np.maximum(0,excess))
    alpha=alpha-adjust
    if alpha[0]!=0 or beta[0]!=0 or np.any(alpha[i]+alpha[j]+beta[p]-beta[j]>cost):
        raise ValueError("Coverage and flow multipliers fail a full-graph fragment inequality")
    return int(alpha.sum()),alpha,beta


def groups_for(row):
    n=row["N"]
    demand=np.asarray(row["nodes"])[1:,3]
    groups={tuple(range(1,n+1))}
    if n==100:
        with gzip.open(HERE/"capacity"/f"{row['case']}.json.gz","rt") as f:
            groups.update(tuple(x["customers"]) for x in json.load(f)["cuts"])
    groups=sorted(groups)
    inside=np.zeros((len(groups),n+1),np.int8)
    limits=[]
    for k,g in enumerate(groups):
        ids=np.array(g)
        inside[k,ids]=1
        limits.append(len(g)-min_routes(ids-1,demand,row["config"]["routing"]["capacity_kg"]))
    return groups,inside,np.asarray(limits)


def prices_on_arcs(inside, prices):
    return (inside.T*prices)@inside


def tighten(row, graph, max_rounds=32):
    n=row["N"]
    p,i,j,cost=graph
    active=(p==0)|(j==0)
    offsets=np.searchsorted(j,np.arange(n+2))
    rhs=np.r_[np.ones(n),np.zeros(n)]
    groups,inside,limits=groups_for(row)
    best=None
    for k in range(1,max_rounds+1):
        ids=np.flatnonzero(active)
        cp,ci,cj=p[ids],i[ids],j[ids]
        rows=inside[:,ci]*(inside[:,cp]+inside[:,cj])
        sol=linprog(cost[ids]/UNIT,A_eq=design(cp,ci,cj,n),b_eq=rhs,A_ub=coo_matrix(rows),b_ub=limits,
                    bounds=(0,None),method="highs")
        if not sol.success:
            raise ValueError(sol.message)
        alpha=np.r_[0,np.floor(sol.eqlin.marginals[:n]*UNIT).astype(np.int64)]
        beta=np.r_[0,np.rint(sol.eqlin.marginals[n:]*UNIT).astype(np.int64)]
        prices=np.maximum(0,np.rint(-sol.ineqlin.marginals*UNIT)).astype(np.int64)
        edge=prices_on_arcs(inside,prices)
        priced=cost+edge[p,i]+edge[i,j]
        value,aa,bb=dual_bound((p,i,j,priced),alpha,beta)
        certificate=(value-int(prices@limits),aa,bb,prices)
        if best is None or certificate[0]>best[0]:
            best=certificate
        violation=alpha[i]+alpha[j]+beta[p]-beta[j]-priced
        missed=(violation>2)&~active
        if not np.any(missed):
            break
        # Add the most violated incoming fragments for each boundary j.
        for end in range(1,n+1):
            low,high=offsets[end:end+2]
            candidates=low+np.flatnonzero(missed[low:high])
            if len(candidates)>12:
                candidates=candidates[np.argpartition(violation[candidates],-12)[-12:]]
            active[candidates]=True
    nominal=ProjectionTask(row).model.price*sum(k[3] for k in row["nodes"][1:])
    value,alpha,beta,prices=best
    upper=nominal-value/UNIT
    return dict(case=row["case"],N=n,fragments=len(cost),generated=int(active.sum()),rounds=k,upper_U=upper,
                loss_lower_U=value/UNIT),dict(case=row["case"],alpha=alpha.tolist(),beta=beta.tolist(),unit=UNIT,
                    cuts=[dict(customers=list(g),price=int(price)) for g,price in zip(groups,prices) if price])


def main(panel):
    out=HERE/"fragments"
    out.mkdir(exist_ok=True)
    if panel=="tiny":
        exact={x["mother"]:x["exact_7_U"] for x in json.loads((HERE/"exhaustive.json").read_text())}
    file=V2/"external_scale01/panel.json" if panel in ("open","tiny") else HERE.parent/panel/"panel.json"
    rows=[x for x in json.loads(file.read_text()) if x["N"]==100]
    result=[]
    for row in rows:
        if panel=="tiny":
            row=dict(row,N=7,nodes=row["nodes"][:8])
        start=perf_counter()
        graph=fragments(row)
        stats,cert=tighten(row,graph)
        if panel=="tiny":
            stats["exact_U"]=exact[row["mother"]]
            if stats["upper_U"]+1.e-6 < stats["exact_U"]:
                raise ValueError("Relaxation excludes the known optimum")
        with gzip.open(out/f"{panel}_{row['case']}.json.gz","wt",encoding="utf-8") as f:
            json.dump(cert,f)
        stats.update(mother=row["mother"],wall_s=perf_counter()-start)
        result.append(stats)
        print(row["case"],stats["fragments"],round(stats["upper_U"],2),round(stats["wall_s"],2),flush=True)
    pd.DataFrame(result).to_csv(out/f"{panel}.csv",index=False)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("tiny","open","fresh","field"))
    main(p.parse_args().panel)
