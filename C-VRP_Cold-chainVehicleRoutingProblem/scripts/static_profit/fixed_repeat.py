"""One registered conditional repetition panel; unchanged fixed-profit solvers."""
import argparse
import csv
import datetime
import importlib.metadata as md
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def root_seed(fold,repeat):
    if fold not in range(4) or repeat not in range(3):raise ValueError('registered fold/repeat required')
    return 2000+100*fold+10*repeat


def training_streams(count,steps,train_seed,shuffle_seed):
    import numpy as np
    from training_data import sample_schedule
    if shuffle_seed!=train_seed+1:raise ValueError('shuffle must be root+1')
    rng=np.random.default_rng(train_seed)
    masks=[tuple(int(i) for i in rng.choice(np.arange(1,101),20,replace=False)) for _ in range(steps)]
    return sample_schedule(count,steps,train_seed,'shuffled',shuffle_seed=shuffle_seed),masks


def schedule(folds):
    """Five arms per case/search block, rotating start and alternate direction."""
    arms=('maskco_base_r0','maskco_base_r1','maskco_base_r2','alns','vns')
    cells=[];block=0
    for fold in range(4):
        for case in folds[fold]['validation']:
            for seed in (3000,3001,3002):
                offset=block%5;order=arms[offset:]+arms[:offset]
                if (block//5)%2:order=tuple(reversed(order))
                for arm in order:
                    repeat=int(arm[-1]) if arm.startswith('maskco_base') else None
                    cells.append(dict(id=len(cells),fold=fold,case=case,search_seed=seed,block=block,
                        method='maskco_base' if repeat is not None else arm,repeat=repeat,
                        train_seed=root_seed(fold,repeat) if repeat is not None else None))
                block+=1
    return cells


def train_one(spec,teacher_file,out):
    import numpy as np
    import jax
    from profit_core import partial_batch,digest
    from profit_neural import ProfitMaskCO,Trainer,save_checkpoint,parameter_digest,parameter_count
    from training_data import load_teachers
    jax.config.update('jax_default_matmul_precision','default')
    start=time.perf_counter()
    teachers=load_teachers(teacher_file,spec['fold'],spec['cases'])
    indices,masks=training_streams(len(teachers),1440,spec['train_seed'],spec['shuffle_seed'])
    save(out/'training_plan.json',dict(**spec,steps=1440,teacher_indices=indices,masks=masks,
        teacher_file_sha256=digest(teacher_file),teacher_count=len(teachers),equivalent_traversals=1440/len(teachers)))
    model=ProfitMaskCO('maskco_base','maskco_256',spec['train_seed']);trainer=Trainer(model)
    before=parameter_digest(model);metrics=[];update_start=time.perf_counter()
    for step,index in enumerate(indices):
        task,routes=teachers[index];batch,_=partial_batch(task,routes,masks[step],'maskco_base')
        row=trainer.step(batch);row.update(case=task.ins['name'],teacher_index=index)
        if row['updated_parameter_leaves']<=0:raise ValueError('no parameter update')
        metrics.append(row)
        if (step+1)%120==0:print(json.dumps(dict(phase='train',fold=spec['fold'],repeat=spec['repeat'],seed=spec['train_seed'],**row)),flush=True)
    if trainer.steps!=1440 or parameter_digest(model)==before:raise ValueError('invalid final training state')
    jax.block_until_ready(trainer.state)
    update_s=time.perf_counter()-update_start
    save_checkpoint(out/'checkpoint',trainer,dict(task=teachers[0][0].identity(),training_tasks=[t.identity() for t,_ in teachers],
        teacher_file_sha256=digest(teacher_file),seed_identity=spec,development_only=True))
    save(out/'training_metrics.json',metrics)
    save(out/'completion.json',dict(status='COMPLETE_1440',steps=trainer.steps,**spec,teacher_count=len(teachers),
        parameter_count=parameter_count(model),training_update_s=update_s,total_training_job_s=time.perf_counter()-start,
        extra_optimizer_updates=0,checkpoint_metadata_sha256=digest(out/'checkpoint/checkpoint.json')))


def train_scope(plan,spec):
    from experiment_scope import Scope
    pool=plan['teachers'][str(spec['fold'])]
    return Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='fixed-repeat-train-'+spec['id'],
        allowed=[dict(case=c,fold=spec['fold'],role='train') for c in spec['cases']],operations=['train'],
        artifacts=[dict(kind='teachers',path=pool['remote_path'],sha256=pool['sha256'],tasks=pool['tasks'])]))


def checkpoint_directory(plan,out,fold,repeat):
    key=f'f{fold}_r{repeat}'
    paths=plan.get('checkpoint_paths',{})
    return Path(paths[key]) if key in paths else out/'training'/key/'checkpoint'


def search_scope(plan,fold,out):
    from experiment_scope import Scope
    from profit_core import digest
    allowed=[dict(case=c,fold=fold,role='validation') for c in plan['folds'][fold]['validation']]
    allowed.append(dict(case=plan['folds'][fold]['train'][0],fold=fold,role='train'))
    artifacts=[]
    for r in range(3):
        path=checkpoint_directory(plan,out,fold,r)/'checkpoint.json';meta=read(path)
        artifacts.append(dict(kind='checkpoint',path=str(path),sha256=digest(path),tasks=meta['metadata']['training_tasks']))
    return Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id=f'fixed-repeat-search-fold{fold}',
        allowed=allowed,operations=['initialize','warmup','infer','search'],artifacts=artifacts))


def search_fold(plan,fold,out):
    import jax
    from flax import nnx
    from profit_core import ProfitTask,partial_batch,digest
    from profit_neural import load_checkpoint,CompiledPredictor,predict
    from crossfold import solve_fixed_case
    jax.config.update('jax_default_matmul_precision','highest')
    predictors={};loads=[]
    for repeat in range(3):
        started=time.perf_counter();path=checkpoint_directory(plan,out,fold,repeat)
        trainer,record=load_checkpoint(path);jax.block_until_ready(trainer.state)
        if trainer.steps!=1440 or record['model']!=dict(variant='maskco_base',profile='maskco_256',seed=root_seed(fold,repeat)):
            raise ValueError('incorrect checkpoint seed or recipe')
        predictor=CompiledPredictor(trainer.model);del trainer
        load_s=time.perf_counter()-started
        warm=ProfitTask(plan['folds'][fold]['train'][0],fold=fold,role='train')
        batch,_=partial_batch(warm,warm.initial(),tuple(range(1,11)),'maskco_base')
        pre=time.perf_counter();predict(predictor,batch);warm_s=time.perf_counter()-pre
        if time.perf_counter()-started>120:raise TimeoutError('registered loading/JIT cap')
        loads.append(dict(repeat=repeat,train_seed=root_seed(fold,repeat),loading_s=load_s,warmup_s=warm_s,
            checkpoint=str(path),checkpoint_sha256=digest(path/'checkpoint.json'),files=record['files'],warmup_task=warm.identity()))
        predictors[repeat]=predictor
    save(out/f'fold{fold}_loading.json',loads)
    for cell in [r for r in plan['cells'] if r['fold']==fold]:
        started=time.perf_counter()
        if cell['method']=='maskco_base':
            result=solve_fixed_case(fold,cell['case'],cell['method'],cell['search_seed'],predictor=predictors[cell['repeat']])
            result['cell']=cell;result['unit_process_work_s']=time.perf_counter()-started
            save(out/'cells'/f"cell_{cell['id']:04d}.json",result)
        else:
            env=dict(os.environ,JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='')
            child(['--phase','classical','--plan',plan['runtime_plan'],'--out',str(out),'--cell-id',str(cell['id'])],75,
                out/f"classic_{cell['id']:04d}.log",env=env)
            result=read(out/'cells'/f"cell_{cell['id']:04d}.json")
        print(json.dumps(dict(phase='search',**cell,status=result['status'],U=result['final']['net_benefit_U'] if result['final'] else None)),flush=True)
        if result.get('failure') or not result.get('selected_incumbent_in_budget') or not result['history']:
            raise RuntimeError('main unit failed; stop all later launches')
        if result['unit_process_work_s']>75:raise TimeoutError('registered per-unit process allowance exceeded')
    save(out/f'fold{fold}_search_complete.json',dict(fold=fold,cells=sum(r['fold']==fold for r in plan['cells'])))


def child(argv,cap,log,env=None):
    """Each registered job is started once, with retained original exit status."""
    start=time.perf_counter();status=None
    with Path(log).open('x',encoding='utf-8') as handle:
        try:status=subprocess.run([sys.executable,'-B',str(Path(__file__))]+argv,stdout=handle,stderr=subprocess.STDOUT,timeout=cap,env=env).returncode
        except subprocess.TimeoutExpired:status=124
    save(Path(str(log)+'.exit.json'),dict(argv=argv,cap_s=cap,exit_code=status,elapsed_s=time.perf_counter()-start))
    if status:raise RuntimeError('registered child failed: '+str(log)+' exit '+str(status))


def orchestrate(plan,planpath,out):
    from profit_core import verify_research_freeze
    start=time.perf_counter();save(out/'initial_freeze.json',verify_research_freeze())
    for spec in plan['training']:
        target=out/'training'/spec['id']
        child(['--phase','train','--plan',str(planpath),'--out',str(target),'--fold',str(spec['fold']),'--repeat',str(spec['repeat'])],1800,out/(spec['id']+'_train.log'))
        print(json.dumps(dict(phase='train_complete',id=spec['id'],completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())),flush=True)
    # All final checkpoint identities are fixed before any new validation result.
    from profit_core import digest
    save(out/'checkpoint_lock_before_evaluation.json',{s['id']:dict(metadata_sha256=digest(out/'training'/s['id']/'checkpoint/checkpoint.json'),
        files=read(out/'training'/s['id']/'checkpoint/checkpoint.json')['files']) for s in plan['training']})
    for fold in range(4):
        cap=3*120+75*sum(r['fold']==fold for r in plan['cells'])+30
        child(['--phase','search','--plan',str(planpath),'--out',str(out),'--fold',str(fold)],cap,out/f'fold{fold}_search.log')
        print(json.dumps(dict(phase='search_fold_complete',fold=fold)),flush=True)
    env=dict(os.environ);os.environ['JAX_PLATFORMS']='cpu';os.environ.pop('CUDA_VISIBLE_DEVICES',None)
    try:child(['--phase','audit','--plan',str(planpath),'--out',str(out)],7200,out/'independent_audit.log')
    finally:os.environ.clear();os.environ.update(env)
    save(out/'final_freeze.json',verify_research_freeze())
    save(out/'completion.json',dict(status='COMPLETE_CONDITIONAL_REPEATED_PANEL',training=12,solves=705,
        total_worker_s=time.perf_counter()-start,formal_test=False,automatic_next_experiment=False))


def audit_panel(plan,out):
    from experiment_scope import Scope,restricted_scope
    from profit_core import ProfitTask
    rows=[];anytime=[];route_details=[];events=0;initials={}
    for cell in plan['cells']:
        path=out/'cells'/f"cell_{cell['id']:04d}.json"
        if not path.exists():raise ValueError('incomplete panel; no primary conclusion')
        result=read(path);assert result['cell']==cell and result['search_seed']==cell['search_seed']
        scope=Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='fixed-repeat-readback',
            allowed=[dict(fold=cell['fold'],role='validation',case=cell['case'])],operations=[]))
        with restricted_scope(scope):
            task=ProfitTask(cell['case'],fold=cell['fold'],role='validation')
            prior_t=-1;prior_u=-math.inf
            for event in result['history']:
                assert prior_t<=event['elapsed_s']<=60
                actual=task.evaluate(event['routes'],audit=True)
                for key in ('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','minimum_quality','used_vehicles'):
                    if not math.isclose(actual[key],event['score'][key],abs_tol=1e-6,rel_tol=0):raise ValueError('independent route mismatch: '+key)
                assert actual['net_benefit_U']>prior_u
                prior_t=event['elapsed_s'];prior_u=actual['net_benefit_U'];events+=1
            assert result['selected_incumbent_in_budget'] and result['routes']==result['history'][-1]['routes']
            final=task.evaluate(result['routes'],audit=True)
            for key in final:
                if isinstance(final[key],(int,float)):assert abs(final[key]-result['final'][key])<1e-6
            key=(cell['fold'],cell['case']);u=result['initial']['net_benefit_U']
            if key in initials:assert abs(initials[key]-u)<1e-6
            initials[key]=u
            assert result['timing']['budget_s']==60
            if cell['method']=='maskco_base':
                assert result['timing']['gpu_sync_before_start'] and result['operator_counts'].get('fallback_scans',0)==0
                assert result['removal_stream']['seed']==cell['search_seed'] and result['removal_stream']['remove_count']==10
            for endpoint in (1,10,60):
                valid=[r for r in result['history'] if r['elapsed_s']<=endpoint]
                assert result['anytime'][str(endpoint)]['incumbent']==(valid[-1] if valid else None)
                anytime.append(dict(**cell,seconds=endpoint,net_benefit_U=valid[-1]['score']['net_benefit_U'] if valid else None))
            rows.append(dict(**cell,**final,iterations=result['iterations'],**result['timing']))
            detail=[]
            for route in result['routes']:
                score=task.model.route(tuple(route))
                detail.append(dict(route=route,departure=score.departure,returned=score.returned,stops=score.stops,
                    distance=score.distance,revenue=score.revenue,refrigeration_cost=score.refrigeration_cost,net_benefit=score.net_benefit))
            route_details.append(dict(cell=cell,routes=detail))
        if (cell['id']+1)%25==0:print(json.dumps(dict(phase='audit',completed=cell['id']+1,events=events)),flush=True)
    if len(rows)!=705:raise ValueError('missing cells')
    fold_rows=[];paired=[];variability=[]
    for fold in range(4):
        case_deltas=[]
        for case in plan['folds'][fold]['validation']:
            deltas=[]
            for seed in (3000,3001,3002):
                group=[r for r in rows if r['fold']==fold and r['case']==case and r['search_seed']==seed]
                base=[r['net_benefit_U'] for r in group if r['method']=='maskco_base']
                alns=next(r['net_benefit_U'] for r in group if r['method']=='alns')
                vns=next(r['net_benefit_U'] for r in group if r['method']=='vns')
                assert len(base)==3
                delta=statistics.mean(base)-alns;deltas.append(delta)
                paired.append(dict(fold=fold,case=case,search_seed=seed,base_mean_U=statistics.mean(base),alns_U=alns,vns_U=vns,
                    base_minus_alns_U=delta,base_minus_vns_U=statistics.mean(base)-vns))
            case_deltas.append(statistics.mean(deltas))
            model_means=[]
            for repeat in range(3):
                values=[r['net_benefit_U'] for r in rows if r['fold']==fold and r['case']==case and r['repeat']==repeat]
                model_means.append(statistics.mean(values))
                variability.append(dict(fold=fold,case=case,repeat=repeat,training_seed=root_seed(fold,repeat),mean_U=statistics.mean(values),
                    search_sd_U=statistics.stdev(values),search_min_U=min(values),search_max_U=max(values)))
            variability.append(dict(fold=fold,case=case,repeat=None,training_seed=None,mean_U=statistics.mean(model_means),
                training_mean_sd_U=statistics.stdev(model_means),training_mean_min_U=min(model_means),training_mean_max_U=max(model_means)))
        fold_rows.append(dict(fold=fold,cases=len(case_deltas),base_minus_alns_U=statistics.mean(case_deltas)))
    save(out/'independent_verification.json',dict(status='PASS_FULL_705',cells=705,incumbents_recomputed=events,
        primary_metric_status='COMPLETE',primary_geometry_macro_delta_U=statistics.mean(r['base_minus_alns_U'] for r in fold_rows),
        fold_differences=fold_rows,formal_test=False,geometries_historically_visible=True))
    save(out/'independent_routes.json',route_details)
    for name,data in [('per_cell.csv',rows),('anytime.csv',anytime),('paired_differences.csv',paired),('variability.csv',variability)]:
        fields=list(dict.fromkeys(k for row in data for k in row))
        with (out/name).open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(data)


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['all','train','search','classical','audit'],required=True)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--fold',type=int);p.add_argument('--repeat',type=int);p.add_argument('--cell-id',type=int);args=p.parse_args()
    plan=read(args.plan)
    if plan['status']!='ACTIVE_ONE_SHOT_CONDITIONAL_EVALUATION':raise ValueError('inactive plan')
    from timed_search import single_cpu_guard
    from experiment_scope import restricted_scope
    from crossfold import Resources
    single_cpu_guard();start=time.perf_counter()
    if args.phase in ('all','train'):args.out.mkdir(parents=True,exist_ok=False)
    suffix=f'_fold{args.fold}' if args.phase=='search' else f'_{args.cell_id}' if args.phase=='classical' else ''
    cpu=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t') if Path('/proc/cpuinfo').exists() else platform.processor()
    save(args.out/(f'identity_{args.phase}{suffix}.json'),dict(phase=args.phase,cpu_model=cpu,cpu_affinity=single_cpu_guard(),
        python=platform.python_version(),versions={n:md.version(n) for n in ('jax','jaxlib','flax','optax','numpy','psutil')},
        backend=os.environ.get('JAX_PLATFORMS'),CUDA_VISIBLE_DEVICES=os.environ.get('CUDA_VISIBLE_DEVICES'),
        threads={n:os.environ.get(n) for n in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
        phase_started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    with Resources() as resources:
        try:
            if args.phase=='all':orchestrate(plan,args.plan,args.out)
            elif args.phase=='train':
                spec=next(r for r in plan['training'] if r['fold']==args.fold and r['repeat']==args.repeat)
                assert spec['train_seed']==root_seed(args.fold,args.repeat)
                with restricted_scope(train_scope(plan,spec)):
                    train_one(spec,plan['teachers'][str(args.fold)]['remote_path'],args.out)
            elif args.phase=='search':
                with restricted_scope(search_scope(plan,args.fold,args.out)):search_fold(plan,args.fold,args.out)
            elif args.phase=='classical':
                from experiment_scope import Scope
                from crossfold import solve_fixed_case
                cell=plan['cells'][args.cell_id]
                if cell['method'] not in ('alns','vns'):raise ValueError('classical cell required')
                scope=Scope.from_dict(dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='fixed-repeat-classical',
                    allowed=[dict(fold=cell['fold'],role='validation',case=cell['case'])],operations=['initialize','search']))
                with restricted_scope(scope):
                    result=solve_fixed_case(cell['fold'],cell['case'],cell['method'],cell['search_seed'])
                result['cell']=cell;result['unit_process_work_s']=time.perf_counter()-start
                result['GPU_used']=False;result['process_affinity']=single_cpu_guard()
                save(args.out/'cells'/f"cell_{cell['id']:04d}.json",result)
                if result.get('failure') or not result.get('selected_incumbent_in_budget'):raise RuntimeError('main classical cell failed')
            else:audit_panel(plan,args.out)
        except Exception as exc:
            save(args.out/(f'failure_{args.phase}'+(f'_{args.cell_id}' if args.phase=='classical' else '')+'.json'),dict(status='STOP_NO_RETRY',phase=args.phase,error=type(exc).__name__+': '+str(exc),elapsed_s=time.perf_counter()-start))
            raise
        finally:
            save(args.out/(f'resources_{args.phase}'+(f'_fold{args.fold}' if args.phase=='search' else f'_{args.cell_id}' if args.phase=='classical' else '')+'.json'),resources.report())


if __name__=='__main__':main()
