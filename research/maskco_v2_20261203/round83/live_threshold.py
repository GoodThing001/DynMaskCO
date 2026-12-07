"""Time a source-held-out economic threshold under a shared charged late prefix."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
from statistics import fmean
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/folder) for folder in ('round82','round83')]
from certified_gate import (BUDGET, EPS, V2, core, graph_choice, graph_features, grouped, inventory,
                            load_pinned_alns, np, proposals, read, search_for_size, vector, write)
from restart_labels import cycles, new_exact, stage

PREFIX=59.2
ARMS=('restart','graph','threshold')


def train_thresholds(labels):
    source_rows=[read(p) for p in sorted(labels.glob('*.json')) if p.name!='summary.json']
    active=[]
    for row in source_rows:
        f=row['features']
        if max(f['best_pair'],f['best_tri'])>0:
            graph=graph_choice(f)
            active.append(dict(source=row['source'],geometry=row['geometry'],ratio=float(vector(f)[0]),
                advantage=row['charged_U'][graph]-row['charged_U']['restart']))
    thresholds={}
    for source in ('VRPPDL','GH','XTW'):
        basis=[r for r in active if r['source']!=source]
        choices=[0.,*(r['ratio'] for r in basis),float('inf')]
        selected=max(choices,key=lambda t:grouped(basis,lambda r:r['advantage'] if r['ratio']>=t else 0.))
        thresholds[source]=selected
    return thresholds


def gather(sources, prefix=PREFIX):
    for source in sources:
        if source=='VRPPDL':
            home=V2/'round73/actual01'
            expected,mode=30,'alns45_bound_tail.json'
        elif source=='XTW':
            home=V2/'round68/actual01'
            expected,mode=18,'pair.json'
        else:
            home=V2/'round81/actual01'
            expected,mode=15,'pair.json'
        if read(home/'complete.json')['endpoints']!=expected:
            raise ValueError('Previously completed full-budget source matrix required')
        for path in sorted(home.glob(f'*/{mode}')):
            row=read(path)
            segment=row['suffix']
            entry=segment['started_global_s']+segment['elapsed_s']
            terminal=row['single_terminal']
            before=[e for e in row['tail_history'] if e['global_elapsed_s']<=prefix]
            chosen=before[-1] if before else terminal
            if terminal['global_elapsed_s']>prefix or chosen['global_elapsed_s']>prefix:
                raise ValueError('Stored incumbent is later than the charged cutoff')
            prior=dict(duration=max(0.,min(prefix,row['search_finished_s'])-entry),
                       gain_U=chosen['U']-terminal['U'],acceptance_count=len(before))
            meta=dict(case=row['case'],source=source,N=row['N'],seed=row['seed'],aged_s=prefix-chosen['global_elapsed_s'],
                      prefix_s=prefix,
                      donor=path.relative_to(V2).as_posix())
            parent=dict(U=chosen['U'],routes=tuple(map(tuple,chosen['routes'])),global_elapsed_s=0.)
            yield meta,parent,prior


def run_arm(task,scope,parent,prior,n,mode,threshold,configuration):
    task.route.cache_clear()
    core.staged.SEED=task._validation_seed
    with scope(task):
        started=perf_counter()
        selected='restart'
        feature_s=0.
        ratio=None
        features=None
        if mode!='restart':
            features,feature_s=graph_features(task,parent['routes'],n,prior)
            ratio=vector(features)[0]
            if max(features['best_pair'],features['best_tri'])>0 and (mode=='graph' or ratio>=threshold):
                selected=graph_choice(features)
        deadline=started+BUDGET
        if selected=='restart':
            with patch.object(core.staged.jit_alns,'search_scope',lambda _:scope(task)):
                result=core.staged.alns_phase(task,parent['routes'],core.JitOptions(task),configuration,deadline,started)
            if not result['history'] or not result['selected_incumbent_in_budget'] or result['failure']:
                raise ValueError('ALNS restart missed the full paid suffix cutoff')
            history=[dict(U=e['score']['net_benefit_U'],routes=e['routes'],global_elapsed_s=e['global_elapsed_s']) for e in result['history']]
        else:
            _, result=stage(task,parent,new_exact(),started,BUDGET,proposals if selected=='pair' else cycles)
            history=result['history']
        elapsed=perf_counter()-started
    best=parent
    for event in history:
        audit=task.evaluate(event['routes'],audit=True)
        if (not audit['independently_audited'] or abs(audit['net_benefit_U']-event['U'])>EPS
            or not best['global_elapsed_s']<=event['global_elapsed_s']<=BUDGET or event['U']<best['U']-EPS):
            raise ValueError('Late or inconsistent saved continuation state')
        best=event
    return dict(best=best,gain_U=best['U']-parent['U'],runtime_s=elapsed,history=history,
                selected=selected,feature_s=feature_s,ratio=ratio,features=features)


def summarize(rows, sources):
    values={}
    for source in ('ALL',*sources):
        subset=[r for r in rows if source=='ALL' or r['source']==source]
        by_mother=defaultdict(list)
        for r in subset:
            by_mother[r['geometry']].append(r)
        v={m:fmean(fmean(r['gains'][m] for r in records) for records in by_mother.values()) for m in ARMS}
        values[source]=dict(gain_U=v,margin_U=v['threshold']-max(v['restart'],v['graph']),
                            actions={m:dict(Counter(r['selected'][m] for r in subset)) for m in ARMS})
    gate=values['ALL']['margin_U']>EPS and sum(values[s]['margin_U']>EPS for s in sources)>=2
    return dict(gate=gate,values=values)


def combine(paths,output):
    receipts=[read(p/'summary.json') for p in paths]
    if any(r['status']!='COMPLETE' or r['thresholds']!=receipts[0]['thresholds'] for r in receipts):
        raise ValueError('Partitioned live runs did not use the same frozen thresholds')
    rows=[r for x in receipts for r in x['rows']]
    if len(rows)!=24 or len({(r['source'],r['case'],r['seed']) for r in rows})!=24:
        raise ValueError('Expected the registered 24 unique late prefix histories')
    sources=('VRPPDL','XTW','GH')
    output.mkdir(parents=True,exist_ok=False)
    result=dict(status='COMPLETE',paths=[str(p) for p in paths],rows=rows,parents=len(rows),
                endpoints=len(rows)*len(ARMS),thresholds=receipts[0]['thresholds'],
                work_s=sum(r['wall_s'] for r in receipts),**summarize(rows,sources))
    write(output/'summary.json',result)
    print(result['gate'],result['values'],flush=True)


def main(args):
    core.psutil.Process().cpu_affinity([args.cpu])
    thresholds=train_thresholds(args.labels)
    args.output.mkdir(parents=True,exist_ok=False)
    load_pinned_alns()
    started=perf_counter()
    serialized={s:t if np.isfinite(t) else None for s,t in thresholds.items()}
    write(args.output/'plan.json',dict(cpu=args.cpu,thresholds=serialized,sources=args.sources,arms=ARMS))
    xtw=core.ExposedP10()
    configurations={n:search_for_size(n) for n in (200,500)}
    rows,warmed=[],set()
    for index,(meta,parent,prior) in enumerate(gather(args.sources)):
        task,scope=inventory(meta,xtw)
        n=meta['N']
        source=meta['source']
        geometry=task.identity().get('mother_geometry',meta['case'])
        task._validation_seed=meta['seed']+101
        with scope(task):
            check=task.evaluate(parent['routes'],audit=True)
            if not check['independently_audited'] or abs(check['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Archived paid prefix parent disagrees with the independent task')
            if n not in warmed:
                core.JitOptions(task)(task,((2,),),1)
                graph_features(task,parent['routes'],n,prior)
                next(proposals(task,parent['routes'],'tail_economic'),None)
                warmed.add(n)
        order=np.random.default_rng([72421,index]).permutation(ARMS).tolist()
        result={m:run_arm(task,scope,parent,prior,n,m,thresholds[source],configurations[n]) for m in order}
        row=dict(**meta,geometry=geometry,parent_U=parent['U'],order=order,
                 gains={m:r['gain_U'] for m,r in result.items()},selected={m:r['selected'] for m,r in result.items()})
        write(args.output/f'{source}_{meta["case"]}_{meta["seed"]}.json',dict(**row,parent=parent,prior=prior,results=result))
        rows.append(row)
    report=dict(status='COMPLETE',cpu=args.cpu,parents=len(rows),endpoints=len(rows)*len(ARMS),
                wall_s=perf_counter()-started,thresholds=serialized,rows=rows)
    report.update(summarize(rows,args.sources))
    write(args.output/'summary.json',report)
    print(report['gate'],report['values'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels',type=Path,default=V2/'round80/labels01/combined')
    parser.add_argument('--sources',nargs='+',choices=('VRPPDL','XTW','GH'),default=('VRPPDL','XTW','GH'))
    parser.add_argument('--combine',type=Path,nargs=2)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=1)
    args=parser.parse_args()
    if args.combine:
        combine(args.combine,args.output)
    else:
        main(args)
