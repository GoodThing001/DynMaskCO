"""Collect exact second-layer preferences over competing first-layer matchings."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'round125'))
from hierarchical_matching import (EPS, bank, compose, core, cyclic_family, matching_pairs,
                                    new_exact, np, pack, price)

CONTROLS = ('first_certificate','bridge_proxy')


def candidates(graph):
    weights = graph[0]
    pairs, best, _ = matching_pairs(weights)
    original=tuple(sorted(pairs))
    alternative={}
    scratch=weights.copy()
    for i,j in original:
        scratch[i,j]=scratch[j,i]=0.
        found,val,_=matching_pairs(scratch)
        scratch[i,j],scratch[j,i]=weights[i,j],weights[j,i]
        signature=tuple(sorted(found))
        if signature!=original:
            alternative[signature]=val
    top=sorted(alternative,key=lambda p:(-alternative[p],p))[:4]
    return [(original,best),*((s,alternative[s]) for s in top)]


def first_assembly(families, graph, refs, pairs):
    gain,chosen,best,solo,_,_=graph
    flat=tuple(entry[0] for family in families for entry in family)
    single=refs+solo
    pieces={i:(flat[j],single[i],(i,)) for i,j in enumerate(best)}
    for i,j in pairs:
        a,b=chosen[i,j]
        del pieces[i]
        del pieces[j]
        pieces[min(i,j)]=(flat[a]+flat[b],single[i]+single[j]+gain[i,j],(i,j))
    records=[pieces[i] for i in sorted(pieces)]
    blocks=tuple(x[0] for x in records)
    values=np.asarray([x[1] for x in records])
    members=tuple(x[2] for x in records)
    return blocks,values,members


def remaining_features(weights, members):
    group=np.empty(len(weights),dtype=np.int32)
    for i, nodes in enumerate(members):
        for j in nodes:
            group[j]=i
    merged=np.asarray([len(x)>1 for x in members])
    i,j=np.where(weights>EPS)
    a,b=group[i],group[j]
    active=(a!=b)&(merged[a]|merged[b])
    a,b,value=a[active],b[active],weights[i[active],j[active]]
    residual=np.zeros((len(members),len(members)))
    np.maximum.at(residual,(np.minimum(a,b),np.maximum(a,b)),value)
    r,s=np.where(residual>EPS)
    vi=residual[r,s]
    two=[]
    used=set()
    for index in np.argsort(-vi,kind='stable'):
        x,y=int(r[index]),int(s[index])
        if x not in used and y not in used:
            used.update((x,y))
            two.append(float(vi[index]))
            if len(two)==2:
                break
    return dict(residual_sum_U=float(vi.sum()),residual_edge_count=len(vi),
                residual_max_U=float(vi.max(initial=0.)),two_disjoint_residual_U=sum(two))


def measure(donor,index):
    task,_,_=donor['panel'].task(donor['case'],donor['size'])
    state=donor['state']
    routes=tuple(map(tuple,state['routes']))
    parent=task.evaluate(routes,audit=True)
    if (task.identity()!=donor['identity'] or not parent['independently_audited']
            or abs(parent['net_benefit_U']-state['U'])>EPS):
        raise ValueError('Existing donor strict value differs')
    with core.operation_scope(task):
        t=perf_counter()
        args=pack(task,routes)
        families=tuple(cyclic_family(r) for r in routes)
        graph=price(args,families,'economic_screen')
        first_s=perf_counter()-t
        t=perf_counter()
        pool=candidates(graph)
        generate_s=perf_counter()-t
        exact=new_exact()
        result={}
        for i in np.random.default_rng([72651,index]).permutation(len(pool)):
            i=int(i)
            pairs,certificate=pool[i]
            t=perf_counter()
            blocks,refs,members=first_assembly(families,graph,args[-1],pairs)
            first_certificate=float(refs.sum())-state['U']
            if abs(first_certificate-float((args[-1]+graph[3]).sum())+state['U']-certificate)>EPS:
                raise ValueError('Alternative first matching is not an exact disjoint composition')
            features=remaining_features(graph[0],members)
            lengths=np.asarray([len(x) for x in blocks])
            features.update(first_certificate_U=first_certificate,first_certificate_loss_U=pool[0][1]-certificate,
                first_pairs=len(pairs),blocks=len(blocks),max_length=int(lengths.max()),
                mean_length=float(lengths.mean()),sd_length=float(lengths.std()),
                first_weight_U=certificate,original_routes=len(routes))
            feature_s=perf_counter()-t
            t=perf_counter()
            second_families=tuple(cyclic_family(r) for r in blocks)
            second=price((*args[:-1],refs),second_families,'economic_screen')
            final,values,second_pairs=compose(second_families,second,refs)
            second_s=perf_counter()-t
            second_certificate=float(values.sum())-state['U']
            order=tuple(c for block in final for c in block)
            task.route.cache_clear()
            t=perf_counter()
            evaluated=exact(task,order)
            strict=evaluated['strict_U']-state['U']
            if strict+EPS<second_certificate or second_certificate+EPS<first_certificate:
                raise ValueError('Strict global candidate does not preserve the two-stage certificate')
            result[i]=dict(index=i,first_pairs=pairs,features=features,feature_s=feature_s,
                           second_s=second_s,split_s=perf_counter()-t,second_pairs=second_pairs,
                           certificate_U=second_certificate,gain_U=strict,order=order,routes=evaluated['routes'],
                           audit_error_U=evaluated['audit_error_U'])
    actions=[result[i] for i in range(len(result))]
    proxy=max(actions,key=lambda a:a['features']['first_certificate_U']+a['features']['two_disjoint_residual_U'])
    cert_choice=max(actions,key=lambda a:a['certificate_U'])
    oracle=max(actions,key=lambda a:a['gain_U'])
    selected={k:v['index'] for k,v in (('bridge_proxy',proxy),('two_level_certificate',cert_choice),('oracle',oracle))}
    return dict(case=donor['case'],seed=donor['seed'],source=donor['source'],bank=donor['bank'],N=donor['size'],
                donor=donor['donor'],first_s=first_s,generate_s=generate_s,actions=actions,selection=selected,
                gains=dict(first_certificate=actions[0]['gain_U'],bridge_proxy=proxy['gain_U'],
                           two_level_certificate=cert_choice['gain_U'],oracle=oracle['gain_U']),
                audits=1+len(actions))


def summarize(rows):
    report={}
    for phase in ('switch','terminal'):
        report[phase]={}
        for source in ('GH','XTW','VRPPDL'):
            g=[r for r in rows if (r['bank'],r['source'])==(phase,source)]
            if not g:
                continue
            by_mother={}
            for mother in sorted({r['case'] for r in g}):
                m=[r for r in g if r['case']==mother]
                by_mother[mother]={k:fmean(r['gains'][k] for r in m) for k in m[0]['gains']}
            means={k:fmean(m[k] for m in by_mother.values()) for k in g[0]['gains']}
            strongest=max(CONTROLS,key=means.__getitem__)
            report[phase][source]=dict(states=len(g),means_U=means,by_mother=by_mother,strongest=strongest,
               headroom_U=means['oracle']-means[strongest],
               oracle_mothers=sum(x['oracle']>x[strongest]+EPS for x in by_mother.values()),
               average_actions=fmean(len(r['actions']) for r in g),
               first_ms=1e3*fmean(r['first_s']+r['generate_s'] for r in g),
               features_ms=1e3*fmean(sum(a['feature_s'] for a in r['actions']) for r in g),
               all_second_ms=1e3*fmean(sum(a['second_s'] for a in r['actions']) for r in g),
               best_second_ms=1e3*fmean(r['actions'][0]['second_s'] for r in g))
    return report


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t,t_cpu=perf_counter(),process_time()
    donors=list(bank())
    if smoke:
        donors=[next(d for d in donors if d['source']==s) for s in ('GH','XTW','VRPPDL')]
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(cpu=cpu,smoke=smoke,parents=[d['donor'] for d in donors]))
    t_warm=perf_counter()
    measure(donors[0],0)
    warm_s=perf_counter()-t_warm
    rows=[]
    for i,d in enumerate(donors):
        r=measure(d,i)
        core.write(output/f"{r['bank']}_{r['source']}_{r['case']}_{r['seed']}.json",r)
        rows.append(r)
        print(r['bank'],r['source'],r['case'],r['seed'],len(r['actions']),
              {k:round(x,5) for k,x in r['gains'].items()},flush=True)
    report=summarize(rows)
    gate=all(s in report['terminal'] and report['terminal'][s]['headroom_U']>=1.
             and report['terminal'][s]['oracle_mothers']>=2 for s in ('GH','XTW'))
    core.write(output/'summary.json',dict(status='COMPLETE',parents=len(rows),gate=gate,stats=report,
        endpoints=sum(len(r['actions']) for r in rows),audits=sum(r['audits'] for r in rows),
        wall_s=perf_counter()-t,cpu_s=process_time()-t_cpu,warm_s=warm_s,cpu=cpu))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
