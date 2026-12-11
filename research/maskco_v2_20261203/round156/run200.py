"""Audit shared-parent continuations, then test the selected 200-customer arm."""

from argparse import ArgumentParser
from contextlib import contextmanager
from functools import partial
import os
from pathlib import Path
from random import Random
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round155'))
import run_fast

trial,core = run_fast.trial,run_fast.core
SEEDS = (73021,73022,73023)
REPLAY_ARMS = ('economic','graph_restart','graph_economic_work')
MODULE_ARMS = ('economic','economic_first')


def panel():
    return {k:x for k,x in trial.scale.panel().items() if x['N']==200}


def tasks(cpus,smoke,recipe=None):
    blocks = []
    if smoke:
        for i,row in enumerate(core.read(HERE/'parents.json')):
            blocks.append(dict(row,cpu=cpus[i % len(cpus)],
                               module_order=Random(73024+i).sample(MODULE_ARMS,2),
                               arm_order=Random(73078+i).sample(REPLAY_ARMS,3)))
        arms = REPLAY_ARMS
    else:
        arms = trial.ARMS
        for i,(row,seed) in enumerate((x,s) for s in SEEDS for x in panel().values()):
            case = row['case']
            blocks.append(dict(case=case,source=row['source'],N=200,seconds=60,seed=seed,
                               key=f'{case}_{seed}',cpu=cpus[i % len(cpus)],
                               arm_order=Random(73120+i).sample(arms,3),recipe=recipe))
    return dict(cpus=cpus,smoke=smoke,recipe=recipe,arms=list(arms),blocks=blocks)


@contextmanager
def graph_engine():
    import compact_graph
    import handoff

    propose = handoff.GraphProcess.propose

    def bounded(graph,parent,started,deadline):
        tick = perf_counter()
        candidate,status = propose(graph,parent,started,min(tick+.15,deadline))
        if candidate is not None:
            candidate['roundtrip_s'] = perf_counter()-tick
        return candidate,status

    with (patch.object(handoff,'graph_worker',compact_graph.graph_worker),
          patch.object(handoff.GraphProcess,'propose',bounded)):
        yield


def replay_work(output,cpu):
    import handoff
    from native_size import ProjectionTask,SizedProvider,prepare
    import resume_policy
    import v1_native
    import v2_arms

    rows = panel()
    for b in core.read(output/'plan.json')['blocks']:
        if b['cpu']!=cpu:
            continue
        initial = core.fleet(b['routes'])
        row = dict(rows[b['case']],initial_routes=initial,initial_U=b['U'])
        task = ProjectionTask(row)
        core.within(task.evaluate(initial,audit=True)['net_benefit_U'],b['U'],'Archived opening score differs')
        stage_dir = output.with_name(output.name+'_native')/'n200'
        split = v2_arms.prepare(task,initial)
        saved = dict(b,modules={},arms={})
        with graph_engine(),handoff.GraphProcess(row) as graph:
            for a in b['module_order']:
                task.route.cache_clear()
                saved['modules'][a] = trial.replay(task,a,split,graph)
        native = prepare(task,stage_dir,False)
        pure = saved['modules']['economic']['midpoint']['returned']
        compact = saved['modules']['economic_first']['midpoint']
        best,short = compact['returned'],compact['graph_parent']
        configs = {'economic':(pure,pure), 'graph_restart':(best,best), 'graph_economic_work':(best,short)}
        with patch.object(v1_native,'RepairProvider',SizedProvider):
            for a in b['arm_order']:
                task.route.cache_clear()
                incumbent,working = configs[a]
                tick = perf_counter()
                result = resume_policy.execute(task,core.fleet(incumbent['routes']),b['seed'],b['seconds'],native,
                                               work=core.fleet(working['routes']),charged=b['charged_s'],epoch=b['epoch'])
                result.update(budget_s=b['seconds'],cpu_affinity=sorted(os.sched_getaffinity(0)),
                              managed_wall_s=perf_counter()-tick,working_routes=working['routes'],working_U=working['U'])
                saved['arms'][a] = result
        core.write(output/'blocks'/f"{b['key']}.json",saved)
        print(b['key'],{a:round(r['U']-b['U'],2) for a,r in saved['arms'].items()},flush=True)


def average(rows):
    return {key:fmean(row['deltas'][key] for row in rows) for key in rows[0]['deltas']}


def audit_replay(output,receipt):
    from native_size import ProjectionTask

    plan = core.read(output/'plan.json')
    if plan!=tasks(plan['cpus'],True) or {p.stem for p in (output/'blocks').glob('*.json')}!={b['key'] for b in plan['blocks']}:
        raise ValueError('Shared-parent allocation is incomplete')
    rows = panel()
    records = []
    counts,total_routes = 0,0
    for b in plan['blocks']:
        raw = core.read(output/'blocks'/f"{b['key']}.json")
        if any(raw[k]!=v for k,v in b.items()) or set(raw['arms'])!=set(REPLAY_ARMS):
            raise ValueError('Archived block, budget or arms changed')
        task = ProjectionTask(rows[b['case']])
        opening = core.fleet(b['routes'])
        core.within(task.evaluate(opening,audit=True)['net_benefit_U'],b['U'],'Archived opening value differs')
        for m in raw['modules'].values():
            if core.fleet(m['history'][0]['routes'])!=opening:
                raise ValueError('The paired module did not start from the archived fleet')
            phase = trial.audit_phase(task,m,formal=False)
            for e in m['history']:
                core.within(task.evaluate(e['routes'],audit=True)['net_benefit_U'],e['U'],'Paid module accepts differ')
            counts += phase['strict_states']+len(m['history'])
            total_routes += phase['strict_routes']+sum(len(e['routes']) for e in m['history'])
        pure = raw['modules']['economic']['midpoint']['returned']
        compact = raw['modules']['economic_first']['midpoint']
        best,short = compact['returned'],compact['graph_parent']
        starts = {'economic':(pure,pure), 'graph_restart':(best,best), 'graph_economic_work':(best,short)}
        arms = {}
        for name,result in raw['arms'].items():
            initial,working = starts[name]
            if core.fleet(result['working_routes'])!=core.fleet(working['routes']):
                raise ValueError('Paired continuation did not use the registered work fleet')
            core.within(task.evaluate(result['working_routes'],audit=True)['net_benefit_U'],
                        working['U'],'Initial work score differs')
            item = core.audit_arm(task,b,'v1',result,core.fleet(initial['routes']),initial['U'])
            item.update(initial_U=initial['U'],working_U=working['U'],forwards=result['forwards'],
                        anytime_U={str(s):[e['U'] for e in result['history'] if e['elapsed_s']<=s][-1]
                                   for s in (1.6,4.8,8.0)})
            counts += item['strict_states']+1
            total_routes += item['strict_routes']+len(working['routes'])
            arms[name] = item
        econ,graph,keep = (arms[a] for a in REPLAY_ARMS)
        module = graph['initial_U']-econ['initial_U']
        continued = (graph['U']-graph['initial_U'])-(econ['U']-econ['initial_U'])
        terminal = graph['U']-econ['U']
        core.within(module+continued,terminal,'Shared-parent stages do not reconcile')
        records.append(dict(case=b['case'],key=b['key'],source=b['source'],seed=b['seed'],parent_source=b['parent_source'],
                            graph_accepted=compact['graph_accepted'],arms=arms,deltas=dict(module_U=module,
                            continued_U=continued,terminal_U=terminal,keep_minus_graph_U=keep['U']-graph['U'],
                            keep_minus_economic_U=keep['U']-econ['U'])))
    cases = {c:average([r for r in records if r['case']==c]) for c in sorted({r['case'] for r in records})}
    sources = {s:average([r for r in records if r['source']==s]) for s in ('GH','XTW')}
    balanced = {k:fmean(r[k] for r in sources.values()) for k in sources['GH']}
    retain = (balanced['keep_minus_graph_U']>=3 and
              all(sources[s]['keep_minus_graph_U']>0 for s in sources) and
              sum(d['keep_minus_graph_U']>core.EPS for d in cases.values())>=5)
    late = sources['GH']['module_U']>=5 and sources['GH']['continued_U']<=-10
    recipe = 'keep_economic_work' if retain else 'late54' if late else 'original45'
    core.write(receipt,dict(status='PASS',smoke=True,blocks=len(records),endpoints=3*len(records),
                            module_endpoints=2*len(records),strict_states=counts,strict_routes=total_routes,
                            graph_accepted=sum(r['graph_accepted'] for r in records),
                            budget_s=[min(b['seconds'] for b in plan['blocks']),max(b['seconds'] for b in plan['blocks'])],
                            recipe=recipe,balanced=balanced,by_case=cases,by_source=sources,records=records))


def main():
    import handoff
    from native_size import stage
    import resume_policy

    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpus',type=int,nargs='+')
    parser.add_argument('--worker',type=int)
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--smoke',action='store_true')
    a = parser.parse_args()
    frozen = core.read(a.output/'plan.json') if a.worker is not None or a.audit is not None else None
    smoke = a.smoke if frozen is None else frozen['smoke']
    recipe = None if smoke else core.read(a.output.with_name('smoke01')/'summary.json')['recipe']
    trial.SEEDS = SEEDS
    trial.scale.SIZES = (200,)
    trial.panel = panel
    if a.worker is not None:
        if smoke:
            os.sched_setaffinity(0,{a.worker})
            replay_work(a.output,a.worker)
        else:
            from compact_graph import graph_worker
            run_fast.worker_override = graph_worker
            with patch.object(handoff,'run',partial(resume_policy.live,recipe=recipe)):
                run_fast.work(a.output,a.worker)
    elif a.audit is not None:
        if smoke:
            audit_replay(a.output,a.audit)
        else:
            with patch.object(trial,'tasks',partial(tasks,recipe=recipe)):
                trial.audit(a.output,a.audit)
    else:
        stage(a.output.with_name(a.output.name+'_native'),(200,))
        core.__file__,core.tasks = sys.argv[0],partial(tasks,recipe=recipe)
        core.batch(a.output,a.cpus,smoke)


if __name__=='__main__':
    main()
