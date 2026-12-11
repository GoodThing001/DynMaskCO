"""Compare paid joint and strict economic repairs on identical masked fleets."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, permutations, product
from pathlib import Path
from random import Random
from statistics import fmean
from time import perf_counter
from unittest.mock import patch
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'round142'), str(HERE.parent/'data')]
from runner import fleet, read, within, write

N = 6
TOTAL = 2.
REPAIR = .35
SEED = 72962
ARMS = ('economic', 'joint')
EPS = 1e-6


def context(task, parent):
    distance = task.ins['distance']
    eligible = [i for i, route in enumerate(parent) if len(route) >= 3]
    _, i, j, a, b = min((distance[u][v], i, j, a, b) for i, j in combinations(eligible, 2)
                       for a, u in enumerate(parent[i]) for b, v in enumerate(parent[j]))
    cuts = tuple(min(position, len(parent[k])-2) for k, position in ((i,a),(j,b)))
    stripped = tuple(parent[k][:c]+parent[k][c+2:] for k,c in zip((i,j),cuts))
    missing = tuple(node for k,c in zip((i,j),cuts) for node in parent[k][c:c+2])
    return (i,j), cuts, stripped, missing


def insertions(task, routes, customer):
    candidates = []
    for k, route in enumerate(routes):
        value = task.route(route).net_benefit
        for slot in range(len(route)+1):
            candidate = (*route[:slot], customer, *route[slot:])
            checked = task.route(candidate)
            if checked.feasible:
                candidates.append((checked.net_benefit-value, k, slot, candidate))
    return sorted(candidates, key=lambda p: (-p[0], p[1], p[2]))


def regret(task, skeleton, missing, deadline):
    routes = list(skeleton)
    pending = set(missing)
    while pending and perf_counter() < deadline:
        choices = []
        for node in sorted(pending):
            options = insertions(task, routes, node)
            if options:
                best = options[0]
                gain = best[0]-options[1][0] if len(options)>1 else float('inf')
                choices.append((gain, best[0], -node, best))
        if not choices:
            return None
        _, _, neg_node, (_, k, _, candidate) = max(choices)
        routes[k] = candidate
        pending.remove(-neg_node)
    return tuple(routes) if not pending else None


def sequential(task, skeleton, missing, deadline):
    first = []
    for customer in missing:
        for gain,k,s,route in insertions(task,skeleton,customer):
            first.append((-gain,customer,k,s,route))
    for _,customer,k,_,route in sorted(first):
        if perf_counter() >= deadline:
            break
        branch = list(skeleton)
        branch[k] = route
        result = regret(task,branch,[node for node in missing if node!=customer],deadline)
        if result is not None:
            yield result


def joint(task, skeleton, missing, cuts, deadline):
    nodes, distance = task.ins['nodes'], task.ins['distance']
    rate, price, cold = task.model.rate, task.model.price, task.model.cold

    def approximate(route):
        span = loss = km = 0.
        prior = 0
        for node in route:
            leg = distance[prior][node]
            km += leg
            span += leg + nodes[node][6]
            loss += nodes[node][3] * price * rate * span
            prior = node
        back = distance[prior][0]
        return loss + km + back + cold*(span+back)

    choices = []
    for order, split in product(permutations(missing), range(len(missing)+1)):
        if perf_counter() >= deadline:
            break
        parts = order[:split], order[split:]
        routes = tuple((*route[:cut], *part, *route[cut:]) for route,cut,part in zip(skeleton,cuts,parts))
        if all(sum(nodes[n][3] for n in route) <= 20000 + EPS for route in routes):
            choices.append((sum(map(approximate,routes)),routes))
    for _,routes in sorted(choices):
        yield routes


def paid(task, parent, mask, mode):
    from v2_arms import core, search_for_size

    task.route.cache_clear()
    configured = search_for_size(100)
    insertion = core.JitOptions(task)
    core.staged.SEED = SEED
    inds,cuts,skeleton,missing = mask
    t = perf_counter()
    end, cutoff = t + TOTAL, t + REPAIR
    start = dict(routes=parent['routes'], U=parent['U'], elapsed_s=0.)
    best = start
    candidates, seen = [], set()
    initial = regret(task,skeleton,missing,cutoff)
    from itertools import chain
    proposals = sequential(task,skeleton,missing,cutoff) if mode=='economic' else joint(task,skeleton,missing,cuts,cutoff)
    for repair in chain((initial,),proposals):
        if perf_counter()>=cutoff:
            break
        if repair is None or repair in seen:
            continue
        seen.add(repair)
        routes = list(parent['routes'])
        for i,repaired in zip(inds,repair):
            routes[i]=repaired
        feasible = all(task.route(route).feasible for route in repair)
        value = task.evaluate(routes,audit=True)['net_benefit_U'] if feasible else None
        elapsed = perf_counter()-t
        candidates.append(dict(routes=routes,U=value,elapsed_s=elapsed))
        if elapsed<=REPAIR and value is not None and value > best['U'] + EPS:
            best = candidates[-1]
        if len(candidates)==N:
            break
    handoff = best
    charged = perf_counter()-t
    with patch.object(core.staged.jit_alns,'search_scope',lambda _:core.operation_scope(task)):
        phase = core.staged.alns_phase(task,best['routes'],insertion,configured,end,t)
    trace = [dict(routes=e['routes'],U=e['score']['net_benefit_U'],elapsed_s=e['global_elapsed_s']) for e in phase['history']]
    if not trace or not phase['selected_incumbent_in_budget']:
        raise ValueError('ALNS continuation did not produce a valid paid trajectory')
    within(trace[0]['U'],handoff['U'],'Continuation initial objective differs')
    if fleet(trace[0]['routes']) != fleet(handoff['routes']):
        raise ValueError('Continuation did not inherit the selected repair')
    return dict(candidates=candidates,handoff=handoff,trace=trace,endpoint=trace[-1],
                repair_s=charged,wall_s=perf_counter()-t,iterations=phase['iterations'])


def work(output, cpu):
    os.sched_setaffinity(0,{cpu})
    from admission_dev import FreightDevTask
    from v2_arms import core,load_pinned_alns

    load_pinned_alns()
    jobs = [row for row in read(output/'plan.json')['rows'] if row['cpu']==cpu]
    warm = FreightDevTask(jobs[0]['case'])
    core.JitOptions(warm)(warm,((2,),),1)
    for row in jobs:
        task = FreightDevTask(row['case'])
        row['routes']=fleet(row['routes'])
        within(task.evaluate(row['routes'],audit=True)['net_benefit_U'],row['U'],'Archived parent differs')
        mask = context(task,row['routes'])
        row['mask'] = mask
        row['arms'] = {name: paid(task,row,mask,name) for name in row['arm_order']}
        write(output/'blocks'/f"{row['key']}.json",row)
        print(row['key'], {n:len(a['candidates']) for n,a in row['arms'].items()},flush=True)


def audit(output, receipt):
    from admission_dev import FreightDevTask

    plan = read(output/'plan.json')
    if len(list((output/'blocks').glob('*.json'))) != len(plan['rows']):
        raise ValueError('The registered parent panel is incomplete')
    rows, count, routes_count = [], 0, 0
    for frozen in plan['rows']:
        row=read(output/'blocks'/f"{frozen['key']}.json")
        if any(row[k]!=v for k,v in frozen.items()):
            raise ValueError('Saved parent differs from the original plan')
        task=FreightDevTask(row['case'])
        parent=fleet(row['routes'])
        inds, cuts, skeleton, missing = context(task,parent)
        if row['mask'] != [list(inds),list(cuts),[list(r) for r in skeleton],list(missing)]:
            raise ValueError('Different mask or residual routes')
        within(task.evaluate(parent,audit=True)['net_benefit_U'],row['U'],'Independent parent check differs')
        outcomes={}
        for name,a in row['arms'].items():
            options=a['candidates']
            if len({fleet(e['routes']) for e in options})!=len(options) or len(options)>N:
                raise ValueError('Invalid distinct candidate count')
            verified=[]
            for item in options:
                full=fleet(item['routes'])
                if any(full[k]!=r for k,r in enumerate(parent) if k not in inds) or any(
                    tuple(n for n in full[k] if n not in missing)!=rest for k,rest in zip(inds,skeleton)
                ):
                    raise ValueError('Candidate changed the registered mask or skeleton')
                if item['U'] is None:
                    if all(task.route(r).feasible for r in full):
                        raise ValueError('A recorded rejection is feasible')
                    continue
                within(task.evaluate(full,audit=True)['net_benefit_U'],item['U'],'Candidate economic value differs')
                count+=1; routes_count+=len(full)
                if item['elapsed_s']<=REPAIR:
                    verified.append(item['U'])
            within(a['handoff']['U'],max([row['U'],*verified]),'Handoff does not attain the best timely repair')
            prev_u,prev_s=a['handoff']['U'],a['handoff']['elapsed_s']
            for event in a['trace']:
                if not prev_s<=event['elapsed_s']<=TOTAL or event['U']+EPS<prev_u:
                    raise ValueError('Invalid continuation time or accepted objective')
                within(task.evaluate(event['routes'],audit=True)['net_benefit_U'],event['U'],'Continuation replay differs')
                count+=1; routes_count+=len(event['routes'])
                prev_u,prev_s=event['U'],event['elapsed_s']
            outcomes[name]=dict(end_U=a['endpoint']['U'],handoff_U=a['handoff']['U'], count=len(options),
                                timely_count=sum(e['elapsed_s']<=REPAIR for e in options),
                                feasible_count=sum(e['U'] is not None for e in options),repair_s=a['repair_s'])
        rows.append(dict(key=row['key'], case=row['case'],country=row['country'],cutoff_s=row['cutoff_s'],arms=outcomes))
    matched=[r for r in rows if all(a['timely_count']==N for a in r['arms'].values())]
    days={}
    for case in sorted({r['case'] for r in matched}):
        day=[r for r in matched if r['case']==case]
        days[case]=dict(country=day[0]['country'],parents=len(day),
                        endpoint_delta_U=fmean(r['arms']['joint']['end_U']-r['arms']['economic']['end_U'] for r in day),
                        repair_delta_U=fmean(r['arms']['joint']['handoff_U']-r['arms']['economic']['handoff_U'] for r in day))
    average=fmean(r['endpoint_delta_U'] for r in days.values()) if days else None
    country={c:fmean(x['endpoint_delta_U'] for x in days.values() if x['country']==c)
             for c in sorted({x['country'] for x in days.values()})}
    wins=sum(x['endpoint_delta_U']>EPS for x in days.values())
    gate=len(matched)==60 and average>=1 and wins>=6 and min(country.values())>EPS
    write(receipt,dict(status='PASS',smoke=plan['smoke'],parents=len(rows),endpoints=2*len(rows),
                       matched_six=len(matched),strict_states=count,strict_routes=routes_count,
                       average_delta_U=average,country_delta_U=country,wins=wins,gate=gate,by_day=days,records=rows))


def run(output, cpus, smoke):
    parents=read(HERE/'parents.json')
    if smoke:
        parents=[next(row for row in parents if row['country']==c) for c in ('BE','NL')]
    for index,row in enumerate(parents):
        row['cpu']=cpus[index%len(cpus)]
        row['arm_order']=Random(72963+index).sample(ARMS,len(ARMS))
    output.mkdir(exist_ok=False)
    (output/'blocks').mkdir()
    write(output/'plan.json',dict(smoke=smoke,rows=parents,seconds=TOTAL,candidate_limit=N))

    def launch(cpu):
        with (output/f'cpu{cpu}.log').open('x',encoding='utf-8') as log:
            result=subprocess.run(['taskset','-c',str(cpu),sys.executable,'-B',__file__,'--output',str(output),'--worker',str(cpu)],stdout=log,stderr=subprocess.STDOUT)
        (output/f'cpu{cpu}.exit').write_text(str(result.returncode),encoding='ascii')
        return result.returncode

    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        exits=list(pool.map(launch,cpus))
    if any(exits):
        raise ValueError('A paired lane failed')
    subprocess.run(['taskset','-c',str(cpus[0]),sys.executable,'-B',__file__,'--output',str(output),
                    '--audit',str(output/'summary.json')],check=True)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--cpus',nargs='+',type=int)
    p.add_argument('--worker',type=int)
    p.add_argument('--audit',type=Path)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    if a.worker is not None: work(a.output,a.worker)
    elif a.audit is not None: audit(a.output,a.audit)
    else: run(a.output,a.cpus,a.smoke)
