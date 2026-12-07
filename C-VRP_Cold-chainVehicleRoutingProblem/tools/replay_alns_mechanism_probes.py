"""Replay ONLY the preregistered same-state probes, never primary search."""
import argparse
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from crossfold import Resources,dump
from profit_core import digest,partial_batch,verify_research_freeze
from alns_guided_mechanism import train_task,PairedHeatmap,count_singletons
from timed_search import single_cpu_guard
import profit_search as search


def normalize_probe_state(event):
    before=tuple(tuple(r) for r in event['before_routes']);removed=tuple(event['removed'])
    partial=search.remove_customers(before,removed)
    if partial!=tuple(tuple(r) for r in event['partial_routes']):raise ValueError('partial replay mismatch')
    return before,partial,removed


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    plan=json.loads((E/'configs/static_delivery/alns_mechanism_prereg_v2.json').read_text(encoding='utf-8'))
    registration=E/'results/static_delivery/alns_mechanism_20261021/probe_recovery_registration.json'
    record=json.loads(registration.read_text(encoding='utf-8'))
    inputs=json.loads(registration.with_name('probe_recovery_inputs.json').read_text(encoding='utf-8'))
    assert digest(Path(__file__))==record['replay_source_sha256']
    assert digest(registration)==registration.with_suffix('.sha256').read_text().split()[0]
    assert inputs['registration_sha256']==digest(registration)
    assert [r['path'] for r in inputs['inputs']]==record['expected_input_paths']
    affinity=single_cpu_guard();args.out.mkdir(parents=True,exist_ok=False)
    import jax
    import numpy as np
    jax.config.update('jax_default_matmul_precision','highest')
    from profit_neural import load_checkpoint,CompiledPredictor,predict
    with Resources() as resources:
        try:
            checkpoint=Path(plan['checkpoint']['path'])
            for name,h in plan['checkpoint']['sha256'].items():assert digest(checkpoint/name)==h
            start=time.perf_counter();trainer,metadata=load_checkpoint(checkpoint);model=CompiledPredictor(trainer.model)
            assert trainer.steps==1440 and metadata['model']['variant']=='maskco_base'
            assert all(t['role']=='train' and t['fold']==0 for t in metadata['metadata']['training_tasks'])
            loading=time.perf_counter()-start
            task=train_task(plan['warmup_case']);batch,_=partial_batch(task,task.initial(),tuple(range(1,11)),'maskco_base')
            start=time.perf_counter();logits=predict(model,batch);warmup=time.perf_counter()-start
            np.testing.assert_allclose(logits,predict(trainer.model,batch),rtol=3e-4,atol=3e-4)
            dump(args.out/'identity.json',dict(role='train',fold=0,affinity=affinity,freeze=verify_research_freeze(),
                registration_sha256=digest(registration),loading_s=loading,warmup_s=warmup,primary_searches_executed=0))
            for row in inputs['inputs']:
                path=E/row['path'];assert digest(path)==row['sha256'];fixed=json.loads(path.read_text(encoding='utf-8'))
                assert fixed['regime']=='fixed' and fixed['method']=='trained_alns' and fixed['iterations']==32
                case,seed=fixed['case'],fixed['seed'];probes=[]
                for event in fixed['trace'][:8]:
                    before,partial,removed=normalize_probe_state(event);pair=[]
                    for shuffled in (False,True):
                        task=train_task(case);stats={};start=time.perf_counter()
                        heat=PairedHeatmap(model,shuffled,seed).heatmap(task,before,removed,'maskco_base',event['iteration']-1)
                        with count_singletons():routes=search.repair(task,partial,removed,heatmap=heat,topk=8,regret=True,
                            implementation='vectorized',fallback=False,stats=stats)
                        pair.append(dict(shuffled=shuffled,routes=routes,score=task.evaluate(routes,audit=True),operator_counts=stats,elapsed_s=time.perf_counter()-start))
                    probes.append(dict(iteration=event['iteration'],partial_routes=partial,removed=removed,pair=pair))
                dump(args.out/f'{case}_{seed}_same_state_probes.json',dict(case=case,seed=seed,role='train',fold=0,
                    formal_experiment=False,parent_sha256=row['sha256'],probes=probes))
            dump(args.out/'completion.json',dict(status='COMPLETE_ONLY_PREDECLARED_PROBES',primary_searches_executed=0))
        finally:dump(args.out/'resources.json',resources.report())


if __name__=='__main__':main()
