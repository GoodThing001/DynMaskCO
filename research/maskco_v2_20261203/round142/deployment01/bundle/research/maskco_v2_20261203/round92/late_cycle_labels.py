"""Measure strict ranking headroom in the actual 500-customer switch states."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round89','round69')]
from switch_certificate import GHPanel, base, core, donor_archive, enrollment, split_history
from cycle_labels import arc_values, features, new_exact, np, pack, rotations, top_cycles

EPS=1e-6


def bank():
    for d in donor_archive():
        origin=next((o for o in d['origins'] if o['round'] in (68,81)),None)
        if origin:
            yield {k:d[k] for k in ('source','case','seed','panel','base')},origin['path']
    archive=V2/'round88/actual01'
    if core.read(archive/'complete.json')['endpoints']!=20:
        raise ValueError('Additional paired GH seeds must be complete')
    panel=GHPanel(V2/'round79/admission01')
    for case in enrollment():
        for seed in (72318,72320):
            path=archive/f'{case}_{seed}'/'cycle.json'
            r=core.read(path)
            if (r['case'],r['seed'],r['seconds'],r['mode'],r['N'])!=(case,seed,60.,'cycle',500):
                raise ValueError('Additional switch point differs from its declared identity')
            row,_=split_history(r['single_terminal'],r['tail_history'],
                               r['single_terminal']['U']+r['tail_telemetry']['pair_gain_U'])
            yield dict(source='GH',case=case,seed=seed,panel=panel,base=base(row)),path.relative_to(V2).as_posix()


def evaluate(task,parent,exact):
    routes=parent['routes']
    strict=task.evaluate(routes,audit=True)
    if not strict['independently_audited'] or abs(strict['net_benefit_U']-parent['U'])>EPS:
        raise ValueError('Actual switch parent fails original independent pricing')
    task.route.cache_clear()
    started=perf_counter()
    args=pack(task,routes)
    route,cuts,edge=arc_values(*args)
    scores,vertices,count,arcs=top_cycles(route,edge)
    valid=vertices[np.isfinite(scores)]
    seen=set()
    labels=[]
    build_s=perf_counter()-started
    for k,((order,move),v) in enumerate(zip(rotations(routes,route,cuts,args[4],scores,vertices),valid)):
        if order in seen:
            continue
        seen.add(order)
        split=exact(task,order)
        U=split['strict_U']
        if U+EPS<parent['U']+move['economic_gain']:
            raise ValueError('A feasible local construction is above the strict Split result')
        labels.append(dict(rank=k,local_gain_U=move['economic_gain'],strict_gain_U=U-parent['U'],
                           features=features(args,route,cuts,edge,v),cut=move['cut'],order=order,routes=split['routes']))
    cuts=(1,4,16,128)
    values={k:max([0.,*(x['strict_gain_U'] for x in labels if x['rank']<k)]) for k in cuts}
    return dict(candidates=labels,feasible_cycles=int(count),feasible_arcs=int(arcs),
                build_s=build_s,wall_s=perf_counter()-started,values=values,
                margins={k:values[128]-values[k] for k in cuts[:-1]})


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows=[]
    for i,(r,origin) in enumerate(bank()):
        panel,case,parent=(r[k] for k in ('panel','case','base'))
        task,_,_=panel.task(case,500)
        with core.operation_scope(task):
            if i==0:
                warm=perf_counter()
                args=pack(task,parent['routes'])
                route,_,edge=arc_values(*args)
                top_cycles(route,edge)
                warm_s=perf_counter()-warm
            evidence=evaluate(task,parent,new_exact())
        row=dict(case=case,seed=r['seed'],source=r['source'],origin=origin,
                 parent=parent,**evidence)
        core.write(output/f'{case}_{r["seed"]}.json',row)
        rows.append(dict(case=case,seed=r['seed'],source=r['source'],labels=len(evidence['candidates']),
                         margins=evidence['margins'],values=evidence['values'],build_s=evidence['build_s']))
    groups=defaultdict(list)
    for r in rows:
        groups[r['source'],r['case']].append(r)
    if len(rows)!=24 or len(groups)!=8 or any(len(g)!=3 for g in groups.values()):
        raise ValueError('Expected three complete strict switch states for each of eight mothers')
    sources={}
    mothers={k:{p:fmean(x['margins'][p] for x in g) for p in (1,4,16)} for k,g in groups.items()}
    for s in ('XTW','GH'):
        cells=[v for (source,_),v in mothers.items() if source==s]
        sources[s]=dict(mean={p:fmean(v[p] for v in cells) for p in (1,4,16)},
                        positive_mothers={p:sum(v[p]>EPS for v in cells) for p in (1,4,16)})
    means={k:fmean(v[k] for v in mothers.values()) for k in (1,4,16)}
    report=dict(status='COMPLETE',gate=means[4]>=1. and all(r['positive_mothers'][4]>=2 for r in sources.values()),
                cpu=cpu,wall_s=perf_counter()-started,warm_s=warm_s,parents=len(rows),mother_count=len(groups),
                strict_audits=len(rows)+sum(x['labels'] for x in rows),margins=means,sources=sources,rows=rows)
    core.write(output/'summary.json',report)
    print(report['gate'],means,sources,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=1)
    args=p.parse_args()
    run(args.output,args.cpu)
