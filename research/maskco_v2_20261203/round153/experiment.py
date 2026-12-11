"""Audit fixed-parent branch reruns and independent full-clock comparisons."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from random import Random
from statistics import fmean
import os
import sys
from time import perf_counter, process_time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round142'))
import runner as core

METHODS=('economic','graph','economic_first')
GRAPH_METHODS=METHODS[1:]
NATIVE_TASKS=core.tasks


def tasks(cpus,smoke,replay):
    if not replay:
        plan=NATIVE_TASKS(cpus,smoke)
        for block in plan['blocks']:
            if smoke:
                block['seconds']=8
        return plan
    rows=core.read(HERE/'parents.json')
    if len(rows)!=40:
        raise ValueError('Expected the registered 40 archived V1 parents')
    if smoke:
        rows=[next(r for r in rows if r['country']==country and r['parent_arm']==arm)
              for country,arm in (('BE','economic'),('NL','graph'))]
    blocks=[]
    for i,row in enumerate(rows):
        order=Random(72990+i).sample(METHODS,len(METHODS))
        blocks.append(dict(row,cpu=cpus[(i//2)%len(cpus)],arm_order=order))
    return dict(blocks=blocks,cpus=cpus,smoke=smoke,arms=list(METHODS),confirmation_days_used=0,
                clock='Warm runtime; archived charge plus the actual branch and native reconstruction')


def initial_fleet(task,block):
    return core.fleet(block['parent']['routes']) if 'parent' in block else core.fleet(task.initial())


def work(output,cpu):
    os.sched_setaffinity(0,{cpu})
    case_type,_=core.task_module()
    import midpoint
    import v1_native
    import v2_arms

    plan=core.read(output/'plan.json')
    midpoint.instrument(str(v1_native.ASSETS/'pool_search.py'))
    for b in plan['blocks']:
        if b['cpu']!=cpu:
            continue
        task=case_type(b['case'])
        initial=initial_fleet(task,b)
        u0=task.evaluate(initial,audit=True)['net_benefit_U']
        if 'parent' in b:
            core.within(u0,b['parent']['U'],'Archived parent score differs')
            if task.identity()!=b['identity']:
                raise ValueError('Archived parent source differs')
        row=dict(b,identity=task.identity(),initial_routes=initial,initial_U=u0,arms={})
        start=perf_counter()
        frozen=v1_native.prepare(task,initial)
        split=v2_arms.prepare(task,initial)
        row['warmup_outside_clock_s']=perf_counter()-start
        for a in b['arm_order']:
            task.route.cache_clear()
            tick,cpu_tick=perf_counter(),process_time()
            if a=='v1':
                result=v1_native.run(task,initial,b['seed'],b['seconds'],frozen)
            else:
                result=midpoint.run(task,initial,b['seed'],b['seconds'],a,split,
                                    charged=b.get('charged_prefix_s',0.),epoch=b.get('epoch',0))
            result.update(managed_wall_s=perf_counter()-tick,cpu_s=process_time()-cpu_tick,
                          cpu_affinity=sorted(os.sched_getaffinity(0)),budget_s=b['seconds'])
            row['arms'][a]=result
        core.write(output/'blocks'/f"{b['key']}.json",row)
        print(b['key'],{arm:round(r['U'],4) for arm,r in row['arms'].items()},flush=True)


def audit_phase(task,arm,result,block,u0):
    mid=result['midpoint']
    target=0 if 'parent' in block else 45 if block['seconds']==60 else 4
    slack=.2 if 'parent' in block else 3.2
    if (mid['method']!=arm or not target<=mid['opened_s']<=target+slack
            or not mid['opened_s']<=mid['deadline_s']<=mid['opened_s']+.8+core.EPS
            or not mid['opened_s']<=mid['resumed_s']<block['seconds']
            or mid['forwards_after']<1 or mid['forwards_after']+mid['forwards_before']!=result['forwards']):
        raise ValueError('Module or continuation clock differs')
    parent=mid['parent']
    observed=[e for e in result['history'] if e['elapsed_s']<=mid['opened_s']][-1]
    if core.fleet(observed['routes'])!=core.fleet(parent['routes']):
        raise ValueError('Module parent differs from the native incumbent')
    core.within(observed['U'],parent['U'],'Opening parent score differs')
    if 'parent' in block:
        if core.fleet(parent['routes'])!=core.fleet(block['parent']['routes']):
            raise ValueError('Paired rerun changed the archived parent before the module')
        core.within(parent['U'],u0,'Paired rerun opening value differs')

    value,time=parent['U'],mid['opened_s']
    checked=0
    route_checks=0
    for e in mid['history']:
        if not time<=e['global_elapsed_s']<=mid['pricing_deadline_s'] or e['U']<=value+core.EPS:
            raise ValueError('Invalid priced branch state')
        core.within(task.evaluate(e['routes'],audit=True)['net_benefit_U'],e['U'],'Branch replay differs')
        value,time=e['U'],e['global_elapsed_s']
        checked+=1
        route_checks+=len(e['routes'])
    candidate=mid['candidate']
    timely=False
    if candidate is not None:
        if arm not in GRAPH_METHODS:
            raise ValueError('Economic-only method emitted a graph candidate')
        core.within(task.evaluate(candidate['routes'],audit=True)['net_benefit_U'],candidate['U'],'Graph replay differs')
        checked+=1
        route_checks+=len(candidate['routes'])
        timely=mid['opened_s']<=candidate['global_elapsed_s']<=mid['pricing_deadline_s']
    placed=[e for e in result['history'] if e['source'].startswith('MIDPOINT_')]
    if len(placed)!=int(mid['committed']):
        raise ValueError('The original native clock did not record the declared handoff')
    if placed:
        e=placed[0]
        if (core.fleet(e['routes'])!=core.fleet(mid['returned']['routes'])
                or e['elapsed_s']!=mid['commit_s'] or not time<=e['elapsed_s']<=mid['deadline_s']):
            raise ValueError('The native handoff was not the timely selected fleet')
        core.within(e['U'],value,'Best branch value differs from the native handoff')
    elif core.fleet(parent['routes'])!=core.fleet(mid['returned']['routes']):
        raise ValueError('Unaccepted branch fleet was returned to the native search')
    return dict(parent_U=parent['U'],parent_routes=parent['routes'],opened_s=mid['opened_s'],resumed_s=mid['resumed_s'],
                module_gain_U=mid['returned']['U']-parent['U'],continued_gain_U=result['U']-mid['returned']['U'],
                candidate_gain_U=candidate['U']-mid['graph_parent']['U'] if candidate is not None else None,
                timely=timely,forwards_after=mid['forwards_after'],committed=mid['committed'],
                strict_states=checked,strict_routes=route_checks)


def phase_diff(row,candidate,ref):
    x,y=(row['arms'][arm] for arm in (candidate,ref))
    output=dict(terminal_U=x['U']-y['U'])
    if 'midpoint' in x and 'midpoint' in y:
        a,b=(z['midpoint'] for z in (x,y))
        output.update(parent_U=a['parent_U']-b['parent_U'],module_U=a['module_gain_U']-b['module_gain_U'],
                      continued_U=a['continued_gain_U']-b['continued_gain_U'])
        core.within(output['terminal_U'],output['parent_U']+output['module_U']+output['continued_U'],
                    'Paired phase deltas do not sum to terminal')
    return output


def replay_summary(rows):
    groups={'all':rows,'losing_days':[r for r in rows if r['lost_day']],
            'Belgium':[r for r in rows if r['country']=='BE'],
            'seed72982':[r for r in rows if r['seed']==72982],
            'Belgium_seed72982':[r for r in rows if r['country']=='BE' and r['seed']==72982],
            **{arm+'_parents':[r for r in rows if r['parent_arm']==arm] for arm in ('economic','graph')}}
    out={}
    for name,group in groups.items():
        arms={}
        for arm in GRAPH_METHODS:
            all_deltas=[phase_diff(r,arm,'economic') for r in group]
            arms[arm]=dict(**{k:fmean(d[k] for d in all_deltas) for k in all_deltas[0]},
                           wins=sum(d['terminal_U']>core.EPS for d in all_deltas),
                           losses=sum(d['terminal_U']<-core.EPS for d in all_deltas))
        out[name]=dict(parents=len(group),arms=arms)
    return out


def online_summary(rows):
    import numpy as np

    days={r['case']:r['country'] for r in rows}
    rng=np.random.default_rng(72992)
    out={}
    for arm in GRAPH_METHODS:
        for ref in ('v1','economic'):
            contrasts={day:fmean(phase_diff(r,arm,ref)['terminal_U'] for r in rows if r['case']==day) for day in days}
            nations={n:[v for d,v in contrasts.items() if days[d]==n] for n in ('BE','NL')}
            by_country={n:fmean(v) for n,v in nations.items()}
            by_seed={s:fmean(phase_diff(r,arm,ref)['terminal_U'] for r in rows if r['seed']==s)
                     for s in sorted({r['seed'] for r in rows})}
            draws=[rng.choice(v,size=(10000,len(v)),replace=True).mean(axis=1) for v in nations.values()]
            interval=np.percentile((draws[0]+draws[1])/2,[2.5,97.5]).tolist()
            value=fmean(by_country.values())
            wins=Counter('wins' if v>core.EPS else 'losses' if v<-core.EPS else 'ties' for v in contrasts.values())
            out[f'{arm}_minus_{ref}']=dict(delta_U=value,by_country=by_country,by_seed=by_seed,by_day=contrasts,
                 interval_U=interval,**{k:wins[k] for k in ('wins','ties','losses')},
                 gate=value>=3 and min(by_country.values())>0 and min(by_seed.values())>0 and wins['wins']>=6 and interval[0]>0)
    return out


def audit(output,receipt,replay):
    plan=core.read(output/'plan.json')
    expected=core.tasks(plan['cpus'],plan['smoke'])
    if (plan!=dict(expected,arms=list(expected['arms'])) or
            {p.stem for p in (output/'blocks').glob('*.json')}!={b['key'] for b in plan['blocks']}):
        raise ValueError('The registered matched matrix is incomplete')
    typ,_=core.task_module()
    rows=[]
    for block in plan['blocks']:
        r=core.read(output/'blocks'/f"{block['key']}.json")
        task=typ(block['case'])
        initial=initial_fleet(task,block)
        u0=task.evaluate(initial,audit=True)['net_benefit_U']
        if (any(r[k]!=v for k,v in block.items()) or r['identity']!=task.identity()
                or core.fleet(r['initial_routes'])!=initial or set(r['arms'])!=set(plan['arms'])):
            raise ValueError('Paired source, methods or initial fleet differs')
        core.within(r['initial_U'],u0,'Different initial objective')
        arms={}
        for name,saved in r['arms'].items():
            item=core.audit_arm(task,block,'v1',saved,initial,u0)
            if name!='v1':
                mid=audit_phase(task,name,saved,block,u0)
                item['strict_states']+=mid['strict_states']
                item['strict_routes']+=mid['strict_routes']
                item['midpoint']=mid
            arms[name]=item
        rows.append(dict(block,arms=arms))
        print(f"{len(rows)}/{len(plan['blocks'])} independent blocks audited",flush=True)
    items=[a for r in rows for a in r['arms'].values()]
    timely={a:sum(r['arms'][a]['midpoint']['timely'] for r in rows) for a in GRAPH_METHODS}
    is_smoke=plan['smoke']
    if is_smoke and min(timely.values())!=len(rows):
        raise ValueError('Both graph methods need a timely candidate on both smoke blocks')
    stats={} if is_smoke else (replay_summary(rows) if replay else online_summary(rows))
    gates={} if replay or is_smoke else {a:timely[a]==len(rows) and all(stats[f'{a}_minus_{b}']['gate']
                                 for b in ('v1','economic')) for a in GRAPH_METHODS}
    core.write(receipt,dict(status='PASS',smoke=is_smoke,replay=replay,blocks=len(rows),endpoints=len(items),
        strict_states=sum(a['strict_states'] for a in items),strict_routes=sum(a['strict_routes'] for a in items),
        max_error_U=max(a['max_error_U'] for a in items),timely=timely,contrasts=stats,gate=gates,records=rows))


def main(replay):
    from functools import partial

    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpus',type=int,nargs='+')
    parser.add_argument('--worker',type=int)
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    core.__file__,core.tasks=sys.argv[0],partial(tasks,replay=replay)
    core.ARMS,core.SEEDS,core.ARM_ORDER_SEED=('v1',*METHODS),(72987,72988,72989),72991
    if args.worker is not None:
        work(args.output,args.worker)
    elif args.audit is not None:
        audit(args.output,args.audit,replay)
    else:
        core.batch(args.output,args.cpus,args.smoke)
