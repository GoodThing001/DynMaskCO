"""Certify a tighter cold-chain bound using degree and rounded capacity inequalities."""
import argparse
import csv
import gzip
import json
import math
from time import perf_counter
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from calculate import HERE, V2, savings_problem


def min_routes(group, demand, capacity):
    return max(1, math.ceil(math.fsum(demand[group]) / (capacity + 1e-7) - 1e-10))


def add_geographic_cuts(groups, indices, xy):
    if len(indices) < 3:
        return
    groups.add(tuple(sorted(indices.tolist())))
    axis = np.argmax(np.ptp(xy[indices], axis=0))
    ordered = indices[np.argsort(xy[indices,axis], kind="stable")]
    for part in np.array_split(ordered,2):
        add_geographic_cuts(groups,part,xy)


def columns_to_matrix(i, j, n, cuts, demand, capacity):
    e = np.arange(len(i))
    rows, cols = [i,n+j], [e,e]
    rhs = [*np.ones(2*n)]
    for k, group in enumerate(cuts):
        inside = np.zeros(n,dtype=bool)
        inside[group] = True
        edges = e[inside[i] & inside[j]]
        rows.append(np.full(len(edges),2*n+k)); cols.append(edges)
        rhs.append(len(group)-min_routes(group,demand,capacity))
    matrix = coo_matrix((np.ones(sum(len(r) for r in rows)),(np.concatenate(rows),np.concatenate(cols))),
                        shape=(len(rhs),len(e))).tocsc()
    return matrix, np.asarray(rhs)


def tighten(row, rounds=12):
    start = perf_counter()
    unit, w, base, nominal = savings_problem(row)
    n = len(w)
    nodes = np.asarray(row["nodes"])[1:]
    capacity, demand = row["config"]["routing"]["capacity_kg"], nodes[:,3]
    best = None
    groups = set()
    add_geographic_cuts(groups,np.arange(n),nodes[:,1:3])
    take = min(16,n)
    idx = np.argpartition(-w,take-1,axis=1)[:,:take]
    columns = np.zeros_like(w,dtype=bool)
    np.put_along_axis(columns,idx,True,axis=1)
    columns &= w>0
    if not np.any(columns):
        certificate = dict(case=row["case"],unit=unit,row_prices=[0]*n,col_prices=[0]*n,cuts=[])
        return nominal - math.floor(base*unit)/unit + n*1e-7,certificate,0,perf_counter()-start
    for iteration in range(rounds):
        i,j = np.nonzero(columns)
        cuts = [np.asarray(g) for g in sorted(groups)]
        A,rhs = columns_to_matrix(i,j,n,cuts,demand,capacity)
        sol = linprog(-w[i,j]/unit,A_ub=A,b_ub=rhs,bounds=(0,None),method="highs")
        if not sol.success:
            raise RuntimeError(sol.message)
        dual = np.maximum(0,np.rint(-sol.ineqlin.marginals*unit)).astype(np.int64)
        col,mu = dual[n:2*n],dual[2*n:]
        remaining = w-col
        active = []
        for group,price in zip(cuts,mu):
            if price:
                remaining[np.ix_(group,group)] -= price
                active.append(dict(customers=(group+1).tolist(),price=int(price),
                                   max_internal=len(group)-min_routes(group,demand,capacity)))
        left = np.maximum(0,remaining.max(axis=1))
        upper_savings = int(left.sum()+col.sum()+sum(x["price"]*x["max_internal"] for x in active))
        if best is None or upper_savings < best:
            best = upper_savings
            certificate = dict(case=row["case"],unit=unit,row_prices=left.tolist(),col_prices=col.tolist(),cuts=active)
        violated = (remaining > dual[:n,None]+1) & ~columns & (w>0)
        n_before = len(groups)
        for threshold in (.75,.35,.08):
            used = sol.x > threshold
            graph = coo_matrix((np.ones(np.sum(used)),(i[used],j[used])),shape=(n,n)).tocsr()
            _, labels = connected_components(graph,directed=False)
            for label in np.unique(labels):
                ids = np.flatnonzero(labels==label)
                if 2<=len(ids)<n:
                    groups.add(tuple(ids.tolist()))
        if not np.any(violated) and n_before == len(groups):
            break
        # Add the most violated omitted arcs for each tail to keep the next LP sparse.
        violation = np.where(violated,remaining-dual[:n,None],0)
        idx = np.argpartition(-violation,min(5,n)-1,axis=1)[:,:min(5,n)]
        new = np.zeros_like(columns)
        np.put_along_axis(new,idx,True,axis=1)
        columns |= new & violated
    upper = nominal - (math.floor(base*unit)-best)/unit + n*1e-7
    return upper,certificate,iteration+1,perf_counter()-start


def main(which, size):
    path = V2 / "external_scale01/panel.json" if which=="open" else HERE.parent / which / "panel.json"
    panel = [r for r in json.loads(path.read_text()) if r["N"]==size]
    out = HERE / "capacity"
    out.mkdir(exist_ok=True)
    stats = []
    for r in panel:
        upper,cert,iterations,wall = tighten(r)
        with gzip.open(out / (r["case"]+".json.gz"),"wt") as stream:
            json.dump(cert,stream)
        stats.append(dict(case=r["case"],mother=r["mother"],source=r["source"],N=size,
                          capacity_upper_U=upper,iterations=iterations,wall_s=wall))
        print(r["case"],round(upper,2),round(wall,2),flush=True)
    with (out / f"{which}{size}.csv").open("w",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=stats[0])
        writer.writeheader()
        writer.writerows(stats)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("open","fresh","field"))
    p.add_argument("N",type=int,choices=(100,500,1000))
    args=p.parse_args()
    main(args.panel,args.N)
