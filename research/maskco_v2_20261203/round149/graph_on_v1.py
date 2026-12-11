"""Exercise the economic graph above archived ALNS or frozen V1 parents."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import fmean, median
from time import perf_counter
import sys

import psutil

from joint_decode import EPS, HERE, ROOT, fleet, read, task_module, within, write

CAP = .8
ARMS = ('single','double')


def run_arm(base, single_layer, task, parent, exact, arm, budget=CAP):
    task.route.cache_clear()
    with base.core.operation_scope(task):
        t = perf_counter()
        deadline = t + budget
        if arm == 'pair_only':
            best, history, work, late = base.call_tail(task,parent,exact,t,deadline,base.proposals)
            return dict(best=best,history=history,candidate=None,graph_s=None,timely=None,
                        pairs=0,tail_calls=work,late=late,graph_gain_U=0.,gain_U=best['U']-parent['U'])
        if arm == 'single':
            order, pairs, certificate = single_layer(task,parent['routes'])
        else:
            first = base.first_layer(task,parent['routes'])
            order, certificate, pairs, _ = base.second_layer('cached',first)
        built = perf_counter()
        received = parent
        candidate, graph_s = None,None
        history = []
        if built <= deadline:
            checked = exact(task,order)
            audited = perf_counter()
            graph_s = audited-t
            candidate = dict(U=checked['strict_U'],routes=checked['routes'],global_elapsed_s=graph_s)
            if candidate['U'] < certificate-EPS:
                raise ValueError('The exact partition missed the economic graph lower bound')
            if audited<=deadline and candidate['U']>parent['U']+EPS:
                received=candidate
                history.append(candidate)
        best, follow, work, late = base.call_tail(task,received,exact,t,deadline,base.proposals)
    return dict(best=best,history=history+follow,candidate=candidate,graph_s=graph_s,
                timely=graph_s is not None and graph_s<=budget,pairs=pairs,tail_calls=work,late=late,
                graph_gain_U=received['U']-parent['U'],gain_U=best['U']-parent['U'])


def audit(task, result, parent):
    prior = parent['U']
    previous = 0.
    count = 0
    if result['candidate'] is not None:
        e=result['candidate']
        within(task.evaluate(e['routes'],audit=True)['net_benefit_U'],e['U'],'Graph replay differs')
        count+=1
    for e in (*result['history'],result['best']):
        if not previous<=e['global_elapsed_s']<=CAP or e['U']<prior-EPS:
            raise ValueError('Late or non-monotone acceptance')
        within(task.evaluate(e['routes'],audit=True)['net_benefit_U'],e['U'],'Accepted replay differs')
        prior,previous=e['U'],e['global_elapsed_s']
        count+=1
    return count


def paired_summary(results, candidate, reference):
    days={r['case']:r['country'] for r in results}
    delta={day:fmean(r['arms'][candidate]['gain_U']-r['arms'][reference]['gain_U']
                      for r in results if r['case']==day) for day in days}
    country={n:fmean(delta[c] for c in days if days[c]==n) for n in ('BE','NL')}
    average=fmean(delta.values())
    wins=sum(d>EPS for d in delta.values())
    return dict(delta_U=average,by_day=delta,by_country=country,wins=wins,
                gate=average>=2 and min(country.values())>0 and wins>=6)


def parents_at_checkpoint(cutoff):
    directory = ROOT/'round142/formal_return01/formal01'
    status = read(directory/'summary.json')
    plan = read(directory/'plan.json')
    if (status['status'],status['endpoints'],len(plan['blocks']))!=('PASS',90,30):
        raise ValueError('Expected the original 30 audited V1 development blocks')
    rows = {}
    for block in plan['blocks']:
        row = read(directory/'blocks'/f"{block['key']}.json")
        history = row['arms']['v1']['history']
        event = next(event for event in reversed(history) if event['elapsed_s']<=cutoff)
        rows[block['key']] = dict(block,identity=row['identity'],parent_routes=event['routes'],parent_U=event['U'])
    return rows


def main(output,cpu,with_pair,checkpoint):
    psutil.Process().cpu_affinity([cpu])
    sys.path.insert(0,str(ROOT/'round143'))
    task_type,_=task_module()
    import v2_arms as base
    from variants import single_layer

    if checkpoint is not None:
        source=parents_at_checkpoint(checkpoint)
        keys=list(source)
    else:
        source=read(ROOT/'round33/collect_data01/manifest.json')['pools']
        original=read(HERE/'replay01.json')
        keys=[r['key'] for r in original['records'] if r['eligible']]
        if original['matched']!=len(keys) or len(keys)!=35:
            raise ValueError('Expected the same 35 registered ALNS development parents')
    native=base.load_split()
    results=[]
    methods=(*ARMS,'pair_only') if with_pair else ARMS
    for i,key in enumerate(keys):
        row=source[key]
        task=task_type(row['case'])
        check=task_type(row['case'])
        parent=dict(routes=fleet(row['parent_routes']),U=row['parent_U'],global_elapsed_s=0.)
        within(check.evaluate(parent['routes'],audit=True)['net_benefit_U'],parent['U'],'Archived parent differs')
        if check.identity()!=row['identity']:
            raise ValueError('Archive task differs')
        exact=base.exact_for(native,task,base.core.JitOptions(task))
        if i==0:
            for arm in ARMS:
                run_arm(base,single_layer,task,parent,exact,arm,budget=12.)
        start=i%len(methods)
        order=methods[start:]+methods[:start]
        arms={name:run_arm(base,single_layer,task,parent,exact,name) for name in order}
        n=sum(audit(check,arm,parent) for arm in arms.values())
        results.append(dict(key=key,case=row['case'],country=row['country'],arms=arms,strict_states=n))
    days={r['case']:r['country'] for r in results}
    primary=paired_summary(results,'double','single')
    timely={arm:sum(r['arms'][arm]['timely'] for r in results) for arm in ARMS}
    out=dict(primary,parents=len(keys),endpoints=len(keys)*len(methods),strict_states=sum(r['strict_states'] for r in results),
             timely=timely,
             mean_gain_U={arm:fmean(fmean(r['arms'][arm]['gain_U'] for r in results if r['case']==day)
                                   for day in days) for arm in methods},
             graph_time_median_s={arm:median(r['arms'][arm]['graph_s'] for r in results
                                             if r['arms'][arm]['graph_s'] is not None) for arm in ARMS},
             gate=min(timely.values())==len(keys) and primary['gate'])
    if with_pair:
        out['against_pair']={arm:paired_summary(results,arm,'pair_only') for arm in ARMS}
        for arm in ARMS:
            out['against_pair'][arm]['gate'] &= timely[arm]==len(keys)
    write(output,dict(out,cpu=cpu,checkpoint_s=checkpoint,records=results))
    print(out)


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    parser.add_argument('--with-pair',action='store_true')
    parser.add_argument('--checkpoint',type=float,choices=(45.,59.2))
    args=parser.parse_args()
    main(args.output,args.cpu,args.with_pair,args.checkpoint)
