"""Collect strict post-tail continuation labels with a charged shared economic graph."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / p) for p in ('round67', 'round70', 'round71')]
from paired_cycles import arc_values, core, cycles, new_exact, np, pack, proposals, read, stage, top_cycles, write
from freight200 import create
from freight_pair import load_pinned_alns, search_for_size
from collect_actions import records, registry, external_scope

ARMS = ('pair', 'cycle', 'restart')
BUDGET = .8
SEED = 72407
EPS = 1e-6


def graph_features(task, routes, size, previous):
    t = perf_counter()
    args = pack(task, routes)
    route, _, edge = arc_values(*args)
    scores, _, ntri, narc = top_cycles(route, edge)
    cuts = len(route)
    paired = (edge + edge.T)[np.triu_indices(cuts, 1)]
    pair = paired[np.isfinite(paired)]
    tri = scores[np.isfinite(scores)]
    lengths = [len(r) for r in routes]
    loads = [sum(task.ins['nodes'][u][3] for u in r) / task.c['routing']['capacity_kg'] for r in routes]
    features = dict(size=size, routes_per_100=len(routes)*100/size, largest_route=max(lengths),
        load_sd=float(np.std(loads)), prior_pair_s=previous['duration'], prior_pair_u=previous['gain_U']/size,
        prior_pair_accepts=previous['acceptance_count'], cuts=cuts, arc_density=int(narc)/max(cuts**2,1),
        pair_density=len(pair)/max(len(paired),1), tri_per_cut=int(ntri)/max(cuts,1),
        best_pair=max([0., *pair])/size, best_tri=max([0., *tri])/size,
        pair_positive=int(np.sum(pair>EPS))/max(len(pair),1), tri_positive_top128=int(np.sum(tri>EPS)))
    return features, perf_counter()-t


def run_branch(task, parent, scope_factory, method, configured):
    task.route.cache_clear()
    with scope_factory(task):
        if method == 'restart':
            with patch.object(core.staged.jit_alns, 'search_scope', lambda _: scope_factory(task)):
                started = perf_counter()
                phase = core.staged.alns_phase(task, parent['routes'], core.JitOptions(task), configured, started+BUDGET, started)
                if phase['failure'] or not phase['selected_incumbent_in_budget'] or not phase['history']:
                    raise ValueError('ALNS restart did not return a strictly selected incumbent')
                history = [dict(U=e['score']['net_benefit_U'], routes=e['routes'], global_elapsed_s=e['global_elapsed_s'])
                           for e in phase['history']]
                calls, late = phase['jit_route_requests'], None
        else:
            exact = new_exact()
            started = perf_counter()
            _, tail = stage(task, parent, exact, started, BUDGET, proposals if method=='pair' else cycles)
            history, calls, late = tail['history'], tail['calls'], tail['late']
        wall_s = perf_counter()-started
    last_u, last_t = parent['U'], 0.
    for event in history:
        value = task.evaluate(event['routes'], audit=True)
        t, U = event['global_elapsed_s'], event['U']
        if (not value['independently_audited'] or abs(value['net_benefit_U']-U)>EPS or
                not last_t <= t <= BUDGET or U < last_u-EPS):
            raise ValueError('Continuation missed the registered strict action clock or objective')
        last_u, last_t = U, t
    return dict(history=history, gain_U=last_u-parent['U'], wall_s=wall_s, calls=calls, late=late)


def get_samples(prior, freight):
    with (prior / 'labels.jsonl').open(encoding='utf-8') as stream:
        archive = {r['parent_id']: r for r in map(json.loads, stream) if r['budget_s'] == .3}
    panel = core.ExposedP10()
    for kind, case, size in registry():
        task, _, source, geometry, _, parents = records(kind, case, size, panel)
        scope = external_scope if kind=='external' else core.operation_scope
        for phase, *_ in parents:
            parent_id = f'{case}_N{size}_{phase}'
            row = archive[parent_id]
            if row['geometry'] != geometry or row['source'] != source:
                raise ValueError('Post-tail state geometry/source changed')
            branch = row['macro']
            previous = dict(duration=.3, gain_U=branch['gain_U'], acceptance_count=len(branch['history']))
            yield task, scope, dict(parent_id=parent_id, case=case, geometry=geometry, source=source, N=size), branch, previous
    for path in sorted(freight.glob('*_p200.json')):
        row = read(path)
        case = row['case']
        task, _ = create(case, 200)
        first = row['arms']['pair2_pair']['first']
        marker = dict(U=row['parent_U'], routes=read(V2/'round71/paired01'/path.name)['parent']['routes'])
        branch = first['history'][-1] if first['history'] else marker
        previous = dict(duration=2., gain_U=branch['U']-row['parent_U'], acceptance_count=len(first['history']))
        yield task, core.operation_scope, dict(parent_id=f'{case}_N200_freight2', case=case,
                geometry=task.identity()['mother_geometry'], source='VRPPDL', N=200), branch, previous


def summarize(rows):
    mothers = defaultdict(list)
    for row in rows:
        full = {m:r['gain_U'] for m,r in row['branches'].items()}
        charged = row['charged_U']
        fixed = 'cycle' if row['N']==500 else 'pair'
        mothers[row['source'],row['geometry']].append(dict(**full, size_rule=full[fixed],
                    charged_oracle=max(charged.values()), charged_size=charged[fixed]))
    by_source = defaultdict(list)
    for (source, _), records in mothers.items():
        by_source[source].append({a:fmean(r[a] for r in records) for a in records[0]})
    fixed = (*ARMS, 'size_rule')
    aggregates = {s:{a:fmean(r[a] for r in group) for a in group[0]} for s,group in by_source.items()}
    overall = {a:fmean(r[a] for group in by_source.values() for r in group) for a in next(iter(aggregates.values()))}
    strong = max(fixed,key=overall.get)
    per_source = {s:dict(**m, best_fixed=max(fixed,key=m.get),
                   positive_vs_own_fixed=sum(r['charged_oracle']>r[max(fixed,key=m.get)]+EPS for r in by_source[s]))
                  for s,m in aggregates.items()}
    margin=overall['charged_oracle']-overall[strong]
    gate=margin>=.5 and sum(s['positive_vs_own_fixed']>=2 for s in per_source.values())>=2
    return dict(mothers=len(mothers), overall=overall, strongest=strong, margin_U=margin, by_source=per_source, gate=gate)


def run(prior, freight, output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.staged.SEED = SEED
    output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    load_pinned_alns()
    rows, warmed = [], set()
    configurations = {n:search_for_size(n) for n in (100,200,500)}
    for index, (task, scope, meta, branch, previous) in enumerate(get_samples(prior,freight)):
        n=meta['N']
        routes=tuple(map(tuple, branch['routes']))
        parent=dict(routes=routes,U=branch['U'],global_elapsed_s=0.)
        with scope(task):
            source=task.evaluate(routes,audit=True)
            if not source['independently_audited'] or abs(source['net_benefit_U']-parent['U'])>EPS:
                raise ValueError('Saved post-tail parent fails source audit')
            if n not in warmed:
                option=core.JitOptions(task)
                option(task,((2,),),1)
                graph_features(task,routes,n,previous)
                next(proposals(task,routes,'tail_economic'),None)
                warmed.add(n)
            task.route.cache_clear()
            features, feature_s=graph_features(task,routes,n,previous)
        order=np.random.default_rng([SEED,index]).permutation(ARMS).tolist()
        results={m:run_branch(task,parent,scope,m,configurations[n]) for m in order}
        allowed=max(0.,BUDGET-feature_s)
        charged={m:max([0.,*(e['U']-parent['U'] for e in arm['history'] if e['global_elapsed_s']<=allowed)])
                 for m,arm in results.items()}
        row=dict(**meta,parent=parent,features=features,feature_s=feature_s,arm_order=order,
                 branches=results,charged_s=allowed,charged_U=charged,budget_s=BUDGET)
        write(output/f'{meta["parent_id"]}.json',row)
        rows.append(row)
        if smoke and (index>=1):
            break
    if not smoke and len(rows)!=96:
        raise ValueError('Expected 96 declared post-tail parent states')
    report=dict(status='COMPLETE',parents=len(rows),endpoints=len(rows)*len(ARMS),cpu=cpu,wall_s=perf_counter()-start,
                audits=len(rows)+sum(len(a['history']) for r in rows for a in r['branches'].values()),**summarize(rows))
    write(output/'summary.json',report)
    print(report,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prior',type=Path,default=V2/'round52/labels01')
    parser.add_argument('--freight',type=Path,default=V2/'round72/paired01')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=1)
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    run(args.prior,args.freight,args.output,args.cpu,args.smoke)
