"""Find the best six-customer allocation in the registered fixed-hole neighborhood."""

from argparse import ArgumentParser
from itertools import combinations, combinations_with_replacement, permutations
from statistics import fmean
from time import perf_counter

import psutil

from joint_decode import EPS, HERE, ROOT, fleet, local_problem, read, task_module, within, write


def select_mask(task, route, mask):
    original = task.route(route).net_benefit

    def saved_cost(customer):
        remaining = tuple(node for node in route if node != customer)
        gross = task.model.price * task.ins['nodes'][customer][3]
        return task.route(remaining).net_benefit + gross - original

    return set(sorted(mask.intersection(route),key=lambda i:(-saved_cost(i),i))[:3])


def skeleton(route, selected):
    visible, missing = [], set()
    for node in route:
        if node in selected:
            missing.add(len(visible))
        else:
            visible.append(node)
    return tuple(visible), tuple(sorted(missing))


def restore(base, gaps, order, multiple):
    if not order:
        yield base
    elif not multiple:
        for gap in gaps:
            yield base[:gap] + order + base[gap:]
    else:
        for breaks in combinations_with_replacement(range(len(order)+1),len(gaps)-1):
            marks = (0,*breaks,len(order))
            route = base[:gaps[0]]
            for k, (start,stop) in enumerate(zip(gaps,(*gaps[1:],len(base)))):
                route += order[marks[k]:marks[k+1]] + base[start:stop]
            yield route


def route_catalog(task, base, gaps, nodes, multiple):
    catalog = {}
    indexes = range(len(nodes))
    requests = 0
    for size in range(len(nodes)+1):
        for subset in combinations(indexes, size):
            key = sum(1 << i for i in subset)
            best = (float('-inf'),None)
            assigned = tuple(nodes[i] for i in subset)
            for seq in permutations(assigned):
                for proposal in restore(base,gaps,seq,multiple):
                    result = task.route(proposal) if proposal else None
                    requests += 1
                    if result is None:
                        best = (0.,())
                    elif result.feasible and result.net_benefit > best[0] + EPS:
                        best = (result.net_benefit,proposal)
            catalog[key] = best
    return catalog,requests


def opportunity(task, saved, key, multiple):
    parent = fleet(saved['parent_routes'])
    parent_u = task.evaluate(parent,audit=True)['net_benefit_U']
    within(saved['parent_U'],parent_u,'Archive parent differs')
    if task.identity()!=saved['identity']:
        raise ValueError('Archive task differs')
    original_mask=set(saved['customers'])
    spec=local_problem(task,parent,original_mask)
    if spec is None:
        return dict(key=key,eligible=False)
    a,b=spec[0]
    t=perf_counter()
    selected=[select_mask(task,r,original_mask) for r in (parent[a],parent[b])]
    nodes=tuple(sorted(selected[0]|selected[1]))
    (left,l_gaps),(right,r_gaps)=(skeleton(r,m) for r,m in zip((parent[a],parent[b]),selected))
    cat,l_calls=route_catalog(task,left,l_gaps,nodes,multiple)
    other,r_calls=route_catalog(task,right,r_gaps,nodes,multiple)
    all_nodes=(1<<len(nodes))-1
    best=max(((u+v,l,r) for i,(u,l) in cat.items()
              for v,r in (other[all_nodes^i],) if l is not None and r is not None), default=None)
    context=dict(eligible=True,key=key,case=saved['case'],country=saved['country'],nodes=nodes,pair=(a,b),
                 parent_U=parent_u,requests=l_calls+r_calls)
    if best is None:
        if multiple:
            raise ValueError('The multi-gap catalog should preserve the original feasible assignment')
        return dict(context,gain_U=0.,oracle_U=None,oracle_routes=None,paid_s=perf_counter()-t)
    value,l_route,r_route=best
    remaining=tuple(r for idx,r in enumerate(parent) if idx not in (a,b))
    route_set=remaining+tuple(r for r in (l_route,r_route) if r)
    strict=task.evaluate(route_set,audit=True)['net_benefit_U']
    within(value+sum(task.route(r).net_benefit for r in remaining),strict,'Allocation score differs')
    if multiple and strict < parent_u - EPS:
        raise ValueError('The multi-gap catalog lost the original parent')
    took=perf_counter()-t
    return dict(context,gain_U=max(strict-parent_u,0.),oracle_U=strict,oracle_routes=route_set,paid_s=took)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=str,default='oracle01.json')
    parser.add_argument('--cpu',type=int,required=True)
    parser.add_argument('--multiple',action='store_true')
    args=parser.parse_args()
    psutil.Process().cpu_affinity([args.cpu])
    task_type,_=task_module()
    frozen=read(ROOT/'round33/collect_data01/manifest.json')['pools']
    records=[opportunity(task_type(row['case']),row,key,args.multiple) for key,row in frozen.items()]
    usable=[r for r in records if r['eligible']]
    by_day={c:fmean(r['gain_U'] for r in usable if r['case']==c) for c in sorted({r['case'] for r in usable})}
    value=fmean(by_day.values())
    improved=sum(d>EPS for d in by_day.values())
    results=dict(multiple_gaps=args.multiple,eligible=len(usable),mean_gain_U=value,days_improved=improved,by_day=by_day,
                 parents_improved=sum(r['gain_U']>EPS for r in usable),requests=sum(r['requests'] for r in usable),
                 paid_s=sum(r['paid_s'] for r in usable),gate=value>=2 and improved>=5 and len(by_day)==10)
    write(HERE/args.output,dict(results,cpu=args.cpu,records=records))
    print(results)


if __name__=='__main__':
    main()
