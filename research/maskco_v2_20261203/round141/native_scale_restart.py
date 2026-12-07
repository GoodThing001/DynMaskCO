"""Evaluate paid early graph moves on the original 100-customer delivery days."""

import argparse
from pathlib import Path
import sys
from time import perf_counter,process_time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/r) for r in ('round138','data')]
from admission_dev import FreightDevTask,development_entries
from early_restart import EPS,MODES,OBSERVATIONS,SEED,arm,audit,construct,core,group,load_pinned_alns,new_exact,np,search_for_size


def donors():
    archive=ROOT/'round15/batch_return01/matched90'
    audit_receipt=core.read(ROOT/'round15/local_audit01.json')
    if (audit_receipt['status'],audit_receipt['local_original_source_final_audits'])!=('PASS',90):
        raise ValueError('Final archived old 100-customer matrix did not pass its source audit')
    for case,entry in sorted(development_entries().items()):
        file=archive / f'{case}_72319' / 'alns60.json'
        row=core.read(file)
        if (row['case'],row['seed'],row['matched_seconds'])!=(case,72319,60):
            raise ValueError('Wrong archived seed or case')
        for stage in OBSERVATIONS:
            o=[e for e in row['phase_one']['history'] if e['global_elapsed_s']<=stage][-1]
            state=dict(routes=tuple(map(tuple,o['routes'])),U=o['score']['net_benefit_U'],global_elapsed_s=0.)
            yield dict(case=case,country=entry['country'],stage=stage,state=state,age_s=stage-o['global_elapsed_s'],
                       donor=file.relative_to(ROOT).as_posix(),original_initial=row['initial_routes'])


def run(output,cpu,smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.staged.SEED=SEED
    t,t_cpu=perf_counter(),process_time()
    records=list(donors())
    if smoke:
        records=[next(r for r in records if r['country']==s) for s in ('BE','NL')]
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(cpu=cpu,smoke=smoke,seed=SEED,arms=MODES,parents=len(records)))
    warm_t=perf_counter()
    load_pinned_alns()
    first=records[0]
    task=FreightDevTask(first['case'])
    cfg=search_for_size(100)
    with core.operation_scope(task):
        core.JitOptions(task)(task,((2,),),1)
        order,_,_=construct(task,first['state']['routes'],'cyclic_second')
        new_exact()(task,order)
    arm(task,first['state'],'cyclic_second',cfg)
    warm_s=perf_counter()-warm_t
    rows=[]
    for i,d in enumerate(records):
        task,verifier=FreightDevTask(d['case']),FreightDevTask(d['case'])
        with core.operation_scope(task):
            if tuple(map(tuple,d['original_initial']))!=tuple(map(tuple,task.initial())):
                raise ValueError('Original eligible 100-customer initial solution changed')
        order=np.random.default_rng([72689,i]).permutation(MODES).tolist()
        arms={}
        for mode in order:
            result=arm(task,d['state'],mode,cfg)
            result['audits'],result['max_error_U']=audit(verifier,d['state'],result)
            arms[mode]=result
        row=dict(d,arm_order=order,arms=arms)
        core.write(output/f"{d['case']}_{int(d['stage'])}.json",row)
        rows.append(row)
        print(d['case'],d['stage'],{m:round(o['gain_U'],4) for m,o in arms.items()},flush=True)
    countries={c:group([r for r in rows if r['country']==c]) for c in ('BE','NL')}
    all_days=group(rows)
    control='cyclic_second'
    gate=(all(c['deltas_U'][control]>EPS for c in countries.values()) and all_days['deltas_U'][control]>=1.
          and all_days['wins'][control]>=5)
    core.write(output/'summary.json',dict(status='COMPLETE',gate=gate,parents=len(rows),endpoints=len(rows)*3,
        audits=sum(a['audits'] for r in rows for a in r['arms'].values()),cpu=cpu,warm_s=warm_s,
        wall_s=perf_counter()-t,cpu_s=process_time()-t_cpu,by_country=countries,total=all_days))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--cpu',type=int,default=7)
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
