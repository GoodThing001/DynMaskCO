"""One paired1440-step teacher-label study, then narrow train-only evaluation."""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import sys
import time
import gc
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E,configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope,restricted_scope,artifact_json,require_case
from profit_core import ProfitTask,partial_batch,digest
from teacher4_pair import compare_teacher_rows,compare_batches,INDICES


def dump(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,allow_nan=False);f.write('\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text(encoding='utf-8'))
    assert digest(a.plan)==a.plan.with_suffix('.sha256').read_text().split()[0]
    assert len(plan['runs'])==16 and plan['steps']==1440
    import jax
    import numpy as np
    from profit_neural import ProfitMaskCO,Trainer,save_checkpoint,load_checkpoint,CompiledPredictor,predict,parameter_digest
    from training_data import load_teachers,sample_schedule
    from training_signal import metrics
    from heatmap_refresh import execute_cell,initial_input
    from timed_search import single_cpu_guard
    from crossfold import Resources
    assert jax.default_backend()=='gpu';affinity=single_cpu_guard()
    train_scope=Scope.from_dict(json.loads((E/plan['train_policy']).read_text()))
    four_scope_data=json.loads((E/plan['four_policy']).read_text())
    a.out.mkdir(parents=True,exist_ok=False);phase='setup';started=time.perf_counter();completed_cells=0;diagnostics=0
    with Resources() as resources:
        try:
            with restricted_scope(train_scope):
                phase='data_setup';setup=time.perf_counter()
                paths={arm:E/name for arm,name in plan['teacher_files'].items()}
                records={arm:artifact_json(path,'teachers') for arm,path in paths.items()}
                direct=compare_teacher_rows(records['control'],records['candidate'])
                teachers={arm:load_teachers(path,0,plan['training_cases']) for arm,path in paths.items()}
                assert all(len(t)==228 for t in teachers.values())
                schedule=plan['schedule'];assert schedule==sample_schedule(228,1440,1000,'shuffled')
                rng=np.random.default_rng(1000)
                masks=[tuple(int(i) for i in rng.choice(np.arange(1,101),20,replace=False)) for _ in range(1440)]
                batches={}
                for arm in ('control','candidate'):
                    batches[arm]=[partial_batch(*teachers[arm][index],mask,'maskco_base')[0] for index,mask in zip(schedule,masks)]
                batch_comparison=compare_batches(batches['control'],batches['candidate'],schedule)
                dump(a.out/'paired_data.json',dict(teacher_comparison=direct,batch_comparison=batch_comparison,
                    sample_indices=schedule,masks=masks,exposure={str(i):schedule.count(i) for i in INDICES},
                    preprocessing_and_training_data_warmup_s=time.perf_counter()-setup))
                initial=None;checkpoints={};training=[]
                jax.config.update('jax_default_matmul_precision','default')
                for arm in ('control','candidate'):
                    phase='train_'+arm;t=time.perf_counter();deadline=t+1800
                    model=ProfitMaskCO('maskco_base','maskco_256',1000)
                    trainer=Trainer(model,learning_rate=1e-4,weight_decay=1e-4)
                    init=parameter_digest(model)
                    if initial is None:initial=init
                    assert initial==init
                    loss_rows=[]
                    for step,batch in enumerate(batches[arm]):
                        if time.perf_counter()>=deadline:raise TimeoutError('1800s arm training limit')
                        result=trainer.step(batch)
                        if time.perf_counter()>deadline:raise TimeoutError('1800s arm training limit')
                        loss_rows.append(dict(**result,teacher_index=schedule[step]))
                        if (step+1)%120==0:print(json.dumps(dict(phase=phase,steps=step+1,elapsed_s=time.perf_counter()-t,loss=result['loss'])),flush=True)
                    assert trainer.steps==1440
                    checkpoint=a.out/arm/'checkpoint'
                    metadata=dict(task=teachers[arm][0][0].identity(),training_tasks=[task.identity() for task,_ in teachers[arm]],
                        teacher_file_sha256=digest(paths[arm]),source_code_sha256=plan['source_sha256'],development_only=True,
                        experiment='teacher4_pair_v1',arm=arm)
                    save_checkpoint(checkpoint,trainer,metadata)
                    elapsed=time.perf_counter()-t
                    if elapsed>1800:raise TimeoutError('final checkpoint not completed within arm cap')
                    info=dict(arm=arm,steps=1440,elapsed_s=elapsed,initial_parameters=init,final_parameters=parameter_digest(model),
                        losses=loss_rows,checkpoint=str(checkpoint),matmul_precision='default',extra_optimizer_updates=0)
                    dump(a.out/(arm+'_training.json'),info);training.append({k:v for k,v in info.items() if k!='losses'})
                    checkpoints[arm]=checkpoint
                    del trainer,model;gc.collect()
                # Full training packs/batches/tasks are released before four-case evaluation.
                del teachers,batches,records
            phase='four_case_setup'
            # Newly produced checkpoint provenance does not grant raw38-case access.
            for arm,path in checkpoints.items():
                meta=json.loads((path/'checkpoint.json').read_text())
                four_scope_data['artifacts'].append(dict(kind='checkpoint',path=str(path/'checkpoint.json'),
                    sha256=digest(path/'checkpoint.json'),tasks=meta['metadata']['training_tasks']))
            dump(a.out/'four_access_runtime.json',four_scope_data)
            with restricted_scope(Scope.from_dict(four_scope_data)):
                jax.config.update('jax_default_matmul_precision','highest')
                models={};loads={};checkpoint_identity={}
                for arm,path in checkpoints.items():
                    t=time.perf_counter();trainer,record=load_checkpoint(path);assert trainer.steps==1440
                    models[arm]=CompiledPredictor(trainer.model);models[arm].state=jax.block_until_ready(models[arm].state)
                    loads[arm]=dict(load_s=time.perf_counter()-t,first_diagnostic_forward_includes_JIT_s=None)
                    checkpoint_identity[arm]=dict(metadata_sha256=digest(path/'checkpoint.json'),files=record['files'],steps=1440)
                    del trainer;gc.collect()
                phase='paired_diagnostic';common=[]
                for spec in plan['diagnostic_runs']:
                    require_case(spec['case'],0,'train')
                    file=E/spec['source'];assert digest(file)==spec['sha256']
                    with np.load(file) as z:common.append({k:z[k].copy() for k in z.files})
                for arm in ('control','candidate'):
                    for i,(spec,data) in enumerate(zip(plan['diagnostic_runs'],common)):
                        inp={k:data[k] for k in ('features','adjacency','timestep')}
                        t=time.perf_counter();logits=predict(models[arm],inp);elapsed=time.perf_counter()-t;diagnostics+=1
                        if i==0:loads[arm]['first_diagnostic_forward_includes_JIT_s']=elapsed
                        result=metrics(logits,data['targets'],data['row_weights'],{k:data[k] for k in ('masked','visible_boundary','visible_internal')})
                        dump(a.out/'diagnostic'/f'{arm}_{i:02d}.json',dict(arm=arm,index=i,case=spec['case'],pair=spec['pair'],mask=spec['mask'],forward_s=elapsed,**result))
                        np.savez_compressed(a.out/'diagnostic'/f'{arm}_{i:02d}.npz',logits=logits)
                assert diagnostics==128
                phase='warmup';warm=time.perf_counter();task=ProfitTask(plan['cases'][0],fold=0,role='train');routes=task.initial()
                inp,_=initial_input(task,routes,tuple(int(i) for i in np.random.default_rng(1000).choice(np.arange(1,101),10,replace=False)))
                for arm in ('control','candidate'):predict(models[arm],inp)
                dump(a.out/'loading.json',dict(models=loads,search_warmup_s=time.perf_counter()-warm,extra_warmup_forwards=2,
                    warmup_case=plan['cases'][0],inference_precision='highest'))
                phase='search';firsts={};pairs={};search_start=time.perf_counter()
                for i,spec in enumerate(plan['runs']):
                    base=dict(case=spec['case'],seed=spec['seed'],regime='wall',arm='initial_only',pair=spec['pair'])
                    r=execute_cell(base,models[spec['model_arm']]);r['paired_model_spec']=spec
                    first=r.pop('first_forward');np.savez_compressed(a.out/f'cell_{i:02d}_first.npz',**first)
                    key=spec['pair']
                    if key in pairs:
                        before=pairs.pop(key)
                        for k in ('features','adjacency','timestep'):np.testing.assert_array_equal(before[k],first[k])
                    else:pairs[key]=first
                    dump(a.out/f'cell_{i:02d}.json',r);completed_cells+=1
                    print(json.dumps(dict(phase='search',cell=i+1,total=16,**spec,net_benefit_U=r['final']['net_benefit_U'] if r['final'] else None)),flush=True)
                    if r['failure'] or not r['history'] or not r['fixed_work_complete']:raise RuntimeError('main cell failed; no retry')
                assert not pairs
                for arm,path in checkpoints.items():
                    meta=json.loads((path/'checkpoint.json').read_text())
                    assert digest(path/'checkpoint.json')==checkpoint_identity[arm]['metadata_sha256']
                    for name,h in meta['files'].items():assert digest(path/name)==h
                dump(a.out/'completion.json',dict(status='COMPLETE_TEACHER4_PAIR_V1',cells=16,diagnostic_forwards=128,
                    extra_warmup_forwards=2,optimizer_updates=2880,steps_each=1440,training=training,
                    checkpoint_identity=checkpoint_identity,common_diagnostic_inputs_and_targets=True,
                    search_wall_s=time.perf_counter()-search_start,total_worker_s=time.perf_counter()-started,
                    versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
                    cpu_affinity=affinity,devices=[str(d) for d in jax.devices()],new_validation=0,formal_test_open=False))
        except Exception as exc:
            dump(a.out/'failure.json',dict(phase=phase,error=type(exc).__name__+': '+str(exc),completed_cells=completed_cells,
                diagnostic_forwards=diagnostics,status='STOP_NO_RETRY'));raise
        finally:dump(a.out/'resources.json',resources.report())


if __name__=='__main__':main()
