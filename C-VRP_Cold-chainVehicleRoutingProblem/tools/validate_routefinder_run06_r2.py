"""RouteFinder encoding-unit-RMS epoch50 development validation."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

def configuration(method,digest,source,identity):
    return dict(method=method,fold=0,seed=1000,checkpoint_sha256=digest,backend='cpu',cpu_threads=1,starts=4,seconds=60.,source=source,training_conditions=identity['conditions'],training_identity_sha256=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest(),evaluation_condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),checkpoint_rule='predeclared CPU epoch50 only',timing_rule='includes case loading, feature preparation, initialization, strict candidate audit and acceptance')
def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def main():
    p=argparse.ArgumentParser()
    for name in ['method','checkpoint','out','receipt','ledger-snapshot','configuration']:p.add_argument('--'+name,type=str,required=True)
    p.add_argument('--cpu',type=int,required=True);a=p.parse_args()
    if a.method!='RouteFinder':raise ValueError('Only the accepted RouteFinder repair branch is allowed')
    os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
    import psutil
    psutil.Process().cpu_affinity([a.cpu]);importing=time.perf_counter()
    import torch
    import numpy as np
    import random
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
    from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
    configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
    access=load_module('stage3_validation_access',Path(__file__).with_name('current_validation_scope.py'))
    ledger=load_module('stage3_current_validation_ledger',Path(__file__).with_name('current_validation_ledger.py'))
    import profit_core
    allowed=frozenset([(0,'train','r101')]+[(0,'validation',c) for c in ['c205','c206','c207','c208']])
    scope=access.Scope('comparison-stage3-single-epoch50-validation',allowed,frozenset(['initialize','infer','warmup']))
    context=access.restricted_scope(scope);context.__enter__()
    original=profit_core.ProfitTask
    class GuardedTask(original):
        def __init__(self,case,*,fold,role,**kw):
            access.require_case(case,fold,role);access.require_operation('warmup' if role=='train' else 'infer');super().__init__(case,fold=fold,role=role,**kw)
        def initial(self):access.require_operation('initialize');return super().initial()
    profit_core.ProfitTask=GuardedTask
    from train_v2 import sha,dump
    from comparison_run06_runtime_r2 import policy_class
    from environment_v2 import task_for,rollout
    from timed_search import SearchClock
    from profit_search import BudgetExpired
    import importlib.metadata as md
    importing=time.perf_counter()-importing;cp=Path(a.checkpoint)
    review=json.loads((cp.parent/'training50_review.json').read_text());complete=json.loads((cp.parent/'training50_complete.json').read_text());plan=json.loads((cp.parent/'sealed_plan.json').read_text())
    data=torch.load(cp,map_location='cpu',weights_only=False)
    assert cp.name==plan['validation_checkpoint']=='epoch50.pt' and data['schema']=='comparison-run06-repair-v1' and data['recipe']=='encoding_unit_rms' and data['cursor']==11400 and data['method']==a.method
    assert review['passed'] and complete['passed'] and review['checkpoint_sha256']==complete['checkpoint_sha256']==sha(cp)
    for n,h in data['identity']['source'].items():assert sha(ROOT/n)==h,n
    for n,v in data['identity']['dependencies'].items():
        if v is not None:assert md.version(n)==v,n
    settings=json.loads(Path(a.configuration).read_text())
    assert settings==configuration(a.method,sha(cp),settings['source'],data['identity'])
    for n,h in settings['source'].items():assert sha(ROOT/n)==h,n
    receipt=ledger.check_receipt(a.receipt,settings,ledger=a.ledger_snapshot)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
    loading=time.perf_counter();policy=policy_class()(a.method,'encoding_unit_rms');policy.load_state_dict(data['model'],strict=True);policy.eval();loading=time.perf_counter()-loading
    cond=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)
    warming=time.perf_counter()
    with torch.no_grad():rollout(policy,task_for('r101',cond),starts=4,sample=False,diagnostic=False)
    warming=time.perf_counter()-warming
    dump(out/'identity.json',dict(settings=settings,receipt=receipt,load_s=loading,train_only_warmup_s=warming,import_s=importing,affinity=[a.cpu],command=[sys.executable,'-B',*sys.argv],formal_test_enabled=False))
    try:
        for case in ['c205','c206','c207','c208']:
            # A brand new instance/cache; input preparation starts the online clock.
            t0=time.perf_counter();utc=datetime.datetime.now(datetime.timezone.utc);task=task_for(case,cond,role='validation');clock=SearchClock(task,60)
            clock.start=t0;clock.deadline=t0+60;clock.utc=utc
            count=0;best=None;attempts=[]
            try:
                clock.initialize()
                with torch.no_grad():
                    while clock.elapsed()<60:
                        rr,ss,_,_=rollout(policy,task,starts=4,sample=count>0,encode=count==0 or a.method!='DeepACO',deadline=clock.deadline,diagnostic=False)
                        candidates=list(zip(rr,ss))
                        if a.method=='CaR':
                            for routes in rr:
                                if clock.elapsed()>=60:raise BudgetExpired()
                                ir,isc,_=policy.improve(task,routes)
                                if ir is not None:candidates.append((ir,isc))
                        for routes,score in candidates:
                            accepted=clock.offer(routes,count+1);elapsed=clock.elapsed();attempts.append(dict(score=score,accepted=accepted,completed_s=elapsed))
                            if elapsed<=60 and (best is None or score['net_benefit_U']>best['score']['net_benefit_U']):best=dict(routes=routes,score=score,completed_s=elapsed)
                        if a.method=='DeepACO':policy.update_pheromone(rr,ss)
                        count+=1
            except BudgetExpired:pass
            except Exception as e:clock.failure=type(e).__name__+': '+str(e)
            result=clock.finish(a.method,count,task=task.identity(),policy_best=best,attempts=attempts,checkpoint_sha256=sha(cp),configuration_id=receipt['configuration_id'],formal_test_enabled=False)
            result['selected_origin']='COMMON_ONLINE_INITIALIZER' if not clock.events or clock.events[-1]['iteration']==0 else 'EPOCH50_POLICY'
            result['eligible_primary_result']=bool(clock.events) and not clock.failure
            dump(out/(case+'.json'),result)
        dump(out/'validation_complete.json',dict(configuration_id=receipt['configuration_id'],formal_test_enabled=False))
    finally:context.__exit__(None,None,None)
if __name__=='__main__':main()
