"""Summarize an existing inventory and exercise its data interface; no solving."""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports
configure_imports(('static_profit',))


def summary(folder, tag=''):
    folder=Path(folder);start=time.monotonic()
    rows=list(csv.DictReader((folder/'pairs.csv').open(encoding='utf-8')))
    completions=list(csv.DictReader((folder/'completions.csv').open(encoding='utf-8')))
    cases=('r101','r201','rc101','rc201')
    yes=lambda r,k:r[k]=='True'
    pure=[r for r in rows if yes(r,'reconstructed_pair')]
    eligible=[r for r in pure if yes(r,'same_vehicle_count') and not yes(r,'representation_collision')]
    no_shuffle=[r for r in eligible if not yes(r,'has_shuffled_provenance')]
    def desc(x):
        g=[abs(float(r['delta_U'])) for r in x]
        return dict(pairs=len(x),contexts=len({r['context'] for r in x}),
                    gap_U=dict(min=min(g),median=statistics.median(g),mean=statistics.mean(g),max=max(g)) if g else None)
    result=dict(all_nonzero=desc(rows),reconstructed_nonzero=desc(pure),eligible=desc(eligible),
        eligible_without_shuffled_provenance=desc(no_shuffle),
        eligible_near_observed_pool_best_1U=desc([r for r in eligible if yes(r,'within_1U_of_pool_best')]),
        genuine_symmetric_collision=desc([r for r in pure if yes(r,'representation_collision')]),
        eligible_U_prefers_longer_distance=sum(float(r['delta_U'])*float(r['distance_delta_km'])>1e-7 for r in eligible),
        per_case={c:dict(reconstructed=desc([r for r in pure if r['case']==c]),
                        eligible=desc([r for r in eligible if r['case']==c]),
                        nonshuffled=desc([r for r in no_shuffle if r['case']==c])) for c in cases},
        duplicate_context_completion_occurrences=sum(int(r['occurrences'])-1 for r in completions),
        eligible_mask20_pairs=sum(int(r['mask'])==20 for r in eligible))
    selected=[]
    for case in cases:
        for group in (no_shuffle,[r for r in rows if yes(r,'representation_collision')]):
            row=next((r for r in group if r['case']==case),None)
            if row and row not in selected:selected.append(row)
    contexts=json.loads((folder/'contexts.json').read_text(encoding='utf-8'))
    from profit_preference import canonical
    def unique_full_pairs(group):
        found=set()
        for r in group:
            ctx=contexts[int(r['context'])]
            a=canonical(ctx['candidates'][int(r['a'])]['routes'])
            b=canonical(ctx['candidates'][int(r['b'])]['routes'])
            found.add((ctx['case'],tuple(sorted((a,b)))))
        return len(found)
    result['unique_full_route_pairs_across_contexts']=dict(
        reconstructed=unique_full_pairs(pure),eligible=unique_full_pairs(eligible),
        eligible_nonshuffled=unique_full_pairs(no_shuffle),
        all_symmetric_collisions=unique_full_pairs([r for r in rows if yes(r,'representation_collision')]))
    examples=[];smoke=[]
    from experiment_scope import Scope,restricted_scope
    from profit_core import ProfitTask
    from profit_preference import pool_pair,pair_batch,preference_loss,target
    import numpy as np
    import jax
    import jax.numpy as jnp
    scope=Scope('preference-saved-pair-interface',frozenset((0,'train',c) for c in cases))
    tasks={}
    with restricted_scope(scope):
        for row in selected:
            ctx=contexts[int(row['context'])];a=ctx['candidates'][int(row['a'])];b=ctx['candidates'][int(row['b'])]
            examples.append(dict(pair=row,context=ctx['context'],case=ctx['case'],removed=ctx['removed'],
                partial_routes=ctx['partial_routes'],a=a,b=b))
            if yes(row,'representation_collision') or not yes(row,'same_vehicle_count'):continue
            case=ctx['case']
            if case not in tasks:tasks[case]=ProfitTask(case,fold=0,role='train',**ctx['condition'])
            pair=pool_pair(ctx,int(row['a']),int(row['b']))
            batch=pair_batch(tasks[case],ctx,pair['preferred'],pair['other'])
            reverse=pair_batch(tasks[case],ctx,pair['other'],pair['preferred'])
            for k in batch['inputs']:np.testing.assert_array_equal(batch['inputs'][k],reverse['inputs'][k])
            z=jnp.zeros((101,101),dtype=jnp.float32)
            value=preference_loss(z,batch['preferred_target'],batch['other_target'])
            grad=jax.grad(preference_loss)(z,batch['preferred_target'],batch['other_target'])
            assert np.isfinite(np.asarray(grad)).all() and float(jnp.linalg.norm(grad))>0
            assert abs(float(value)-np.log(2))<1e-6
            smoke.append(dict(context=ctx['context'],case=case,gap_U=pair['gap_U'],
                common_visible_input_equal=True,zero_logit_loss=float(value),gradient_norm=float(jnp.linalg.norm(grad))))
    result.update(interface_smoke=smoke,elapsed_s=time.monotonic()-start,training_updates=0,neural_model_forwards=0,search_calls=0)
    with (folder/('pair_analysis'+tag+'.json')).open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    with (folder/('actual_pair_examples'+tag+'.json')).open('x',encoding='utf-8') as f:json.dump(examples,f,indent=2)
    print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder');p.add_argument('--tag',default='');a=p.parse_args();summary(a.folder,a.tag)
