"""Enumerate economic three-route tail rotations with strict local arc feasibility."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2/folder) for folder in ('round58','round63')]
from block_probe import K, shortlist
from feasible_frontier import clock_profiles, possible, proposals
from tail_frontier import STRICT_EPS, core, np, pack, read, write
from collect_actions import new_exact
from jit_alns import _route_value
from numba import njit

TOP = 128


@njit
def arc_values(nodes,distances,params,order,offsets,references):
    travel = distances/params[0]
    profiles = clock_profiles(nodes,travel,order,offsets)
    number = len(order)-len(references)
    cuts = np.empty(number,dtype=np.int32)
    route = np.empty(number,dtype=np.int32)
    p = 0
    for r in range(len(references)):
        for k in range(offsets[r]+1,offsets[r+1]):
            cuts[p],route[p] = k,r
            p += 1
    values = np.full((number,number),-np.inf)
    merged = np.empty(len(order),dtype=np.int32)
    depot_open,depot_close = nodes[0,4],nodes[0,5]
    rate,minimum = params[1],params[2]
    capacity = params[6]+STRICT_EPS+max(1.,params[6])*1e-10
    for p in range(number):
        i,k = route[p],cuts[p]
        a = offsets[i]
        travel_head = travel[0,order[a]]
        prefix = k-a
        for q in range(number):
            j,l = route[q],cuts[q]
            if i==j:
                continue
            end = offsets[j+1]
            if possible(profiles,k,l,travel_head,travel[order[k-1],order[l]],travel[order[end-1],0],
                        depot_open,depot_close,rate,minimum,capacity):
                merged[:prefix] = order[a:k]
                merged[prefix:prefix+end-l] = order[l:end]
                values[p,q] = _route_value(nodes,distances,params,merged,prefix+end-l)-references[i]
    return route,cuts,values


@njit
def top_cycles(route,values):
    size = len(route)
    counts = np.zeros(size,dtype=np.int32)
    graph = np.empty((size,size),dtype=np.int32)
    for i in range(size):
        for j in range(size):
            if np.isfinite(values[i,j]):
                graph[i,counts[i]] = j
                counts[i] += 1
    best = np.full(TOP,-np.inf)
    indices = np.full((TOP,3),-1,dtype=np.int32)
    viable = 0
    for a in range(size):
        for p in range(counts[a]):
            b = graph[a,p]
            if route[b]<=route[a]:
                continue
            for q in range(counts[b]):
                c = graph[b,q]
                if route[c]<=route[a] or not np.isfinite(values[c,a]):
                    continue
                viable += 1
                value = values[a,b]+values[b,c]+values[c,a]
                if value<=best[-1]:
                    continue
                pos = TOP-1
                while pos>0 and value>best[pos-1]:
                    best[pos] = best[pos-1]
                    indices[pos] = indices[pos-1]
                    pos -= 1
                best[pos] = value
                indices[pos,0],indices[pos,1],indices[pos,2] = a,b,c
    return best,indices,viable,counts.sum()


def rotations(routes, route, cuts, offsets, values, triplets):
    for score, vertices in zip(values,triplets):
        if not np.isfinite(score):
            break
        rs = [int(route[p]) for p in vertices]
        ks = [int(cuts[p]-offsets[r]) for p,r in zip(vertices,rs)]
        changed = list(routes)
        for j in range(3):
            next_route = (j+1)%3
            changed[rs[j]] = routes[rs[j]][:ks[j]]+routes[rs[next_route]][ks[next_route]:]
        yield tuple(node for r in changed for node in r),dict(cut=list(zip(rs,ks)),economic_gain=float(score))


def run(parent_path,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    panel = core.ExposedP10()
    jobs = core.schedule()
    output.mkdir(parents=True,exist_ok=False)
    started = perf_counter()
    rows = []
    for index,(case,size,_) in enumerate(jobs):
        path = parent_path/f'{core.key(case,size)}.json'
        parent = read(path)['arms']['fast4']['best']
        parent_U = parent['U']
        task,_,_ = panel.task(case,size)
        with core.operation_scope(task):
            routes = tuple(map(tuple,parent['routes']))
            true = task.evaluate(routes,audit=True)
            if not true['independently_audited'] or abs(true['net_benefit_U']-parent_U)>1e-6:
                raise ValueError('Saved tail terminal differs under independent audit')
            args = pack(task,routes)
            if index==0:
                warm = perf_counter()
                route,cuts,edges = arc_values(*args)
                top_cycles(route,edges)
                warm_s = perf_counter()-warm
            screen = perf_counter()
            route,cuts,edges = arc_values(*args)
            values,triplets,viable,arc_count = top_cycles(route,edges)
            generation_s = perf_counter()-screen
            exact = new_exact()
            order = tuple(node for r in routes for node in r)
            reference = exact(task,order)['strict_U']
            shared = {}
            triple = shortlist(task,parent_U,routes,rotations(routes,route,cuts,args[4],values,triplets),
                               order,reference,exact,shared)
            pair = shortlist(task,parent_U,routes,((o,None) for o in proposals(task,routes,'tail_economic')),
                             order,reference,exact,shared)
            row = dict(case=case,size=size,parent_U=parent_U,reference_U=reference,cut_states=len(cuts),
                feasible_arcs=int(arc_count),feasible_cycles=int(viable),screen_s=generation_s,unique_audits=2+len(shared),
                pair=pair,cycle=triple,complement_U=max(0.,triple['gain_U']-pair['gain_U']))
            write(output/f'{core.key(case,size)}.json',row)
            rows.append(row)
    summary = {}
    for size in (200,500):
        group = [r for r in rows if r['size']==size]
        summary[size] = dict(pair_U=fmean(r['pair']['gain_U'] for r in group),
             cycle_U=fmean(r['cycle']['gain_U'] for r in group),complement_U=fmean(r['complement_U'] for r in group),
             positive_mothers=sum(r['complement_U']>1e-6 for r in group),
             feasible_cycles=sum(r['feasible_cycles'] for r in group),screen_s=fmean(r['screen_s'] for r in group))
    gate = any(r['complement_U']>=1. and r['positive_mothers']>=2 for r in summary.values())
    write(output/'summary.json',dict(status='COMPLETE',gate=gate,wall_s=perf_counter()-started,warm_s=warm_s,
        cpu=cpu,K=K,summary=summary,strict_audits=sum(r['unique_audits'] for r in rows)))
    print(gate,summary,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent-path',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    run(args.parent_path,args.output,args.cpu)
