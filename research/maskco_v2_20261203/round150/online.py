"""Compare strictly timed native V1 graph modules on the fixed development days."""

from argparse import ArgumentParser
from collections import Counter
from functools import partial
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, sleep
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round142'))
import runner as core

ARMS = ('v1','v2','alns60','pair_v1','single_v1','double_v1')
VARIANTS = ARMS[3:]
SEEDS = (72976,72977)


def execute(base_run,task,initial,seed,seconds,arm,prepared,*,started):
    if arm not in VARIANTS:
        return base_run(task,initial,seed,seconds,arm,prepared,started=started)
    import graph_suffix
    import v1_native
    import v2_arms as base

    switch = seconds - (.8 if seconds==60 else .5)
    prefix_limit = started+switch
    model = v1_native.prepare(task,initial)
    native = v1_native.run(task,initial,seed,prefix_limit-perf_counter(),model)
    offset = native['clock_start_perf_counter']-started
    history = [dict(event,elapsed_s=offset+event['elapsed_s'],origin='v1_prefix')
               for event in native['history'] if offset+event['elapsed_s']<=switch]
    handoff = history[-1]
    parent = dict(routes=core.fleet(handoff['routes']),U=handoff['U'],global_elapsed_s=handoff['elapsed_s'])
    exact = base.exact_for(prepared,task,base.core.JitOptions(task))
    remaining = prefix_limit-perf_counter()
    if remaining>0:
        sleep(remaining)
    opened = perf_counter()-started
    tail = graph_suffix.run(task,parent,exact,arm,started,started+seconds)
    history.extend(tail['history'])
    selected = history[-1]
    native['prefix_endpoint'] = native.pop('endpoint')
    native['prefix_timing'] = native.pop('timing')
    return dict(native, U=selected['U'],routes=selected['routes'],history=history,
                selected_s=selected['elapsed_s'],elapsed_s=perf_counter()-started,
                online_budget_s=seconds,clock_start_perf_counter=started,
                clock_deadline_perf_counter=started+seconds,switch_s=switch,opened_s=opened,
                suffix_candidate=tail['candidate'],suffix_calls=tail['calls'],suffix_late=tail['late'],
                prefix_U=handoff['U'],prefix_selected_s=handoff['elapsed_s'])


def work(output,cpu):
    core.task_module()
    import v2_arms as base

    with patch.object(base,'run',partial(execute,base.run)):
        core.work(output,cpu)


def summarize(records):
    import numpy as np

    country = {r['case']:r['country'] for r in records}
    rng = np.random.default_rng(72979)
    comparisons = [(arm,ref) for arm in VARIANTS for ref in ('v1','v2','alns60','pair_v1') if ref!=arm]
    comparisons.append(('double_v1','single_v1'))
    out = {}
    for arm,ref in comparisons:
        delta = {day:fmean(r['arms'][arm]['U']-r['arms'][ref]['U'] for r in records if r['case']==day)
                 for day in country}
        samples = {n:[d for day,d in delta.items() if country[day]==n] for n in ('BE','NL')}
        boot = [rng.choice(x,size=(10000,len(x)),replace=True).mean(axis=1) for x in samples.values()]
        signs = Counter('wins' if d>core.EPS else 'losses' if d<-core.EPS else 'ties' for d in delta.values())
        by_country = {n:fmean(x) for n,x in samples.items()}
        value = fmean(by_country.values())
        out[f'{arm}_minus_{ref}'] = dict(delta_U=value,by_day=delta,by_country=by_country,
            interval_U=np.percentile((boot[0]+boot[1])/2,[2.5,97.5]).tolist(),
            **{name:signs[name] for name in ('wins','ties','losses')},
            gate=value>=3 and min(by_country.values())>0 and signs['wins']>=6)
    return out


def audit(output,receipt):
    plan = core.read(output/'plan.json')
    if (plan!=dict(core.tasks(plan['cpus'],plan['smoke']),arms=list(ARMS)) or
            {p.stem for p in (output/'blocks').glob('*.json')}!={b['key'] for b in plan['blocks']}):
        raise ValueError('The fixed paired development matrix is incomplete')
    task_type,_ = core.task_module()
    records = []
    for block in plan['blocks']:
        raw = core.read(output/'blocks'/f"{block['key']}.json")
        task = task_type(block['case'])
        initial = core.fleet(task.initial())
        initial_u = task.evaluate(initial,audit=True)['net_benefit_U']
        if (any(raw[k]!=v for k,v in block.items()) or raw['identity']!=task.identity()
                or core.fleet(raw['initial_routes'])!=initial or set(raw['arms'])!=set(ARMS)):
            raise ValueError('Different paired initial, case or method list')
        core.within(raw['initial_U'],initial_u,'Common initial score differs')
        arms = {}
        for arm,saved in raw['arms'].items():
            variant = arm in VARIANTS
            item = core.audit_arm(task,block,'v1' if variant else arm,saved,initial,initial_u)
            if variant:
                prefix = [e for e in saved['history'] if e['origin']=='v1_prefix']
                switch = block['seconds']-(.5 if plan['smoke'] else .8)
                core.within(saved['switch_s'],switch,'Changed common handoff cutoff')
                if (prefix[-1]['elapsed_s']>switch or saved['opened_s']+core.EPS<switch
                        or any(e['elapsed_s']<switch for e in saved['history'] if e['origin']!='v1_prefix')):
                    raise ValueError('Invalid time for the V1 suffix')
                candidate = saved['suffix_candidate']
                if candidate is not None:
                    core.within(task.evaluate(candidate['routes'],audit=True)['net_benefit_U'],candidate['U'],
                                'Saved graph candidate differs')
                    item['strict_states']+=1
                    item['strict_routes']+=len(candidate['routes'])
                item.update(prefix_U=prefix[-1]['U'],gain_U=item['U']-prefix[-1]['U'],
                            candidate_s=candidate['elapsed_s'] if candidate is not None else None)
            arms[arm]=item
        records.append(dict(block,arms=arms))
        print(f"{len(records)}/{len(plan['blocks'])} blocks independently replayed",flush=True)
    items = [a for r in records for a in r['arms'].values()]
    stats = summarize(records)
    accepted = {a:all(stats[f'{a}_minus_{ref}']['gate'] for ref in ('v1','pair_v1'))
                for a in ('single_v1','double_v1')}
    core.write(receipt,dict(status='PASS',smoke=plan['smoke'],blocks=len(records),endpoints=len(items),
                            strict_states=sum(a['strict_states'] for a in items),
                            strict_routes=sum(a['strict_routes'] for a in items),
                            maximum_error_U=max(a['max_error_U'] for a in items),contrasts=stats,
                            gate=accepted,records=records))


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpus',type=int,nargs='+')
    parser.add_argument('--worker',type=int)
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    core.__file__=__file__
    core.ARMS,core.SEEDS,core.ARM_ORDER_SEED=ARMS,SEEDS,72978
    if args.worker is not None:
        work(args.output,args.worker)
    elif args.audit is not None:
        audit(args.output,args.audit)
    else:
        core.batch(args.output,args.cpus,args.smoke)
