"""Bounded, no-training, fold0 TRAIN-only mechanism execution."""
import argparse
import importlib.metadata as md
import json
import os
from pathlib import Path
import time
from crossfold import Resources,dump
from profit_core import EXTENSION_ROOT as E,digest,verify_research_freeze,partial_batch
from alns_guided_mechanism import train_task,alns_run,base_run,PairedHeatmap,count_singletons
from timed_search import single_cpu_guard


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--group',choices=['cpu','r','rc'],required=True)
    p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    planpath=E/'configs/static_delivery/alns_mechanism_prereg_v1.json'
    if planpath.with_name('alns_mechanism_prereg_v2.json').exists():planpath=planpath.with_name('alns_mechanism_prereg_v2.json')
    assert digest(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    plan=json.loads(planpath.read_text(encoding='utf-8'))
    affinity=single_cpu_guard();args.out.mkdir(parents=True,exist_ok=False)
    model=None;loading={}
    with Resources() as resources:
        try:
            dump(args.out/'identity.json',dict(plan_sha256=digest(planpath),group=args.group,affinity=affinity,
                freeze=verify_research_freeze(),role='train',fold=0,formal_experiment=False,
                cpu_model=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t'),
                versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
                native={f.name:digest(f) for f in Path(__file__).parent.glob('*.py')}))
            if args.group!='cpu':
                import jax
                jax.config.update('jax_default_matmul_precision','highest')
                from profit_neural import load_checkpoint,CompiledPredictor,predict
                checkpoint=Path(plan['checkpoint']['path'])
                for name,h in plan['checkpoint']['sha256'].items():assert digest(checkpoint/name)==h
                start=time.perf_counter();trainer,record=load_checkpoint(checkpoint)
                assert trainer.steps==1440 and record['model']['variant']=='maskco_base'
                assert all(t['role']=='train' and t['fold']==0 for t in record['metadata']['training_tasks'])
                assert record['research_lock_sha256']==verify_research_freeze()['sha256']
                model=CompiledPredictor(trainer.model);model.state=jax.block_until_ready(model.state)
                loading['checkpoint_loading_s']=time.perf_counter()-start
                warm=train_task(plan['warmup_case']);batch,_=partial_batch(warm,warm.initial(),tuple(range(1,11)),'maskco_base')
                start=time.perf_counter();logits=predict(model,batch);loading['train_only_jit_s']=time.perf_counter()-start
                import numpy as np
                np.testing.assert_allclose(logits,predict(trainer.model,batch),rtol=3e-4,atol=3e-4)
                loading.update(checkpoint=plan['checkpoint'],warmup_task=warm.identity(),devices=[str(d) for d in jax.devices()],backend=jax.default_backend())
                # End-to-end compatibility smoke, train only, never ranked.
                functional=[]
                import profit_search as search
                for shuffled in (False,True):
                    current=train_task(plan['groups'][args.group][0]);before=current.initial();removed=tuple(range(1,11));stats={}
                    heat=PairedHeatmap(model,shuffled,1000).heatmap(current,before,removed,'maskco_base',0)
                    with count_singletons():routes=search.repair(current,search.remove_customers(before,removed),removed,
                        heatmap=heat,topk=8,regret=True,implementation='vectorized',fallback=False,stats=stats)
                    assert stats['exact_positions']==440 and stats['singleton_checks']==55
                    functional.append(dict(shuffled=shuffled,counts=stats,score=current.evaluate(routes,audit=True)))
                loading['functional_train_only_compatibility']=functional
                dump(args.out/'loading.json',loading)
            for spec in plan['runs']:
                if spec['group']!=args.group:continue
                case,seed,arm,regime=(spec[k] for k in ('case','seed','arm','regime'))
                start=time.perf_counter();task=train_task(case);instance_loading=time.perf_counter()-start
                seconds=plan['fixed_cap_s'] if regime=='fixed' else 60
                iterations=plan['fixed_iterations'] if regime=='fixed' else 1000000
                provider=None
                if arm in ('trained_alns','shuffled_alns'):provider=PairedHeatmap(model,arm=='shuffled_alns',seed)
                elif arm=='base_maskco':
                    from diagnostics import Provider
                    provider=Provider('trained_top8',model,model)
                result=(base_run(task,provider,seconds=seconds,iterations=iterations,seed=seed,regime=regime) if arm=='base_maskco'
                    else alns_run(task,arm,provider=provider,seconds=seconds,iterations=iterations,seed=seed,regime=regime))
                result.update(case=case,problem_loading_s=instance_loading,instance_cache_policy='fresh ProfitTask per arm and regime; no shared oracle cache')
                name=f'{case}_{seed}_{regime}_{arm}.json';dump(args.out/name,result)
                print(json.dumps(dict(case=case,seed=seed,arm=arm,regime=regime,status=result['status'],iterations=result['iterations'],final=result['final'])),flush=True)
            if args.group!='cpu':
                # Same-partial-state probes are specified BEFORE execution and never
                # fed back into any primary search. Not additional solver arms.
                import profit_search as search
                for case in plan['groups'][args.group]:
                    for seed in plan['seeds']:
                        fixed=json.loads((args.out/f'{case}_{seed}_fixed_trained_alns.json').read_text())
                        probes=[]
                        for event in fixed['trace'][:plan['probe_prefix_iterations']]:
                            partial=event['partial_routes'];removed=event['removed'];index=event['iteration']-1
                            pair=[]
                            for shuffled in (False,True):
                                task=train_task(case);provider=PairedHeatmap(model,shuffled,seed);stats={}
                                started=time.perf_counter();heat=provider.heatmap(task,event['before_routes'],removed,'maskco_base',index)
                                with count_singletons():routes=search.repair(task,partial,removed,heatmap=heat,topk=8,regret=True,
                                    implementation='vectorized',fallback=False,stats=stats)
                                score=task.evaluate(routes,audit=True)
                                pair.append(dict(shuffled=shuffled,routes=routes,score=score,operator_counts=stats,elapsed_s=time.perf_counter()-started))
                            probes.append(dict(iteration=index+1,partial_routes=partial,removed=removed,pair=pair))
                        dump(args.out/f'{case}_{seed}_same_state_probes.json',dict(case=case,seed=seed,role='train',fold=0,
                            formal_experiment=False,origin='predeclared first8 trained fixed-work trace states, no outcome filtering',probes=probes))
                dump(args.out/'allocator_memory.json',jax.devices()[0].memory_stats())
            dump(args.out/'completion.json',dict(status='COMPLETE_ATTEMPTS_RETAIN_FAILURES',freeze=verify_research_freeze()))
        except Exception as exc:
            dump(args.out/'failure.json',dict(error=type(exc).__name__+': '+str(exc)));raise
        finally:dump(args.out/'resources.json',resources.report())


if __name__=='__main__':main()
