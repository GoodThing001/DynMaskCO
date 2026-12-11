"""Price directed tail exchanges with reusable economic and time-window segment profiles."""

import argparse
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round55'))
from tail_frontier import STRICT_EPS, core, fast_frontier, np, pack, records, registry, write
from numba import njit

READY, DUE, INTERNAL_SLACK, DURATION, MASS, MASS_SERVICE, KM = range(7)
EPS_U = 1e-6


@njit
def profiles(nodes, distances, speed, order, offsets):
    longest = 0
    for route in range(len(offsets)-1):
        longest = max(longest,offsets[route+1]-offsets[route])
    attributes = np.empty((2,len(order),7))
    opens = np.empty((2,len(order),longest))
    mass_prefix = np.empty((2,len(order),longest+1))
    open_mass_prefix = np.empty((2,len(order),longest+1))
    for route in range(len(offsets)-1):
        begin,end = offsets[route],offsets[route+1]
        for cut in range(begin+1,end):
            for side in range(2):
                a,b = (begin,cut) if side==0 else (cut,end)
                elapsed = mass = service_mass = km = 0.
                ready,due,slack = -np.inf,np.inf,np.inf
                mass_prefix[side,cut,0] = open_mass_prefix[side,cut,0] = 0.
                for p in range(a,b):
                    node = order[p]
                    if p>a:
                        link = distances[order[p-1],node]
                        km += link
                        elapsed += link/speed
                    deadline = nodes[node,5]-elapsed
                    ready = max(ready,nodes[node,4]-elapsed)
                    due = min(due,deadline)
                    slack = min(slack,deadline-ready)
                    elapsed += nodes[node,6]
                    demand = nodes[node,3]
                    mass += demand
                    service_mass += demand*elapsed
                    i = p-a
                    opens[side,cut,i] = ready
                    mass_prefix[side,cut,i+1] = mass
                    open_mass_prefix[side,cut,i+1] = open_mass_prefix[side,cut,i]+demand*ready
                attributes[side,cut,READY] = ready
                attributes[side,cut,DUE] = due
                attributes[side,cut,INTERNAL_SLACK] = slack
                attributes[side,cut,DURATION] = elapsed
                attributes[side,cut,MASS] = mass
                attributes[side,cut,MASS_SERVICE] = service_mass
                attributes[side,cut,KM] = km
    return attributes,opens,mass_prefix,open_mass_prefix


@njit
def wait_mass(opens, cum_mass, cum_open_mass, size, anchor):
    index = np.searchsorted(opens[:size],anchor,side='right')
    return (cum_open_mass[size]-cum_open_mass[index]) - anchor*(cum_mass[size]-cum_mass[index])


@njit
def merge_value(nodes, distances, params, order, a, k, l, d, attributes, opens, mass, exposure):
    speed,rate,minimum,price,distance_price,cold_price,capacity = params
    head,tail = attributes[0,k],attributes[1,l]
    total_mass = head[MASS]+tail[MASS]
    if (total_mass>capacity+STRICT_EPS or head[INTERNAL_SLACK]<-STRICT_EPS
            or tail[INTERNAL_SLACK]<-STRICT_EPS):
        return -np.inf
    first,bridge,returning = distances[0,order[a]],distances[order[k-1],order[l]],distances[order[d-1],0]
    shift1 = first/speed
    shift2 = shift1+head[DURATION]+bridge/speed
    return_offset = shift2+tail[DURATION]+returning/speed
    departure = min(nodes[0,5],head[DUE]-shift1,tail[DUE]-shift2,nodes[0,5]-return_offset)
    start_tail = max(departure,head[READY]-shift1)
    end_anchor = max(start_tail,tail[READY]-shift2)
    finish = shift2+tail[DURATION]+end_anchor
    if (departure<nodes[0,4]-STRICT_EPS or start_tail+shift2>tail[DUE]+STRICT_EPS
            or 1.-rate*(finish-departure)<minimum-STRICT_EPS or return_offset+end_anchor>nodes[0,5]+STRICT_EPS):
        return -np.inf
    head_wait = wait_mass(opens[0,k],mass[0,k],exposure[0,k],k-a,departure+shift1)
    tail_wait = wait_mass(opens[1,l],mass[1,l],exposure[1,l],d-l,start_tail+shift2)
    age = (head[MASS_SERVICE]+head[MASS]*shift1+head_wait+tail[MASS_SERVICE]
           +tail[MASS]*(shift2+start_tail-departure)+tail_wait)
    km = first+head[KM]+bridge+tail[KM]+returning
    return price*(total_mass-rate*age)-distance_price*km-cold_price*(return_offset+end_anchor-departure)


@njit
def segment_scores(nodes, distances, params, order, offsets, references):
    attributes,opens,mass,exposure = profiles(nodes,distances,params[0],order,offsets)
    cuts = offsets[1:]-offsets[:-1]-1
    total = (cuts.sum()**2-(cuts*cuts).sum())//2
    moves = np.empty((total,4),dtype=np.int32)
    scores = np.full(total,-np.inf)
    p = 0
    for i in range(len(references)):
        a,b = offsets[i],offsets[i+1]
        for j in range(i+1,len(references)):
            c,d = offsets[j],offsets[j+1]
            for k in range(a+1,b):
                for l in range(c+1,d):
                    moves[p,0],moves[p,1],moves[p,2],moves[p,3] = i,j,k-a,l-c
                    left = merge_value(nodes,distances,params,order,a,k,l,d,attributes,opens,mass,exposure)
                    if np.isfinite(left):
                        right = merge_value(nodes,distances,params,order,c,l,k,b,attributes,opens,mass,exposure)
                        scores[p] = left+right-references[i]-references[j]
                    p += 1
    return moves,scores


def canonical(task, routes):
    moves,_,scores,_,_ = fast_frontier(task,routes)
    return moves,scores


def profiled(task, routes):
    return segment_scores(*pack(task,routes))


def compare(task, routes, index):
    history = [[],[]]
    for repeat in range(5):
        results = [None,None]
        for order in ((0,1) if (index+repeat)%2==0 else (1,0)):
            task.route.cache_clear()
            started = perf_counter()
            moves, scores = (canonical,profiled)[order](task,routes)
            top = np.argsort(-scores,kind='stable')[:16]
            history[order].append(perf_counter()-started)
            results[order] = moves,scores,top
        old, new = results
        finite = np.isfinite(old[1])
        if not np.array_equal(old[0],new[0]) or not np.array_equal(finite,np.isfinite(new[1])):
            raise ValueError('Candidate identity or strict local feasibility differs')
        error = float(np.max(np.abs(old[1][finite]-new[1][finite]),initial=0.))
        if error>EPS_U:
            raise ValueError(f'Local net benefit differs by {error}')
        exact_top = np.array_equal(old[2],new[2])
        if not np.array_equal(np.isfinite(old[1][old[2]]),np.isfinite(old[1][new[2]])):
            raise ValueError('A strict feasible action left the top16')
        old_rank = old[1][old[2]]
        new_rank = old[1][new[2]]
        top_finite = np.isfinite(old_rank)
        if not np.allclose(old_rank[top_finite],new_rank[top_finite],atol=EPS_U,rtol=0.):
            raise ValueError('Top16 difference exceeds numerical ties')
    return dict(candidates=len(old[0]),finite=int(finite.sum()),max_error_U=error,exact_top16=bool(exact_top),
                original_s=median(history[0]),profile_s=median(history[1]),samples_s=history)


def benchmark(output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    began = perf_counter()
    jobs = registry()
    panel = core.ExposedP10()
    task,scope,_,_,_,parents = records(*jobs[0],panel)
    with scope:
        routes = tuple(map(tuple,parents[0][1]))
        canonical(task,routes)
        profiled(task,routes)
    warm_s = perf_counter()-began
    raw = []
    for kind,case,size in jobs:
        task,scope,source,geometry,_,parents = records(kind,case,size,panel)
        with scope:
            for phase,parent,U,*_ in parents:
                routes = tuple(map(tuple,parent))
                observed = task.evaluate(routes,audit=True)
                if not observed['independently_audited'] or abs(observed['net_benefit_U']-U)>EPS_U:
                    raise ValueError('Frozen strict parent differs')
                result = compare(task,routes,len(raw))
                raw.append(dict(case=case,size=size,source=source,geometry=geometry,phase=phase,**result))
    summary = {}
    for size in (100,200,500):
        group = [r for r in raw if r['size']==size]
        old,new = (fmean(r[k] for r in group) for k in ('original_s','profile_s'))
        summary[size] = dict(parents=len(group),candidates=sum(r['candidates'] for r in group),
            finite=sum(r['finite'] for r in group),max_error_U=max(r['max_error_U'] for r in group),
            exact_top16=sum(r['exact_top16'] for r in group),original_s=old,profile_s=new,reduction=1-new/old)
    out = dict(status='PASS',gate=summary[500]['reduction']>=.3,cpu=cpu,
               wall_s=perf_counter()-began,warm_s=warm_s,summary=summary,records=raw)
    write(output/'summary.json',out)
    print(out['gate'],summary,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    benchmark(args.output,args.cpu)
