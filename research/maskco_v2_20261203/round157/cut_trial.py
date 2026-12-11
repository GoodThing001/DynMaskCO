"""Compare 45- and 54-second interventions in the same 200-customer blocks."""

from argparse import ArgumentParser
from contextlib import ExitStack
import os
from pathlib import Path
from random import Random
from statistics import fmean, median
import sys
from time import perf_counter, process_time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round156'))
import run200

trial,core = run200.trial,run200.core
SEEDS = run200.SEEDS
CUTS = (45,54)
ARMS = ('v1','economic45','graph45','economic54','graph54')
SOURCES = ('GH','XTW')


def tasks(cpus,smoke):
    blocks = []
    if not smoke:
        for i,(row,seed) in enumerate((r,s) for s in SEEDS for r in run200.panel().values()):
            case = row['case']
            order = Random(73160+i).sample(ARMS,len(ARMS))
            blocks.append(dict(case=case,source=row['source'],N=200,seconds=60,seed=seed,
                               key=f'{case}_{seed}',cpu=cpus[i%len(cpus)],arm_order=order))
    return dict(cpus=cpus,smoke=smoke,blocks=blocks,arms=list(ARMS))


def admission(output,cpus):
    from native_size import ProjectionTask

    prior = core.read(HERE/'prior_local.json')
    if prior['status']!='PASS' or prior['endpoints']!=72 or not prior['gate']['v1']:
        raise ValueError('The inherited 200-customer runtime and strict scoring did not pass')
    counts = {source:0 for source in SOURCES}
    for row in run200.panel().values():
        run200.trial.common(row,ProjectionTask(row))
        counts[row['source']] += 1
    if counts!={'GH':5,'XTW':3} or len(tasks(cpus,False)['blocks'])!=24:
        raise ValueError('The registered 200-customer panel differs')
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'summary.json',dict(status='PASS',smoke=True,endpoints=0,prior_audited_endpoints=72,
                                         admitted_mothers=counts))


def work(output,cpu):
    os.sched_setaffinity(0,{cpu})
    import handoff
    from native_size import ProjectionTask,SizedProvider,prepare
    import resume_policy
    import v1_native
    import v2_arms

    rows = run200.panel()
    plan = core.read(output/'plan.json')
    for b in plan['blocks']:
        if b['cpu']!=cpu:
            continue
        row = rows[b['case']]
        task = ProjectionTask(row)
        initial,u0 = trial.common(row,task)
        started = perf_counter()
        split = v2_arms.prepare(task,initial)
        n200 = output.with_name(output.name+'_native')/'n200'
        native = prepare(task,n200,False)
        saved = dict(b,initial_routes=initial,initial_U=u0,provenance=row['original'],arms={})
        with ExitStack() as active:
            active.enter_context(run200.graph_engine())
            active.enter_context(patch.object(v1_native,'RepairProvider',SizedProvider))
            graphs = {cut:active.enter_context(handoff.GraphProcess(row)) for cut in CUTS}
            saved['preparation_s'] = perf_counter()-started
            for arm in b['arm_order']:
                task.route.cache_clear()
                tick,cpu_tick = perf_counter(),process_time()
                if arm=='v1':
                    result = v1_native.run(task,initial,b['seed'],60,native)
                else:
                    cut = int(arm[-2:])
                    graph = graphs[cut] if arm.startswith('graph') else None
                    method = 'economic_first' if graph else 'economic'
                    recipe = 'late54' if cut==54 else 'original45'
                    result = resume_policy.live(task,initial,b['seed'],60,method,split,native,graph,recipe=recipe)
                result.update(managed_wall_s=perf_counter()-tick,cpu_s=process_time()-cpu_tick,
                              cpu_affinity=sorted(os.sched_getaffinity(0)),budget_s=60)
                saved['arms'][arm] = result
        core.write(output/'blocks'/f"{b['key']}.json",saved)
        print(b['key'],{a:round(r['U'],2) for a,r in saved['arms'].items()},flush=True)


def at(result,wall):
    return [e['U'] for e in result['history'] if e['elapsed_s']<=wall][-1]


def phase(graph,economic):
    g,e = graph['midpoint'],economic['midpoint']
    arrival = g['parent']['U']-e['parent']['U']
    pure_gain = e['returned']['U']-e['parent']['U']
    before_graph = g['graph_parent']['U']-g['parent']['U']-pure_gain
    direct = g['returned']['U']-g['graph_parent']['U']
    remainder = (graph['U']-g['returned']['U'])-(economic['U']-e['returned']['U'])
    final = graph['U']-economic['U']
    core.within(arrival+before_graph+direct+remainder,final,'Phase differences do not reconcile')
    start,end = min(g['opened_s'],e['opened_s']),max(g['resumed_s'],e['resumed_s'])
    start_gap,end_gap = at(graph,start)-at(economic,start),at(graph,end)-at(economic,end)
    return dict(pre=arrival,economic=before_graph,graph=direct,module=before_graph+direct,
                at_handoff=g['returned']['U']-e['returned']['U'],resume=remainder,final=final,
                aligned_pre=start_gap,aligned_module=end_gap-start_gap,aligned_resume=final-end_gap)


def arm_deltas(arms):
    v = {a:r['U'] for a,r in arms.items()}
    a,b = v['graph45']-v['economic45'],v['graph54']-v['economic54']
    return dict(graph45_minus_v1=v['graph45']-v['v1'],graph54_minus_v1=v['graph54']-v['v1'],
                graph45_minus_economic45=a,graph54_minus_economic54=b,
                graph54_minus_graph45=v['graph54']-v['graph45'],
                economic54_minus_economic45=v['economic54']-v['economic45'],
                graph_difference_in_differences=b-a)


def contrast(records):
    import numpy as np

    case_source = {r['case']:r['source'] for r in records}
    rng = np.random.default_rng(73189)
    out = {}
    for name in records[0]['deltas']:
        by_case = {c:fmean(r['deltas'][name] for r in records if r['case']==c) for c in sorted(case_source)}
        groups = {s:[u for c,u in by_case.items() if case_source[c]==s] for s in SOURCES}
        by_source = {s:fmean(vals) for s,vals in groups.items()}
        by_seed = {seed:fmean(fmean(r['deltas'][name] for r in records if r['seed']==seed and r['source']==s)
                              for s in SOURCES) for seed in SEEDS}
        draws = [rng.choice(v,size=(10000,len(v)),replace=True).mean(axis=1) for v in groups.values()]
        interval = np.percentile(np.mean(draws,axis=0),[2.5,97.5]).tolist()
        wins = sum(v>core.EPS for v in by_case.values())
        out[name] = dict(delta_U=fmean(by_source.values()),by_source=by_source,by_seed=by_seed,
                         by_case=by_case,wins=wins,losses=sum(v<-core.EPS for v in by_case.values()),
                         interval_U=interval,stable=interval[0]>0 and min(by_source.values())>0
                         and min(by_seed.values())>0 and wins>=5)
    return out


def grouped_phases(records):
    out = {}
    for seed in (*SEEDS,'all'):
        subset = [r for r in records if seed=='all' or r['seed']==seed]
        out[seed] = {}
        for cut in CUTS:
            key = str(cut)
            by_source = {s:{k:fmean(r['phase'][key][k] for r in subset if r['source']==s)
                            for k in subset[0]['phase'][key]} for s in SOURCES}
            out[seed][key] = {k:fmean(t[k] for t in by_source.values()) for k in by_source['GH']}
    return out


def audit(output,receipt):
    from native_size import ProjectionTask

    plan = core.read(output/'plan.json')
    if plan!=tasks(plan['cpus'],False) or {p.stem for p in (output/'blocks').glob('*.json')}!={b['key'] for b in plan['blocks']}:
        raise ValueError('The registered five-arm paired matrix is incomplete')
    rows,records = run200.panel(),[]
    for b in plan['blocks']:
        raw = core.read(output/'blocks'/f"{b['key']}.json")
        row = rows[b['case']]
        task = ProjectionTask(row)
        initial,u0 = trial.common(row,task)
        if (any(raw[k]!=v for k,v in b.items()) or raw['provenance']!=row['original']
                or core.fleet(raw['initial_routes'])!=initial or set(raw['arms'])!=set(ARMS)):
            raise ValueError('The matched provenance, common initial or arm set differs')
        core.within(raw['initial_U'],u0,'Common start utility differs')
        audited = {}
        for name,result in raw['arms'].items():
            item = core.audit_arm(task,b,'v1',result,initial,u0)
            if result['setup']['native_customers']!=200 or result['iterations']+result['split_orders']<1:
                raise ValueError('The expected native search did not execute')
            if name!='v1':
                mid = trial.audit_phase(task,result,formal=True)
                if not int(name[-2:])<=mid['opened_s']<int(name[-2:])+2:
                    raise ValueError('The requested cut did not fire on time')
                item['midpoint'] = mid
                item['strict_states'] += mid['strict_states']
                item['strict_routes'] += mid['strict_routes']
            audited[name] = item
        arms = raw['arms']
        by_cut = {str(c):phase(arms[f'graph{c}'],arms[f'economic{c}']) for c in CUTS}
        cross = {str(t):at(arms['graph54'],t)-at(arms['graph45'],t) for t in (45.,54.,60.)}
        records.append(dict(b,arms=audited,phase=by_cut,deltas=arm_deltas(audited),common_wall_graph54_minus45=cross))
        print(f"{len(records)}/{len(plan['blocks'])} blocks audited",flush=True)
    items = [v for r in records for v in r['arms'].values()]
    measurements = {}
    for c in CUTS:
        m = [r['arms'][f'graph{c}']['midpoint'] for r in records]
        measurements[c] = dict(graph_timely=sum(x['timely'] for x in m),graph_accepted=sum(x['graph_accepted'] for x in m),
                               opening_median_s=median(x['opened_s'] for x in m),
                               minimum_forwards_after=min(x['forwards_after'] for x in m))
    core.write(receipt,dict(status='PASS',smoke=False,blocks=len(records),endpoints=len(items),
                            strict_states=sum(x['strict_states'] for x in items),
                            strict_routes=sum(x['strict_routes'] for x in items),
                            max_error_U=max(x['max_error_U'] for x in items),cuts=measurements,
                            contrasts=contrast(records),phases=grouped_phases(records),records=records))


def main():
    from native_size import stage

    p = ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpus',type=int,nargs='+')
    p.add_argument('--worker',type=int)
    p.add_argument('--audit',type=Path)
    p.add_argument('--smoke',action='store_true')
    a = p.parse_args()
    if a.worker is not None:
        work(a.output,a.worker)
    elif a.audit is not None:
        audit(a.output,a.audit)
    elif a.smoke:
        admission(a.output,a.cpus)
    else:
        stage(a.output.with_name(a.output.name+'_native'),(200,))
        core.__file__,core.tasks = sys.argv[0],tasks
        core.batch(a.output,a.cpus,False)


if __name__=='__main__':
    main()
