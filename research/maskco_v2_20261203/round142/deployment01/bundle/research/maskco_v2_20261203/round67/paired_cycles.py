"""Test whether a charged cycle phase adds to a same-time pair-tail search."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0,str(V2/'round66'))
from tail_cycles import arc_values, core, new_exact, np, pack, proposals, read, rotations, top_cycles, write
import online_tail

ARMS = ('pair4','pair2_pair','pair2_cycle')


def cycles(task,routes,method):
    args = pack(task,routes)
    route,cuts,edges = arc_values(*args)
    scores,vertices,_,_ = top_cycles(route,edges)
    for order,_ in rotations(routes,route,cuts,args[4],scores,vertices):
        yield order


def stage(task, parent, exact, start, cutoff, frontier):
    with patch.object(online_tail,'proposals',frontier):
        best, history, calls, late = online_tail.tail(task,parent,'tail_economic',exact,start,start+cutoff)
    return best, dict(history=history,calls=calls,late=late,finish_s=perf_counter()-start)


def arm(panel,case,size,parent,kind):
    task,_,_ = panel.task(case,size)
    routes = tuple(map(tuple,parent['routes']))
    base = dict(routes=routes,U=parent['U'],global_elapsed_s=0.)
    exact = new_exact()
    with core.operation_scope(task):
        start = perf_counter()
        best, first = stage(task,base,exact,start,4. if kind=='pair4' else 2.,proposals)
        second = None
        if kind!='pair4':
            best,second = stage(task,best,exact,start,4.,cycles if kind.endswith('cycle') else proposals)
        wall_s = perf_counter()-start
    fresh,_,_ = panel.task(case,size)
    history = [*first['history'],*(second['history'] if second else [])]
    last_t,last_U=0.,base['U']
    for item in [base,*history,best]:
        actual = fresh.evaluate(item['routes'],audit=True)
        if (not actual['independently_audited'] or abs(actual['net_benefit_U']-item['U'])>1e-6
            or not last_t<=item['global_elapsed_s']<=4. or item['U']<last_U-1e-6):
            raise ValueError('Saved accepted state disagrees with actual cutoff or original strict price')
        last_t,last_U=item['global_elapsed_s'],item['U']
    return dict(best=best,gain_U=best['U']-base['U'],first=first,second=second,wall_s=wall_s,audits=len(history)+2)


def run(actual,output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    panel = core.ExposedP10()
    output.mkdir(parents=True,exist_ok=False)
    cases = [(case,size) for case,size,_ in core.schedule() if size==500]
    start = perf_counter()
    rows = []
    for index,(case,size) in enumerate(cases):
        parent = read(actual/core.key(case,size)/'alns45_bound_tail.json')['single_terminal']
        if index==0:
            task,_,_ = panel.task(case,size)
            with core.operation_scope(task):
                routes = tuple(map(tuple,parent['routes']))
                next(proposals(task,routes,'tail_economic'),None)
                next(cycles(task,routes,'tail_economic'),None)
            warm_s = perf_counter()-start
            write(output/'plan.json',dict(cpu=cpu,cases=cases,arms=ARMS,warm_s=warm_s))
        order = np.random.default_rng([72396,index]).permutation(ARMS).tolist()
        arms = {kind:arm(panel,case,size,parent,kind) for kind in order}
        row = dict(case=case,size=size,order=order,parent_U=parent['U'],arms=arms)
        write(output/f'{core.key(case,size)}.json',row)
        rows.append(row)
    summary = {a:fmean(r['arms'][a]['gain_U'] for r in rows) for a in ARMS}
    contrast = {r['case']:r['arms']['pair2_cycle']['gain_U']-r['arms']['pair4']['gain_U'] for r in rows}
    gate = fmean(contrast.values())>1e-6 and sum(d>1e-6 for d in contrast.values())>=2
    report = dict(status='COMPLETE',gate=gate,endpoints=len(rows)*len(ARMS),means_U=summary,
                  contrast_U=contrast,wall_s=perf_counter()-start,warm_s=warm_s,cpu=cpu,
                  strict_audits=sum(a['audits'] for r in rows for a in r['arms'].values()))
    write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actual',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    run(args.actual,args.output,args.cpu)
