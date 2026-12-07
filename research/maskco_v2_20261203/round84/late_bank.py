"""Collect genuinely timed late-stage graph versus restart decisions by mother."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys
from statistics import fmean
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path.insert(0,str(V2/'round83'))
from live_threshold import (core, gather, graph_features, inventory, load_pinned_alns,
                            np, proposals, read, run_arm, search_for_size, write)

ANCHORS=(58.8,57.6,56.4)
ARMS=('graph','restart')


def run(sources,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    load_pinned_alns()
    configurations={n:search_for_size(n) for n in (200,500)}
    xtw=core.ExposedP10()
    seen,warmed=set(),set()
    rows=[]
    for anchor in ANCHORS:
        for meta,parent,prior in gather(sources,anchor):
            key=(meta['source'],meta['case'],meta['seed'],parent['routes'])
            if key in seen:
                continue
            seen.add(key)
            source,case,n,seed=(meta[k] for k in ('source','case','N','seed'))
            task,scope=inventory(meta,xtw)
            geometry=task.identity().get('mother_geometry',case)
            task._validation_seed=seed+201
            with scope(task):
                check=task.evaluate(parent['routes'],audit=True)
                if not check['independently_audited'] or abs(check['net_benefit_U']-parent['U'])>1e-6:
                    raise ValueError('Late bank parent changed under independent price')
                if n not in warmed:
                    core.JitOptions(task)(task,((2,),),1)
                    graph_features(task,parent['routes'],n,prior)
                    next(proposals(task,parent['routes'],'tail_economic'),None)
                    warmed.add(n)
            order=np.random.default_rng([72423,len(rows)]).permutation(ARMS).tolist()
            outcomes={m:run_arm(task,scope,parent,prior,n,m,0.,configurations[n]) for m in order}
            gains={m:r['gain_U'] for m,r in outcomes.items()}
            row=dict(**meta,geometry=geometry,gains=gains,graph_action=outcomes['graph']['selected'],
                     strict_audits=1+sum(len(r['history']) for r in outcomes.values()))
            write(output/f'{source}_{case}_{seed}_{round(10*anchor)}.json',
                  dict(**row,parent=parent,prior=prior,trial_order=order,outcomes=outcomes))
            rows.append(row)
    summary=summarize(rows)
    write(output/'summary.json',dict(status='COMPLETE',cpu=cpu,parents=len(rows),endpoints=2*len(rows),rows=rows,
                                    audits=sum(r['strict_audits'] for r in rows),wall_s=perf_counter()-started,**summary))
    print(summary,flush=True)


def summarize(rows):
    groups=defaultdict(lambda:defaultdict(list))
    for row in rows:
        groups[row['source']][row['geometry']].append(row['gains'])
    parts={}
    all_mothers=[]
    for s,mothers in groups.items():
        g=[]
        for part in mothers.values():
            g.append(dict(**{m:fmean(d[m] for d in part) for m in ARMS},oracle=fmean(max(d.values()) for d in part)))
        all_mothers.extend(g)
        means={m:fmean(h[m] for h in g) for m in (*ARMS,'oracle')}
        fixed=max(ARMS,key=means.get)
        parts[s]=dict(means=means,margin_U=means['oracle']-means[fixed],positive=sum(h['oracle']>h[fixed]+1e-6 for h in g))
    values={m:fmean(h[m] for h in all_mothers) for m in (*ARMS,'oracle')}
    margin=values['oracle']-max(values[m] for m in ARMS)
    return dict(gate=margin>=1. and sum(s['positive']>=2 for s in parts.values())>=2,
                values=values,margin_U=margin,by_source=parts,mothers=len(all_mothers))


def combine(paths,output):
    receipts=[read(p/'summary.json') for p in paths]
    rows=[r for x in receipts for r in x['rows']]
    if (any(x['status']!='COMPLETE' for x in receipts) or {r['source'] for r in rows}!={'VRPPDL','XTW','GH'}
        or len(rows)!=len({(r['source'],r['case'],r['seed'],r['prefix_s']) for r in rows})):
        raise ValueError('Exactly one collection for each registered source is needed')
    output.mkdir(parents=True,exist_ok=False)
    result=dict(status='COMPLETE',paths=[str(p) for p in paths],parents=len(rows),endpoints=2*len(rows),
                audits=sum(x['audits'] for x in receipts),work_s=sum(x['wall_s'] for x in receipts),rows=rows,**summarize(rows))
    write(output/'summary.json',result)
    print(result['gate'],result['by_source'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--sources',nargs='+',choices=('VRPPDL','XTW','GH'),default=('VRPPDL','XTW','GH'))
    parser.add_argument('--combine',type=Path,nargs=2)
    parser.add_argument('--cpu',type=int,default=1)
    args=parser.parse_args()
    if args.combine:
        combine(args.combine,args.output)
    else:
        run(args.sources,args.output,args.cpu)
