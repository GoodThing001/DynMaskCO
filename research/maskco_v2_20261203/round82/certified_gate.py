"""Evaluate a certificate-versus-restart preference on fresh matched calls."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/p) for p in ('round76','round79','round54')]
from restart_labels import BUDGET, core, create, external_scope, graph_features, load_pinned_alns, np, proposals, read, run_branch, search_for_size, write
from gh_sizes import create as gh_size
from exposed_external import ExposedExternalTask
from operator_model import fit, predict

SEEDS=(72415,72416)
EPS=1e-6


def graph_choice(f):
    return 'cycle' if f['best_tri']>f['best_pair'] else 'pair'


def vector(f):
    certificate=max(f['best_pair'],f['best_tri'])*f['size']
    relative=np.log1p(certificate/max(1.,f['prior_pair_u']*f['size']))
    return [relative, f['pair_positive'], f['arc_density'], f['load_sd'], f['largest_route'],
            (f['best_tri']-f['best_pair'])*f['size']/max(certificate,1.), np.log1p(f['tri_per_cut'])]


def inventory(row, xtw):
    case,source,n=row['case'],row['source'],row['N']
    if n==100:
        if source=='VRPPDL':
            return core.staged.FreightDevTask(case),core.operation_scope
        return ExposedExternalTask(case),external_scope
    if source=='GH':
        return gh_size(case,n),core.operation_scope
    if source=='VRPPDL':
        return create(case,n)[0],core.operation_scope
    return xtw.task(case,n)[0],core.operation_scope


def replay(arm, parent_U, remaining):
    return max([0.,*(e['U']-parent_U for e in arm['history'] if e['global_elapsed_s']<=remaining)])


def fresh(rows, output, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    load_pinned_alns()
    xtw=core.ExposedP10()
    warmed=set()
    configs={n:search_for_size(n) for n in (100,200,500)}
    observed=[]
    for index,row in enumerate(rows):
        task,scope=inventory(row,xtw)
        n=row['N']
        parent=dict(row['parent'])
        parent['routes']=tuple(map(tuple,parent['routes']))
        f=row['features']
        last=dict(duration=f['prior_pair_s'],gain_U=f['prior_pair_u']*n,acceptance_count=f['prior_pair_accepts'])
        with scope(task):
            score=task.evaluate(parent['routes'],audit=True)
            if not score['independently_audited'] or abs(score['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('The locked matched parent no longer audits')
            if n not in warmed:
                core.JitOptions(task)(task,((2,),),1)
                graph_features(task,parent['routes'],n,last)
                next(proposals(task,parent['routes'],'tail_economic'),None)
                warmed.add(n)
            task.route.cache_clear()
            new,feature_s=graph_features(task,parent['routes'],n,last)
        graph=graph_choice(new)
        if max(new['best_pair'],new['best_tri'])<=0 or graph!=graph_choice(f):
            raise ValueError('The economic certificate or action changed before replay')
        for seed in SEEDS:
            core.staged.SEED=seed
            order=np.random.default_rng([72418,index,seed]).permutation([graph,'restart']).tolist()
            arms={m:run_branch(task,parent,scope,m,configs[n]) for m in order}
            result=dict(**{k:row[k] for k in ('parent_id','geometry','source','N')},seed=seed,
                        parent_U=parent['U'],features=new,feature_s=feature_s,graph=graph,arms=arms,order=order)
            write(output/f'{row["parent_id"]}_{seed}.json',result)
            observed.append(result)
    return observed


def grouped(items, fn):
    geos=defaultdict(list)
    for item in items:
        geos[item['geometry']].append(fn(item))
    return fmean(fmean(x) for x in geos.values())


def evaluate(train, observed, axis, output):
    results=[]
    for i,group in enumerate(sorted({o[axis] for o in observed})):
        basis=[r for r in train if r[axis]!=group]
        target=[r for r in observed if r[axis]==group]
        if {r['geometry'] for r in basis} & {r['geometry'] for r in target}:
            raise ValueError('A test mother crossed the training fold')
        model=fit(basis,True)
        np.savez(output/f'{axis}_{i:02d}.npz',**model)
        threshold=max([0.,*(r['x'][0] for r in basis),float('inf')],
                      key=lambda t:grouped(basis,lambda x:x['delta'] if x['x'][0]>=t else 0.))
        for r in target:
            x=vector(r['features'])
            started=perf_counter()
            choose=bool(predict(model,x)[0]>0.)
            forward=perf_counter()-started
            remaining=BUDGET-r['feature_s']
            graph=r['graph']
            parent=r['parent_U']
            arms=r['arms']
            payoff=dict(always_graph=replay(arms[graph],parent,remaining),restart=arms['restart']['gain_U'],
                         threshold=replay(arms[graph if x[0]>=threshold else 'restart'],parent,remaining),
                         neural=replay(arms[graph if choose else 'restart'],parent,remaining-forward))
            results.append(dict(**{k:r[k] for k in ('parent_id','geometry','source','N','seed')},payoff=payoff,
                                forward_s=forward,selected=graph if choose else 'restart'))
    values={m:grouped(results,lambda r:r['payoff'][m]) for m in results[0]['payoff']}
    sources={}
    for source in sorted({r['source'] for r in results}):
        subset=[r for r in results if r['source']==source]
        sources[source]={m:grouped(subset,lambda r:r['payoff'][m]) for m in values}
    write(output/f'{axis}_decisions.json',results)
    return dict(values=values,by_source=sources,margin_U=values['neural']-max(v for k,v in values.items() if k!='neural'),
                positive_sources=sum(d['neural']>max(v for k,v in d.items() if k!='neural')+EPS for d in sources.values()),
                mean_forward_us=1e6*fmean(r['forward_s'] for r in results))


def main(labels,output,cpu):
    receipt=read(labels/'summary.json')
    if receipt['parents']!=116 or not receipt['gate']:
        raise ValueError('Complete registered three-action library required')
    files=[read(f) for f in sorted(labels.glob('*.json')) if f.name!='summary.json']
    subjects=[r for r in files if max(r['features']['best_pair'],r['features']['best_tri'])>0]
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    write(output/'plan.json',dict(cpu=cpu,seeds=SEEDS,subjects=[r['parent_id'] for r in subjects]))
    observed=fresh(subjects,output,cpu)
    train=[]
    for r in subjects:
        graph=graph_choice(r['features'])
        train.append(dict(geometry=r['geometry'],source=r['source'],parent_U=r['parent']['U'],
                          x=vector(r['features']),delta=r['charged_U'][graph]-r['charged_U']['restart']))
    checks={axis:evaluate(train,observed,axis,output) for axis in ('geometry','source')}
    gate=all(r['margin_U']>EPS for r in checks.values()) and checks['geometry']['positive_sources']>=2
    report=dict(status='COMPLETE',gate=gate,subjects=len(subjects),scope_states=len(files),seeds=SEEDS,
                endpoints=2*len(observed),mothers=len({r['geometry'] for r in subjects}),cpu=cpu,
                wall_s=perf_counter()-started,**checks)
    write(output/'summary.json',report)
    print(gate, {a:r['margin_U'] for a,r in checks.items()},len(subjects),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels',type=Path,default=V2/'round80/labels01/combined')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=1)
    args=parser.parse_args()
    main(args.labels,args.output,args.cpu)
