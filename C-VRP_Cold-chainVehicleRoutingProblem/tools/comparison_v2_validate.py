"""One reserved primary validation of the sealed epoch-50 model; test closed."""
import argparse
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import random
import sys
import time
import traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False)

def bound_settings(method,checkpoint,backend,source,training_identity):
    return dict(method=method,fold=0,seed=1000,checkpoint_sha256=sha(checkpoint),backend=backend,
        starts=4,seconds=60,source=source,training_conditions=training_identity['conditions'],
        training_identity_sha256=hashlib.sha256(json.dumps(training_identity,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        evaluation_condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),
        checkpoint_rule='predeclared epoch50 only',price_aware_reoptimization='current task P used by full-profit scoring and selection')

def validation_sources(method):
    from train_v2 import source_identity
    source=source_identity()
    for path in (ROOT/'CC_Compare/models'/method).rglob('*.py'):
        source[path.relative_to(ROOT).as_posix()]=sha(path)
    for path in [Path(__file__).resolve(),ROOT/'CC_Compare/configs/SOURCE_PINS.json',ROOT/'payload_manifest.json']:
        source[path.relative_to(ROOT).as_posix()]=sha(path)
    return source

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--method',required=True);p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    p.add_argument('--ledger-snapshot',type=Path,required=True);p.add_argument('--cpu',type=int,required=True)
    a=p.parse_args()
    if a.method not in ['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']:raise ValueError('No base/control/test entry')
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
    os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
    importing=time.perf_counter()
    import psutil
    psutil.Process().cpu_affinity([a.cpu])
    import torch
    import numpy as np
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    from train_v2 import SCHEMA,source_identity
    from budget_ledger import check_receipt
    from policy_v2 import Policy
    from environment_v2 import rollout,task_for
    from profit_core import fold_definition,verify_research_freeze
    from profit_search import BudgetExpired
    from timed_search import SearchClock
    importing=time.perf_counter()-importing
    verify_research_freeze()
    payload=json.loads((ROOT/'payload_manifest.json').read_text(encoding='utf-8'))
    for name,digest in payload.items():
        if name.startswith('CC_Compare/models/'+a.method+'/') and sha(ROOT/name)!=digest:
            raise ValueError('Read-only pinned author snapshot changed: '+name)
    complete=json.loads((a.checkpoint.parent/'training50_complete.json').read_text(encoding='utf-8'))
    review=json.loads((a.checkpoint.parent/'training50_review.json').read_text(encoding='utf-8'))
    plan=json.loads((a.checkpoint.parent/'sealed_plan.json').read_text(encoding='utf-8'))
    reading=time.perf_counter();data=torch.load(a.checkpoint,map_location='cpu',weights_only=False);reading=time.perf_counter()-reading
    for name,version in data['identity']['dependencies'].items():
        if version is not None and md.version(name)!=version:raise ValueError('Validation environment changed: '+name)
    if (a.checkpoint.name!=plan['validation_checkpoint'] or data.get('schema')!=SCHEMA or data['cursor']!=11400
        or data['method']!=a.method or not complete['passed'] or not review['passed']
        or review['method']!=a.method or review['checkpoint_sha256']!=sha(a.checkpoint) or complete['checkpoint_sha256']!=sha(a.checkpoint)):
        raise ValueError('Completed/passed sealed epoch50 checkpoint required; no early substitution')
    source=validation_sources(a.method)
    settings=bound_settings(a.method,a.checkpoint,'cpu',source,data['identity'])
    receipt=check_receipt(a.receipt,settings,ledger=a.ledger_snapshot)
    # Receipt must already exist and match before construction of a validation task.
    a.out.mkdir(parents=True,exist_ok=False)
    random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
    loading=time.perf_counter();policy=Policy(a.method,torch.device('cpu'));policy.load_state_dict(data['model'],strict=True);policy.eval()
    loading=time.perf_counter()-loading
    condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)
    warming=time.perf_counter()
    with torch.no_grad():rollout(policy,task_for('r101',condition),starts=4,sample=False,diagnostic=False)
    warming=time.perf_counter()-warming
    save(a.out/'identity.json',dict(command=[sys.executable,'-B',*sys.argv],settings=settings,receipt=receipt,
        source=source,library_import_s=importing,checkpoint_read_s=reading,load_s=loading,warmup_train_only_s=warming,affinity=[a.cpu],torch=torch.__version__,
        device='cpu',gpu_sync_applicable=False,freeze=verify_research_freeze(),formal_test_enabled=False))
    for case in fold_definition(0)['validation']:
        # Fresh route cache for each original, including online common initialization.
        input_start=time.perf_counter();task=task_for(case,condition,role='validation');input_loading=time.perf_counter()-input_start
        clock=SearchClock(task,60)
        count=0;policy_best=None;attempts=[]
        try:
            clock.initialize()
            with torch.no_grad():
                while clock.elapsed()<60:
                    routes,scores,_,_=rollout(policy,task,starts=4,sample=count>0,
                        encode=count==0 or a.method!='DeepACO',deadline=clock.deadline,diagnostic=False)
                    candidates=list(zip(routes,scores))
                    if a.method=='CaR':
                        for r in routes:
                            if clock.elapsed()>=60:raise BudgetExpired()
                            ir,isc,_=policy.improve(task,r)
                            attempts.append(dict(native_operator='rm_n_insert',metadata=policy.last_improvement_metadata,
                                completed_s=clock.elapsed(),feasible=isc is not None))
                            if ir is not None:candidates.append((ir,isc))
                    for r,s in candidates:
                        # offer performs the independent audit before timestamping.
                        accepted=clock.offer(r,count+1);elapsed=clock.elapsed()
                        attempts.append(dict(score=s,accepted=accepted,completed_s=elapsed))
                        if elapsed<=60 and (policy_best is None or s['net_benefit_U']>policy_best['score']['net_benefit_U']):
                            policy_best=dict(routes=r,score=s,completed_s=elapsed)
                    if a.method=='DeepACO':policy.update_pheromone(routes,scores)
                    count+=1
        except BudgetExpired:pass
        except Exception as e:clock.failure=type(e).__name__+': '+str(e)
        result=clock.finish(a.method,count,task=task.identity(),policy_best=policy_best,attempts=attempts,
            checkpoint_sha256=sha(a.checkpoint),warmup_train_only_s=warming,model_loading_s=loading,
            checkpoint_read_s=reading,library_import_s=importing,input_loading_s=input_loading,
            configuration_id=receipt['configuration_id'],test_enabled=False)
        result['selected_origin']='COMMON_ONLINE_INITIALIZER' if not clock.events or clock.events[-1]['iteration']==0 else 'EPOCH50_POLICY'
        result['eligible_primary_result']=bool(clock.events) and not clock.failure
        if result['routes']:
            result['schedule']=[dict(route=list(r.route),departure=r.departure,returned=r.returned,stops=r.stops)
                for r in (task.route(tuple(x)) for x in result['routes'])]
        save(a.out/(case+'.json'),result)
        print(json.dumps(dict(case=case,status=result['status'],selected_origin=result['selected_origin'],
            net_benefit_U=result['final']['net_benefit_U'] if result['final'] else None)),flush=True)
    save(a.out/'validation_complete.json',dict(configuration_id=receipt['configuration_id'],
        cases=fold_definition(0)['validation'],freeze=verify_research_freeze(),test_enabled=False))

if __name__=='__main__':main()
