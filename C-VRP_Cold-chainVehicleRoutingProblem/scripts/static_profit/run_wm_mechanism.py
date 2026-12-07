"""Execute only the independently registered WM fold0/train matrix, once."""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import current_scope,restricted_scope,warmup_case,require_operation
from crossfold import Resources,dump


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    from profit_core import digest,verify_research_freeze,ProfitTask,partial_batch
    assert digest(args.plan)==args.plan.with_suffix('.sha256').read_text().split()[0]
    plan=json.loads(args.plan.read_text(encoding='utf-8'))
    assert plan['status']=='ACTIVE_TRAIN_MECHANISM_ONLY' and plan['role']=='train' and plan['fold']==0
    assert len(plan['runs'])==96 and plan['parent_budget_used']==12 and plan['new_validation_configurations']==0
    scope=current_scope();require_operation('infer');require_operation('search');require_operation('warmup')
    assert scope.operations==frozenset(('initialize','warmup','infer','search'))
    with restricted_scope(scope):
        import jax
        import numpy as np
        from profit_neural import load_checkpoint,CompiledPredictor,predict,parameter_digest
        from timed_search import single_cpu_guard
        from wm_mechanism import execute_cell
        jax.config.update('jax_default_matmul_precision','highest');affinity=single_cpu_guard()
        args.out.mkdir(parents=True,exist_ok=False)
        with Resources() as resources:
            try:
                checkpoint=Path(plan['checkpoint']['path'])
                for n,h in plan['checkpoint']['sha256'].items():assert digest(checkpoint/n)==h
                begin=time.perf_counter();trainer,record=load_checkpoint(checkpoint)
                assert trainer.steps==1440 and record['model']['variant']=='maskco_base'
                assert all(r['fold']==0 and r['role']=='train' for r in record['metadata']['training_tasks'])
                model=CompiledPredictor(trainer.model);model.state=jax.block_until_ready(model.state);loading=time.perf_counter()-begin
                original_parameters=parameter_digest(trainer.model)
                case=warmup_case(0,plan['cases']);task=ProfitTask(case,fold=0,role='train')
                batch,_=partial_batch(task,task.initial(),tuple(range(1,11)),'maskco_base')
                begin=time.perf_counter();values=predict(model,batch);warmup=time.perf_counter()-begin
                np.testing.assert_allclose(values,predict(trainer.model,batch),rtol=3e-4,atol=3e-4)
                dump(args.out/'identity.json',dict(plan_sha256=digest(args.plan),access_scope_sha256=digest(Path(plan['runtime_scope_path'])),
                    fold=0,role='train',formal_experiment=False,affinity=affinity,freeze=verify_research_freeze(),
                    checkpoint=plan['checkpoint'],checkpoint_training_sources=record['metadata']['training_tasks'],
                    train_steps_before=trainer.steps,training_updates=0,parameter_digest=original_parameters,
                    cpu_model=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t'),
                    versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
                    native={p.name:digest(p) for p in Path(__file__).parent.glob('*.py')},devices=[str(d) for d in jax.devices()]))
                dump(args.out/'loading.json',dict(checkpoint_loading_s=loading,warmup_jit_s=warmup,warmup_case=case,training_updates=0))
                for index,spec in enumerate(plan['runs']):
                    result=execute_cell(spec,model)
                    name=f"{spec['case']}_{spec['seed']}_{spec['regime']}_{spec['policy']}_{spec['ranking']}.json"
                    dump(args.out/name,result)
                    print(json.dumps(dict(variant=spec['policy']+'_'+spec['ranking'],cell=index+1,total=96,case=spec['case'],seed=spec['seed'],regime=spec['regime'],
                        status=result['status'],iterations=result['iterations'],net_benefit_U=result['final']['net_benefit_U'] if result['final'] else None)),flush=True)
                    if result['failure'] or not result['fixed_work_complete'] or result['final'] is None:
                        raise RuntimeError('Primary cell failed; remaining cells not run; no retry: '+name)
                assert trainer.steps==1440 and parameter_digest(trainer.model)==original_parameters
                for n,h in plan['checkpoint']['sha256'].items():assert digest(checkpoint/n)==h
                dump(args.out/'completion.json',dict(status='COMPLETE_96_TRAIN_CELLS',cells=96,training_updates=0,weights_unchanged=True,
                    steps_unchanged=True,freeze=verify_research_freeze()))
            except Exception as exc:
                dump(args.out/'failure.json',dict(status='STOP_NO_RETRY',error=type(exc).__name__+': '+str(exc)));raise
            finally:dump(args.out/'resources.json',resources.report())

if __name__=='__main__':main()
