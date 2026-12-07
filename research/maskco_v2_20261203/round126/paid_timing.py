"""Collect same-parent downstream labels for paid strict graph timing decisions."""

import argparse
from functools import partial
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ('round102','round120','round119')]
from freight_paid import EPS, call_tail, core, graph_order, new_exact, np, proposals, verify
from full_match import jobs, panel_for
from paid_screen import screened_price

MODES = ('pair', 'restart_pair', 'graph_first', 'graph_after_pair')
BUDGET = .8
PROBE = .35
CONSTRUCT = partial(graph_order, pricer=screened_price)


def donor_paths():
    freight = ROOT / 'round73/actual01'
    for file in sorted(freight.glob('*/alns45_bound_tail.json')):
        yield 'VRPPDL', file, 72319, (56., 58.)
    switch = ROOT / 'round102/actual01'
    for data, case, _ in jobs(False):
        yield data, switch/f'{data}_{case}'/'triple.json', 72453, (56., 58.)
        original = ROOT / ('round88/actual01' if data == 'GH' else 'round68/actual01')
        for seed in (72318, 72320):
            yield data, original / f'{case}_{seed}' / 'cycle.json', seed, (58.,)


def donors():
    for source, path, seed, phases in donor_paths():
        recorded = core.read(path)
        n = 200 if source == 'VRPPDL' else 500
        if (recorded['N'],recorded['seconds'],recorded['seed']) != (n,60.,seed):
            raise ValueError('Archive identity differs from the registered timing bank')
        events = [recorded['single_terminal'], *recorded['tail_history']]
        for phase in phases:
            prior = [r for r in events if r['global_elapsed_s'] <= phase]
            if not prior:
                raise ValueError('Missing original state by the registered action time')
            row = prior[-1]
            past = [r for r in prior if r['global_elapsed_s'] >= phase-1.2]
            routes = tuple(map(tuple,row['routes']))
            lengths = np.asarray([len(r) for r in routes])
            x = dict(size=n, phase_s=phase, seconds_since_acceptance=phase-row['global_elapsed_s'],
                     recent_acceptances=len(past), recent_gain_U=past[-1]['U']-past[0]['U'] if past else 0.,
                     gain_since_single_U=row['U']-events[0]['U'], routes=len(routes),
                     mean_route_length=float(lengths.mean()), sd_route_length=float(lengths.std()),
                     max_route_length=int(lengths.max()), singleton_share=float(np.mean(lengths==1)))
            yield dict(case=recorded['case'], seed=seed, phase=phase, source=source, N=n,
                       identity=recorded['identity'], donor=path.relative_to(ROOT).as_posix(), features=x,
                       original_selected_s=row['global_elapsed_s'],
                       state=dict(U=row['U'], routes=routes, global_elapsed_s=0.))


def execute(task, state, mode):
    task.route.cache_clear()
    exact = new_exact()
    with core.operation_scope(task):
        started = perf_counter()
        deadline = started + BUDGET
        current = state
        h = []
        calls = late = 0
        if mode in ('restart_pair','graph_after_pair'):
            current, pre, count, expired = call_tail(task, current, exact, started, started+PROBE, proposals)
            h.extend(pre)
            calls += count
            late += expired
        probe = dict(gain_U=current['U']-state['U'], wall_s=perf_counter()-started, calls=calls)
        graph = None
        if mode in ('graph_first','graph_after_pair'):
            before = perf_counter()
            order, cert, variants = CONSTRUCT(task,current['routes'],'all_seams')
            graph = dict(certificate_U=cert, variants=variants, build_s=perf_counter()-before,
                         timely=False, gain_U=0.)
            if perf_counter() < deadline:
                found = exact(task, order)
                elapsed = perf_counter()-started
                true_gain = found['strict_U']-current['U']
                if true_gain + EPS < cert:
                    raise ValueError('Graph bound exceeds original strict acceptance value')
                graph.update(timely=elapsed<=BUDGET, strict_gain_U=true_gain, selected_s=elapsed,
                             audit_error_U=found['audit_error_U'])
                if graph['timely'] and true_gain>EPS:
                    current = dict(U=found['strict_U'],routes=found['routes'],global_elapsed_s=elapsed)
                    h.append(current)
                    graph['gain_U'] = true_gain
            late += int(not graph['timely'])
        final, post, count, expired = call_tail(task,current,exact,started,deadline,proposals)
        wall_s = perf_counter()-started
    return dict(gain_U=final['U']-state['U'], best=final, history=h+post, probe=probe, graph=graph,
                calls=calls+count, late=late+expired, wall_s=wall_s)


def summarize(rows):
    output = {}
    for source in ('GH','XTW','VRPPDL'):
        g = [r for r in rows if r['source']==source]
        if not g:
            continue
        mothers = {}
        for name in sorted({r['case'] for r in g}):
            local = [r for r in g if r['case']==name]
            val = {m:fmean(r['arms'][m]['gain_U'] for r in local) for m in MODES}
            val['oracle'] = fmean(max(a['gain_U'] for a in r['arms'].values()) for r in local)
            mothers[name] = val
        means = {m:fmean(x[m] for x in mothers.values()) for m in (*MODES,'oracle')}
        fixed = max(MODES,key=means.__getitem__)
        output[source] = dict(states=len(g), mothers=mothers, means=means, best=fixed,
            headroom_U=means['oracle']-means[fixed], improved=sum(x['oracle']>x[fixed]+EPS for x in mothers.values()),
            graph_late={m:sum(not r['arms'][m]['graph']['timely'] for r in g) for m in MODES[-2:]})
    return output


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, t_cpu = perf_counter(), process_time()
    archive = list(donors())
    if len(archive)!=52:
        raise ValueError('The original registered timing bank must contain exactly 52 states')
    if smoke:
        archive = [next(d for d in archive if d['source']==s) for s in ('GH','XTW','VRPPDL')]
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(cpu=cpu,smoke=smoke,arms=MODES,
                                        parents=[dict(file=d['donor'], phase=d['phase']) for d in archive]))
    warm_t = perf_counter()
    first = archive[0]
    panel = panel_for(first['source'])
    task, _, _ = panel.task(first['case'],first['N'])
    execute(task,first['state'],'graph_first')
    warm_s = perf_counter()-warm_t
    rows = []
    for index,d in enumerate(archive):
        panel = panel_for(d['source'])
        task,_,_ = panel.task(d['case'],d['N'])
        verifier,_,_ = panel.task(d['case'],d['N'])
        if task.identity()!=d['identity'] or verifier.identity()!=d['identity']:
            raise ValueError('Original source does not match archived donor identity')
        order = np.random.default_rng([72601,index]).permutation(MODES).tolist()
        arms = {}
        for m in order:
            out = execute(task,d['state'],m)
            out['audits'] = verify(verifier,d['state'],out)
            arms[m] = out
        row = dict(d,arms=arms,order=order)
        core.write(output/f"{d['source']}_{d['case']}_{d['seed']}_{int(d['phase'])}.json",row)
        rows.append(row)
        print(d['source'],d['case'],d['seed'],d['phase'],{m:round(o['gain_U'],4) for m,o in arms.items()},flush=True)
    stats = summarize(rows)
    gate = all(stats[s]['headroom_U']>=1. and stats[s]['improved']>=2 for s in ('GH','XTW'))
    core.write(output/'summary.json',dict(status='COMPLETE',parents=len(rows),endpoints=len(rows)*len(MODES),
        audits=sum(a['audits'] for r in rows for a in r['arms'].values()),gate=gate,stats=stats,
        wall_s=perf_counter()-t,cpu_s=process_time()-t_cpu,warm_s=warm_s,cpu=cpu))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
