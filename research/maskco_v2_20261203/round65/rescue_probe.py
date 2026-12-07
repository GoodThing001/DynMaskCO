"""Probe exact Split rescue of locally infeasible tail combinations."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2/folder) for folder in ('round58','round63','round60')]
from block_probe import K, shortlist
from feasible_frontier import OPEN, CLOSE, LENGTH, LOAD, SLACK, clock_profiles
from tail_frontier import core, fast_frontier, np, pack, read, write
from collect_actions import new_exact
from v1_tail_probe import audit
from numba import njit


@njit(inline='always')
def gap(part,k,l,start,bridge,returning,opening,closing,scale,rate,minimum,capacity):
    shift = start+part[0,k,LENGTH]+bridge
    finish = shift+part[1,l,LENGTH]
    latest = min(closing,part[0,k,CLOSE]-start,part[1,l,CLOSE]-shift,closing-finish-returning)
    anchor = max(latest,part[0,k,OPEN]-start)
    last = finish+max(anchor,part[1,l,OPEN]-shift)
    return (max(0.,part[0,k,LOAD]+part[1,l,LOAD]-capacity)/capacity
          + (max(0.,opening-latest)+max(0.,-part[0,k,SLACK])+max(0.,-part[1,l,SLACK])
             +max(0.,anchor+shift-part[1,l,CLOSE])+max(0.,last+returning-closing))/scale
          +max(0.,minimum-1.+rate*(last-latest))/max(1e-9,1.-minimum))


@njit
def gaps(nodes,distances,params,order,offsets,moves,local_infeasible):
    travel = distances/params[0]
    part = clock_profiles(nodes,travel,order,offsets)
    opening,closing = nodes[0,4],nodes[0,5]
    scale = closing-opening
    rate,minimum,capacity = params[1],params[2],params[6]
    result = np.empty(len(local_infeasible))
    for index in range(len(local_infeasible)):
        i,j,k,l = moves[local_infeasible[index]]
        a,b,c,d = offsets[i],offsets[i+1],offsets[j],offsets[j+1]
        k,l = k+a,l+c
        left = gap(part,k,l,travel[0,order[a]],travel[order[k-1],order[l]],travel[order[d-1],0],
                   opening,closing,scale,rate,minimum,capacity)
        right = gap(part,l,k,travel[0,order[c]],travel[order[l-1],order[k]],travel[order[b-1],0],
                    opening,closing,scale,rate,minimum,capacity)
        result[index] = left+right
    return result


def actions(routes, moves, distance, economic, indices):
    for j in indices:
        i0,i1,k,l = map(int,moves[j])
        changed = list(routes)
        changed[i0] = routes[i0][:k]+routes[i1][l:]
        changed[i1] = routes[i1][:l]+routes[i0][k:]
        yield tuple(node for route in changed for node in route),dict(
            cut=moves[j].tolist(),distance_gain=float(distance[j]),
            economic_gain=float(economic[j]) if np.isfinite(economic[j]) else None)


def probe(task, parent, seed):
    audit(task,parent)
    routes = tuple(map(tuple,parent['routes']))
    order = tuple(node for route in routes for node in route)
    exact = new_exact()
    base = exact(task,order)['strict_U']
    moves,distance,economic,_,_ = fast_frontier(task,routes)
    invalid = np.flatnonzero(~np.isfinite(economic))
    deficits = gaps(*pack(task,routes)[:-1],moves,invalid)
    ranked = {
        'economic':np.argsort(-economic,kind='stable'),
        'rescue_distance':invalid[np.argsort(-distance[invalid],kind='stable')],
        'rescue_margin':invalid[np.lexsort((-distance[invalid],deficits))],
        'rescue_random':np.random.default_rng(seed).permutation(invalid),
    }
    shared = {}
    arms = {name:shortlist(task,parent['U'],routes,actions(routes,moves,distance,economic,idx),order,base,exact,shared)
            for name,idx in ranked.items()}
    best = arms['economic']['gain_U']
    complement = max(0.,*(a['gain_U']-best for a in arms.values()))
    return dict(candidates=len(moves),local_infeasible=len(invalid),reference_U=base,
                strict_audits=2+len(shared),complement_U=complement,arms=arms)


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    start = perf_counter()
    archive = V2/'round15/batch_return01/matched90'
    actual = V2/'round53/actual01'
    v1 = [read(p) for p in sorted(archive.glob('*/v1.json'))]
    if len(v1)!=30 or read(actual/'complete.json')['endpoints']!=18:
        raise ValueError('Expected completed native and scale panels')
    panel = core.ExposedP10()
    jobs = [(r['case'],100,r['seed'],r) for r in v1]
    for case,size,_ in core.schedule():
        initial = read(actual/core.key(case,size)/'alns45_bound_tail.json')
        jobs.append((case,size,initial['seed'],initial['single_terminal']))
    rows = []
    for index,(case,size,seed,parent) in enumerate(jobs):
        if size==100:
            result = probe(core.staged.FreightDevTask(case),parent,[72394,index])
        else:
            task,_,_ = panel.task(case,size)
            with core.operation_scope(task):
                result = probe(task,parent,[72394,index])
        result.update(case=case,size=size,seed=seed)
        write(output/f'{case}_N{size}_{seed}.json',result)
        result['arms'] = {name:row['gain_U'] for name,row in result['arms'].items()}
        rows.append(result)
    summary = {}
    for size in (100,200,500):
        mothers = defaultdict(list)
        for row in rows:
            if row['size']==size:
                mothers[row['case']].append(row)
        gains = {name:fmean(fmean(r['arms'][name] for r in group) for group in mothers.values()) for name in rows[0]['arms']}
        comp = {case:fmean(r['complement_U'] for r in group) for case,group in mothers.items()}
        summary[size] = dict(arms_U=gains,complement_U=fmean(comp.values()),per_mother=comp,
                             positive_mothers=sum(v>1e-6 for v in comp.values()))
    gate = any(row['complement_U']>=1. and row['positive_mothers']>=(5 if size==100 else 2)
               for size,row in summary.items())
    report = dict(status='COMPLETE',gate=gate,cpu=cpu,K=K,wall_s=perf_counter()-start,
                  strict_audits=sum(r['strict_audits'] for r in rows),summary=summary,rows=rows)
    write(output/'summary.json',report)
    print(gate,{size:(r['complement_U'],r['positive_mothers']) for size,r in summary.items()},flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    run(args.output,args.cpu)
