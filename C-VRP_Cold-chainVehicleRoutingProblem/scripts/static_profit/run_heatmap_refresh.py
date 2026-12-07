"""Run the registered two-arm heatmap-refresh train diagnostic serially."""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import current_scope,restricted_scope,warmup_case
from crossfold import Resources,dump

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    from profit_core import digest,verify_research_freeze,ProfitTask,partial_batch
    plan=json.loads(a.plan.read_text(encoding='utf-8'));assert digest(a.plan)==a.plan.with_suffix('.sha256').read_text().split()[0]
    assert plan['protocol_id']=='MASKCO-REFRESH5-TRAIN-v1' and len(plan['runs'])==32
    scope=current_scope();assert scope.allowed==frozenset((0,'train',c) for c in plan['cases'])
    with restricted_scope(scope):
        import jax
        import numpy as np
        from profit_neural import load_checkpoint,CompiledPredictor,predict,parameter_digest
        from heatmap_refresh import execute_cell,initial_input,INPUTS
        from timed_search import single_cpu_guard
        jax.config.update('jax_default_matmul_precision','highest');affinity=single_cpu_guard()
        assert jax.default_backend()=='gpu'
        a.out.mkdir(parents=True,exist_ok=False)
        with Resources() as resources:
            try:
                checkpoint=Path(plan['checkpoint']['path']);t=time.perf_counter()
                trainer,record=load_checkpoint(checkpoint)
                assert trainer.steps==1440 and record['model']['variant']=='maskco_base'
                model=CompiledPredictor(trainer.model);model.state=jax.block_until_ready(model.state)
                loading=time.perf_counter()-t;before=parameter_digest(trainer.model)
                case=warmup_case(0,plan['cases']);task=ProfitTask(case,fold=0,role='train');routes=task.initial()
                removed=tuple(int(i) for i in np.random.default_rng(1000).choice(np.arange(1,101),10,replace=False))
                baseline,partial=partial_batch(task,routes,removed,'maskco_base');shared,actual=initial_input(task,routes,removed)
                assert actual==partial
                for k in INPUTS:np.testing.assert_array_equal(baseline[k],shared[k])
                t=time.perf_counter();first=predict(model,{k:baseline[k] for k in INPUTS});second=predict(model,shared)
                np.testing.assert_array_equal(first,second);warmup=time.perf_counter()-t
                dump(a.out/'input_parity.json',dict(status='EXACT_INPUT_AND_FORWARD_PARITY',case=case,removed=removed,
                    inputs=list(INPUTS),outputs_exactly_equal=True,network_calls=2,outside_solve=True))
                dump(a.out/'identity.json',dict(plan_sha256=digest(a.plan),checkpoint=plan['checkpoint'],training_sources=record['metadata']['training_tasks'],
                    steps=trainer.steps,training_updates=0,parameters_before=before,affinity=affinity,
                    devices=[str(d) for d in jax.devices()],versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
                    cpu_model=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t'),freeze=verify_research_freeze()))
                dump(a.out/'loading.json',dict(checkpoint_loading_s=loading,warmup_input_parity_jit_s=warmup,warmup_case=case))
                pairs={};matrix_start=time.perf_counter()
                for i,spec in enumerate(plan['runs']):
                    result=execute_cell(spec,model);first=result.pop('first_forward')
                    if first is not None:np.savez_compressed(a.out/f'cell_{i:02d}_first.npz',**first)
                    key=(spec['case'],spec['seed'],spec['regime'])
                    if key in pairs:
                        previous=pairs.pop(key)
                        for k in (*INPUTS,'logits'):np.testing.assert_array_equal(previous[k],first[k])
                        result['paired_first_forward_equal']=True
                    else:pairs[key]=first
                    dump(a.out/f'cell_{i:02d}.json',result)
                    print(json.dumps(dict(variant=spec['arm'],cell=i+1,total=32,**spec,status=result['status'],iterations=result['iterations'],
                        net_benefit_U=result['final']['net_benefit_U'] if result['final'] else None)),flush=True)
                    if result['failure'] or not result['fixed_work_complete'] or not result['history'] or result['final'] is None:
                        raise RuntimeError('Main cell incomplete/failed; stop without retry')
                assert not pairs and trainer.steps==1440 and parameter_digest(trainer.model)==before
                for n,h in plan['checkpoint']['sha256'].items():assert digest(checkpoint/n)==h
                dump(a.out/'completion.json',dict(status='COMPLETE_32_REFRESH_TRAIN_CELLS',cells=32,matrix_elapsed_s=time.perf_counter()-matrix_start,
                    paired_first_forward_checks=16,weights_unchanged=True,training_updates=0,new_validation=0))
            except Exception as exc:
                dump(a.out/'failure.json',dict(status='STOP_NO_RETRY',error=type(exc).__name__+': '+str(exc)));raise
            finally:dump(a.out/'resources.json',resources.report())
if __name__=='__main__':main()
