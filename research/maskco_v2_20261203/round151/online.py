"""Run the matched 60-second native MASKCO midpoint development experiment."""

from argparse import ArgumentParser
from collections import Counter
from functools import partial
from pathlib import Path
from statistics import fmean
import os
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round142'))
import runner as core

ARMS = ('v1','economic','graph')
SEEDS = (72982,72983,72984)
DESIGN = core.tasks


def plan_tasks(cpus,smoke):
    plan = DESIGN(cpus,smoke)
    if smoke:
        for block in plan['blocks']:
            block['seconds'] = 8
    return plan


def execute(module,task,initial,seed,seconds,arm,prepared,*,started):
    return module.run(task,initial,seed,seconds,arm,prepared)


def work(output,cpu):
    os.sched_setaffinity(0,{cpu})
    core.task_module()
    import midpoint
    import v2_arms
    from v1_native import ASSETS

    midpoint.instrument(str(ASSETS/'pool_search.py'))
    with patch.object(v2_arms,'run',partial(execute,midpoint)):
        core.work(output,cpu)


def audit_intervention(task,block,arm,saved):
    item = saved['midpoint']
    target = 45 if block['seconds']==60 else 4
    if (item['method']!=arm or not target<=item['opened_s']<=target+3.2
            or not item['opened_s']<=item['deadline_s']<=item['opened_s']+.8+core.EPS
            or not item['opened_s']<=item['resumed_s']<block['seconds']
            or item['forwards_after']<1
            or item['forwards_before']+item['forwards_after']!=saved['forwards']):
        raise ValueError('The intervention did not preserve the native continuation clock')
    past = [e for e in saved['history'] if e['elapsed_s']<=item['opened_s']]
    parent = item['parent']
    if core.fleet(past[-1]['routes'])!=core.fleet(parent['routes']):
        raise ValueError('The intervention parent was not the native incumbent')
    core.within(past[-1]['U'],parent['U'],'Native parent score differs')
    n,routes = 0,0
    candidate = item['candidate']
    timely = False
    if candidate is not None:
        if arm!='graph':
            raise ValueError('The economic control submitted a graph candidate')
        timely = candidate['global_elapsed_s']<=item['pricing_deadline_s']
        core.within(task.evaluate(candidate['routes'],audit=True)['net_benefit_U'],candidate['U'],'Graph replay differs')
        n+=1; routes+=len(candidate['routes'])
    value,when = parent['U'],item['opened_s']
    for entry in item['history']:
        if not when<=entry['global_elapsed_s']<=item['pricing_deadline_s'] or entry['U']<=value+core.EPS:
            raise ValueError('Invalid strict branch acceptance')
        core.within(task.evaluate(entry['routes'],audit=True)['net_benefit_U'],entry['U'],'Branch replay differs')
        n+=1; routes+=len(entry['routes'])
        value,when = entry['U'],entry['global_elapsed_s']
    handoffs = [e for e in saved['history'] if e['source'] in ('MIDPOINT_GRAPH','MIDPOINT_ECONOMIC')]
    returned = item['returned']
    if len(handoffs)!=int(item['committed']):
        raise ValueError('The original native clock did not record the declared handoff')
    if handoffs:
        end = handoffs[0]
        if (end['elapsed_s']!=item['commit_s'] or not when<=end['elapsed_s']<=item['deadline_s']
                or core.fleet(end['routes'])!=core.fleet(returned['routes'])):
            raise ValueError('The native search did not receive the timely priced fleet')
        core.within(end['U'],value,'The intervention did not pass its best accepted fleet')
    elif core.fleet(returned['routes'])!=core.fleet(parent['routes']):
        raise ValueError('Unaccepted routes were passed to native search')
    past_u = returned['U']
    return dict(parent_U=parent['U'],early_parent=parent['routes'],opened_s=item['opened_s'],resumed_s=item['resumed_s'],
                committed=item['committed'],candidate_timely=timely,forwards_after=item['forwards_after'],
                branch_gain_U=past_u-parent['U'],continuation_gain_U=saved['U']-past_u,
                strict_states=n,strict_routes=routes)


def summarize(records):
    import numpy as np

    countries = {r['case']:r['country'] for r in records}
    rng = np.random.default_rng(72986)
    contrasts = {}
    for ref in ('v1','economic'):
        delta = {day:fmean(r['arms']['graph']['U']-r['arms'][ref]['U'] for r in records if r['case']==day)
                 for day in countries}
        groups = {n:[delta[c] for c in countries if countries[c]==n] for n in ('BE','NL')}
        by_country = {n:fmean(values) for n,values in groups.items()}
        by_seed = {seed:fmean(r['arms']['graph']['U']-r['arms'][ref]['U'] for r in records if r['seed']==seed)
                   for seed in sorted({r['seed'] for r in records})}
        boot = [rng.choice(x,size=(10000,len(x)),replace=True).mean(axis=1) for x in groups.values()]
        interval = np.percentile((boot[0]+boot[1])/2,[2.5,97.5]).tolist()
        signs = Counter('wins' if x>core.EPS else 'losses' if x<-core.EPS else 'ties' for x in delta.values())
        effect = fmean(by_country.values())
        contrasts[ref] = dict(delta_U=effect,interval_U=interval,by_country=by_country,by_seed=by_seed,by_day=delta,
                              **{k:signs[k] for k in ('wins','ties','losses')},
                              gate=effect>=3 and min(by_country.values())>0 and min(by_seed.values())>0
                              and interval[0]>0 and signs['wins']>=6)
    return contrasts


def audit(output,receipt):
    plan = core.read(output/'plan.json')
    if (plan!=dict(core.tasks(plan['cpus'],plan['smoke']),arms=list(ARMS)) or
            {q.stem for q in (output/'blocks').glob('*.json')}!={b['key'] for b in plan['blocks']}):
        raise ValueError('The fixed development matrix differs from its expected scope')
    task_type,_ = core.task_module()
    records = []
    for b in plan['blocks']:
        row = core.read(output/'blocks'/f"{b['key']}.json")
        task = task_type(b['case'])
        initial = core.fleet(task.initial())
        u0 = task.evaluate(initial,audit=True)['net_benefit_U']
        if (any(row[k]!=v for k,v in b.items()) or row['identity']!=task.identity()
                or core.fleet(row['initial_routes'])!=initial or set(row['arms'])!=set(ARMS)):
            raise ValueError('Paired initial, source or methods differ')
        core.within(row['initial_U'],u0,'Common strict initial score differs')
        arms = {}
        for arm,saved in row['arms'].items():
            item = core.audit_arm(task,b,'v1',saved,initial,u0)
            if arm!='v1':
                mid = audit_intervention(task,b,arm,saved)
                item['strict_states']+=mid['strict_states']
                item['strict_routes']+=mid['strict_routes']
                item['midpoint']=mid
            arms[arm]=item
        records.append(dict(b,arms=arms))
        print(f"{len(records)}/{len(plan['blocks'])} blocks independently replayed",flush=True)
    items = [a for row in records for a in row['arms'].values()]
    contrasts = summarize(records)
    timely = sum(r['arms']['graph']['midpoint']['candidate_timely'] for r in records)
    if plan['smoke'] and timely!=len(records):
        raise ValueError('Both smoke cases must evaluate their graph candidate in time')
    core.write(receipt,dict(status='PASS',smoke=plan['smoke'],blocks=len(records),endpoints=len(items),
                            strict_states=sum(a['strict_states'] for a in items),
                            strict_routes=sum(a['strict_routes'] for a in items),
                            maximum_error_U=max(a['max_error_U'] for a in items),
                            graph_timely=timely,contrasts=contrasts,
                            gate=not plan['smoke'] and timely==len(records) and all(x['gate'] for x in contrasts.values()),
                            records=records))


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpus',type=int,nargs='+')
    parser.add_argument('--worker',type=int)
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    core.__file__,core.tasks=__file__,plan_tasks
    core.ARMS,core.SEEDS,core.ARM_ORDER_SEED=ARMS,SEEDS,72985
    if args.worker is not None:
        work(args.output,args.worker)
    elif args.audit is not None:
        audit(args.output,args.audit)
    else:
        core.batch(args.output,args.cpus,args.smoke)
