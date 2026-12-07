"""Evaluate exact graph proposals as paid new incumbents for a strong ALNS restart."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter,process_time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/r) for r in ('round127','round122','round53')]
from actual_online import core,EPS,load_pinned_alns,new_exact,np,search_for_size
from full_screened import panel_for
from paid_hierarchy import construct

MODES=('alns_restart','one_level','cyclic_second')
OBSERVATIONS=(10.,45.)
BUDGET=2.
SEED=72677


def donors():
    settings=(('round121/actual01','pair',30),('round122/actual01','triple',24))
    for directory,label,count in settings:
        folder=ROOT/directory
        complete=core.read(folder/'complete.json')
        if (complete['status'],complete['endpoints'])!=('COMPLETE',count):
            raise ValueError('Complete original run archives are required')
        for path in sorted(folder.glob(f'*/{label}.json')):
            r=core.read(path)
            source='VRPPDL' if label=='pair' else r['source']
            if (r['mode'],r['first_seconds'],r['seed'],r['seconds'])!=(label,45.,72529,60.):
                raise ValueError('Wrong original search trajectory')
            for observe in OBSERVATIONS:
                past=[e for e in r['phase_one']['history'] if e['global_elapsed_s']<=observe]
                o=past[-1]
                state=dict(routes=tuple(map(tuple,o['routes'])),U=o['score']['net_benefit_U'],global_elapsed_s=0.)
                lengths=np.asarray([len(route) for route in state['routes']])
                recent=[e for e in past if e['global_elapsed_s']>=observe-2.]
                features=dict(age_s=observe-o['global_elapsed_s'],recent_acceptances=len(recent),
                              recent_gain_U=recent[-1]['score']['net_benefit_U']-recent[0]['score']['net_benefit_U'] if recent else 0.,
                              gain_since_start_U=state['U']-past[0]['score']['net_benefit_U'],routes=len(lengths),
                              mean_length=float(lengths.mean()),sd_length=float(lengths.std()),
                              max_length=int(lengths.max()),singleton_share=float(np.mean(lengths==1)))
                yield dict(source=source,case=r['case'],N=r['N'],stage=observe,seed=r['seed'],identity=r['identity'],
                    donor=path.relative_to(ROOT).as_posix(),state=state,features=features,acceptances=len(past))


def arm(task,state,mode,cfg):
    task.route.cache_clear()
    cut=new_exact()
    insert=core.JitOptions(task)
    with core.operation_scope(task):
        t=perf_counter()
        deadline=t+BUDGET
        incumbent=state
        graph=None
        if mode!='alns_restart':
            order,certificate,variants=construct(task,state['routes'],mode)
            built=perf_counter()
            graph=dict(graph_s=built-t,certificate_U=certificate,variants=variants,timely=False,selected=False)
            if built<deadline:
                exact=cut(task,order)
                elapsed=perf_counter()-t
                gain=exact['strict_U']-state['U']
                if gain+EPS<certificate:
                    raise ValueError('Fast strict global candidate below its graph certificate')
                graph.update(timely=elapsed<=BUDGET,strict_gain_U=gain,elapsed_s=elapsed,
                             candidate_routes=exact['routes'],original_error_U=exact['audit_error_U'])
                if graph['timely'] and gain>EPS:
                    graph['selected']=True
                    incumbent=dict(routes=exact['routes'],U=exact['strict_U'],global_elapsed_s=elapsed)
        with patch.object(core.staged.jit_alns,'search_scope',lambda _:core.operation_scope(task)):
            result=core.staged.alns_phase(task,incumbent['routes'],insert,cfg,deadline,t)
        trace=[dict(U=o['score']['net_benefit_U'],routes=o['routes'],global_elapsed_s=o['global_elapsed_s'])
               for o in result['history']]
        final=trace[-1] if trace else incumbent
        wall_s=perf_counter()-t
    if trace and (abs(trace[0]['U']-incumbent['U'])>EPS or not result['selected_incumbent_in_budget']):
        raise ValueError('ALNS restart did not begin at the exact currently accepted strict solution')
    return dict(best=final,graph=graph,graph_gain_U=incumbent['U']-state['U'],gain_U=final['U']-state['U'],
                alns_gain_U=final['U']-incumbent['U'],iterations=result.get('iterations',0),wall_s=wall_s,
                trace=trace,jit_route_calls=result.get('jit_route_requests',0))


def audit(task,state,result):
    checks=(state,*result['trace'],result['best'])
    error=0.
    previous=state
    for event in checks:
        observed=task.evaluate(tuple(map(tuple,event['routes'])),audit=True)
        error=max(error,abs(observed['net_benefit_U']-event['U']))
        if (not observed['independently_audited'] or error>EPS or event['U']<previous['U']-EPS
                or not previous['global_elapsed_s']<=event['global_elapsed_s']<=BUDGET):
            raise ValueError('Original task rejects a stored strict continuation result')
        previous=event
    return len(checks),error


def group(rows):
    mothers={}
    for case in sorted({r['case'] for r in rows}):
        local=[r for r in rows if r['case']==case]
        mothers[case]={m:fmean(r['arms'][m]['gain_U'] for r in local) for m in MODES}
        mothers[case]['oracle']=fmean(max(a['gain_U'] for a in r['arms'].values()) for r in local)
    means={k:fmean(v[k] for v in mothers.values()) for k in (*MODES,'oracle')}
    best=max(MODES,key=means.__getitem__)
    return dict(states=len(rows),mothers=len(mothers),means_U=means,deltas_U={m:means[m]-means[MODES[0]] for m in MODES[1:]},
                wins={m:sum(v[m]>v[MODES[0]]+EPS for v in mothers.values()) for m in MODES[1:]},
                best=best,oracle_U=means['oracle']-means[best],
                oracle_wins=sum(v['oracle']>v[best]+EPS for v in mothers.values()),
                direct_U={m:fmean(r['arms'][m]['graph_gain_U'] for r in rows) for m in MODES[1:]},
                late={m:sum(not r['arms'][m]['graph']['timely'] for r in rows) for m in MODES[1:]},
                graph_ms={m:1e3*fmean(r['arms'][m]['graph']['graph_s'] for r in rows) for m in MODES[1:]})


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.staged.SEED=SEED
    t,t_cpu=perf_counter(),process_time()
    records=list(donors())
    if len(records)!=36:
        raise ValueError('Expected exactly the 36 fixed, true-prefix states')
    if smoke:
        records=[next(r for r in records if r['source']==s) for s in ('VRPPDL','GH','XTW')]
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(seed=SEED,cpu=cpu,observations=OBSERVATIONS,arms=MODES,smoke=smoke))
    start_warm=perf_counter()
    load_pinned_alns()
    first=records[0]
    task,*_=panel_for(first['source']).task(first['case'],first['N'])
    with core.operation_scope(task):
        insert=core.JitOptions(task)
        insert(task,((2,),),1)
        order,_,_=construct(task,first['state']['routes'],'cyclic_second')
        new_exact()(task,order)
    arm(task,first['state'],'cyclic_second',search_for_size(first['N']))
    warm_s=perf_counter()-start_warm
    rows=[]
    for i,d in enumerate(records):
        panel=panel_for(d['source'])
        task,*_=panel.task(d['case'],d['N'])
        verifier,*_=panel.task(d['case'],d['N'])
        if task.identity()!=d['identity'] or verifier.identity()!=d['identity']:
            raise ValueError('Original staged episode identity changed')
        cfg=search_for_size(d['N'])
        order=np.random.default_rng([72679,i]).permutation(MODES).tolist()
        arms={}
        for mode in order:
            out=arm(task,d['state'],mode,cfg)
            out['audits'],out['max_error_U']=audit(verifier,d['state'],out)
            arms[mode]=out
        row=dict(d,arm_order=order,arms=arms)
        core.write(output/f"{d['source']}_{d['case']}_{int(d['stage'])}.json",row)
        rows.append(row)
        print(d['source'],d['case'],d['stage'],{m:round(o['gain_U'],4) for m,o in arms.items()},flush=True)
    stats={s:group([r for r in rows if r['source']==s]) for s in ('GH','XTW','VRPPDL')}
    stage={s:{str(t):group([r for r in rows if (r['source'],r['stage'])==(s,t)])
              for t in OBSERVATIONS if any(r['source']==s and r['stage']==t for r in rows)} for s in stats}
    gate=all(stats[s]['deltas_U']['cyclic_second']>EPS and stats[s]['wins']['cyclic_second']>=2 for s in ('GH','XTW'))
    learn=all(stats[s]['oracle_U']>=1. and stats[s]['oracle_wins']>=2 for s in ('GH','XTW'))
    core.write(output/'summary.json',dict(status='COMPLETE',parents=len(rows),endpoints=len(rows)*len(MODES),
        audits=sum(a['audits'] for r in rows for a in r['arms'].values()),gate=gate,learning_gate=learn,stats=stats,
        stage=stage,warm_s=warm_s,wall_s=perf_counter()-t,cpu_s=process_time()-t_cpu,cpu=cpu))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
