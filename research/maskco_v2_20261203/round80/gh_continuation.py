"""Add paid GH200/500 action continuations to the locked geometry-held-out label bank."""

import argparse
from pathlib import Path
import shutil
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / p) for p in ('round76','round79')]
from gh_sizes import create, enrollment, SIZES
from restart_labels import (ARMS, BUDGET, EPS, SEED, core, graph_features, load_pinned_alns,
                            new_exact, np, proposals, read, run_branch, search_for_size,
                            stage, summarize, write)

INITIAL_ALNS=4.
PAIR_BUDGET=2.
ANCHORS=(.3,2.)


def collect(output, admission, cpu):
    core.psutil.Process().cpu_affinity([cpu])
    core.staged.SEED=SEED
    load_pinned_alns()
    cases=enrollment()
    approved=read(admission/'summary.json')
    if any(approved['admitted'][str(n)]!=len(cases) for n in SIZES):
        raise ValueError('All five GH mothers need original independent approval')
    started=perf_counter()
    configurations={n:search_for_size(n) for n in SIZES}
    rows,warmed=[],set()
    for case in cases:
        for n in SIZES:
            task=create(case,n)
            original=read(admission/f'{task.ins["name"]}.json')
            if original['identity']!=task.identity():
                raise ValueError('Size projection identity differs')
            routes=tuple(map(tuple,original['initial']))
            insertion=core.JitOptions(task)
            with core.operation_scope(task):
                if n not in warmed:
                    insertion(task,((2,),),1)
                    graph_features(task,routes,n,dict(duration=.3,gain_U=0.,acceptance_count=0))
                    next(proposals(task,routes,'tail_economic'),None)
                    warmed.add(n)
                t=perf_counter()
                with patch.object(core.staged.jit_alns,'search_scope',lambda _:core.operation_scope(task)):
                    prefix=core.staged.alns_phase(task,routes,insertion,configurations[n],t+INITIAL_ALNS,t)
                if not prefix['history'] or not prefix['selected_incumbent_in_budget'] or prefix['failure']:
                    raise ValueError('No independently accepted ALNS start')
                event=prefix['history'][-1]
                start_parent=dict(U=event['score']['net_benefit_U'],routes=tuple(map(tuple,event['routes'])),global_elapsed_s=0.)
                task.route.cache_clear()
                exact=new_exact()
                _, pair=stage(task,start_parent,exact,perf_counter(),PAIR_BUDGET,proposals)
            source_path=output/f'{task.ins["name"]}_prefix.json'
            write(source_path,dict(initial=routes,initial_U=original['initial_audit']['net_benefit_U'],ALNS=prefix,pair=pair))
            for limit in ANCHORS:
                eligible=[x for x in pair['history'] if x['global_elapsed_s']<=limit]
                parent=dict(eligible[-1] if eligible else start_parent)
                parent['global_elapsed_s']=0.
                previous=dict(duration=limit,gain_U=parent['U']-start_parent['U'],acceptance_count=len(eligible))
                proof=task.evaluate(parent['routes'],audit=True)
                if not proof['independently_audited'] or abs(proof['net_benefit_U']-parent['U'])>EPS:
                    raise ValueError('Chosen paid history parent differs under strict audit')
                task.route.cache_clear()
                features,feature_s=graph_features(task,parent['routes'],n,previous)
                order=np.random.default_rng([72411,len(rows)]).permutation(ARMS).tolist()
                result={m:run_branch(task,parent,core.operation_scope,m,configurations[n]) for m in order}
                allow=max(0.,BUDGET-feature_s)
                charged={m:max([0.,*(i['U']-parent['U'] for i in r['history'] if i['global_elapsed_s']<=allow)])
                         for m,r in result.items()}
                parent_id=f'{task.ins["name"]}_after_pair{round(10*limit):02}'
                row=dict(parent_id=parent_id,case=case,N=n,geometry=task.identity()['mother_geometry'],
                         source='GH',parent=parent,features=features,feature_s=feature_s,arm_order=order,
                         branches=result,charged_s=allow,charged_U=charged,budget_s=BUDGET,
                         source_prefix=source_path.name)
                write(output/f'{parent_id}.json',row)
                rows.append(row)
    return rows,perf_counter()-started


def run(admission, archive, output, cpu):
    output.mkdir(parents=True,exist_ok=False)
    prior=read(archive/'summary.json')
    if prior['status']!='COMPLETE' or prior['parents']!=96:
        raise ValueError('Completed base matched continuation bank missing')
    gh=output/'gh'
    gh.mkdir()
    additions,wall_s=collect(gh,admission,cpu)
    merged=output/'combined'
    merged.mkdir()
    rows=[]
    for home in (archive,gh):
        for file in sorted(home.glob('*.json')):
            if file.name=='summary.json' or file.name.endswith('_prefix.json'):
                continue
            rows.append(read(file))
            shutil.copyfile(file,merged/file.name)
    if len(rows)!=116 or len({r['parent_id'] for r in rows})!=116:
        raise ValueError('Expected 116 unique post-tail parent records')
    summary=dict(status='COMPLETE',parents=len(rows),new_parents=len(additions),cpu=cpu,wall_s=wall_s,
                 endpoints=len(additions)*len(ARMS),
                 added_strict_audits=len(additions)+sum(len(a['history']) for r in additions for a in r['branches'].values()),
                 new_scale=summarize(additions),**summarize(rows))
    write(merged/'summary.json',summary)
    print(summary,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--admission',type=Path,default=V2/'round79/admission01')
    parser.add_argument('--archive',type=Path,default=V2/'round76/labels01')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=1)
    args=parser.parse_args()
    run(args.admission,args.archive,args.output,args.cpu)
