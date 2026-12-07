"""One fresh-process, fixed-checkpoint, single-thread development solve."""
import argparse
import datetime as dt
import hashlib
import importlib.metadata as md
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import time
import traceback

METHODS=['ALNS','VNS','AttentionModel','POMO','DeepACO','CaR']


def dump(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m;spec.loader.exec_module(m);return m


def main():
    ap=argparse.ArgumentParser()
    for n in ['configuration','receipt','ledger-snapshot','case','out']:ap.add_argument('--'+n,required=True)
    ap.add_argument('--checkpoint');ap.add_argument('--cpu',type=int,required=True)
    a=ap.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    process_start=time.perf_counter()
    def phase(name,**extra):
        with (out/'stages.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(stage=name,elapsed_s=time.perf_counter()-process_start,utc=dt.datetime.now(dt.timezone.utc).isoformat(),**extra))+'\n');f.flush()
    phase('imports_start')
    try:
        os.environ.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1')
        for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
        import psutil
        psutil.Process().cpu_affinity([a.cpu])
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
        configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
        access=module('experiment_scope',Path(__file__).with_name('run10_scope.py'))
        ledger=module('run10_active_ledger',Path(__file__).with_name('run10_ledger.py'))
        import numpy as np
        import torch
        torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
        from profit_core import ProfitTask
        import timed_search
        from profit_search import BudgetExpired
        from train_v2 import sha,SCHEMA
        from run_dev72_clock import clock_type,semantic_check
        cfg=json.loads(Path(a.configuration).read_text());method=cfg['method'];seed=cfg['seed']
        assert method in METHODS and seed in [1000,1001,1002] and a.case in ['c205','c206','c207','c208']
        assert cfg['cpu_threads']==1 and cfg['seconds']==60. and cfg['backend']=='cpu'
        for n,h in cfg['source'].items():
            if sha(ROOT/n)!=h:raise ValueError('Runtime source mismatch: '+n)
        receipt=ledger.check_receipt(a.receipt,cfg,ledger=a.ledger_snapshot)
        clock_semantics=semantic_check(timed_search.SearchClock)
        original=ProfitTask
        class GuardedTask(original):
            def __init__(self,case,*,fold,role,**kwargs):
                access.require_case(case,fold,role)
                super().__init__(case,fold=fold,role=role,**kwargs)
        # Both older and current numerical snapshots receive the active allowlist.
        import profit_core
        profit_core.ProfitTask=GuardedTask
        policy=None;loading=warming=library_loading=0.;versions={}
        cond=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1)
        for package in ['numpy','torch','scipy','torch-geometric']:
            try:versions[package]=md.version(package)
            except md.PackageNotFoundError:versions[package]=None
        phase('imports_complete')
        import_s=time.perf_counter()-process_start
        if method not in ['ALNS','VNS']:
            from policy_v2 import Policy
            from environment_v2 import rollout
            cp=Path(a.checkpoint);loading_start=time.perf_counter()
            data=torch.load(cp,map_location='cpu',weights_only=False)
            review=json.loads((cp.parent/'training50_review.json').read_text())
            completed=json.loads((cp.parent/'training50_complete.json').read_text())
            assert cp.name=='epoch50.pt' and data['schema']==SCHEMA and data['cursor']==11400 and data['method']==method
            assert review['passed'] and completed['passed'] and sha(cp)==cfg['checkpoint_sha256']==review['checkpoint_sha256']==completed['checkpoint_sha256']
            assert ledger.key(data['identity'])==cfg['training_identity_sha256']
            for n,h in data['identity']['source'].items():
                if sha(ROOT/n)!=h:raise ValueError('Checkpoint numerical source mismatch: '+n)
            for n,v in data['identity']['dependencies'].items():
                if v is not None and md.version(n)!=v:raise ValueError('Checkpoint dependency mismatch: '+n)
            random.seed(1000);np.random.seed(1000);torch.manual_seed(1000)
            policy=Policy(method,torch.device('cpu'));policy.load_state_dict(data['model'],strict=True);policy.eval()
            loading=time.perf_counter()-loading_start
            phase('model_loaded',seconds=loading)
            with access.restricted_scope(access.Scope('run10-train-only-warmup',frozenset([(0,'train','r101')]),frozenset(['initialize','infer','warmup']))):
                warming_start=time.perf_counter();warm=GuardedTask('r101',fold=0,role='train',**cond)
                with torch.no_grad():rollout(policy,warm,starts=4,sample=False,diagnostic=False)
                warming=time.perf_counter()-warming_start
                del warm
            phase('train_warmup_complete',seconds=warming,case='r101')
        else:
            # Load the unchanged official library before the per-instance clock.
            library_start=time.perf_counter()
            if method=='ALNS':
                from profit_core import EXTENSION_ROOT
                sys.path.insert(0,str(EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
                import alns
                from alns.accept import SimulatedAnnealing
                from alns.select import RouletteWheel
            library_loading=time.perf_counter()-library_start
        # The real search stream starts AFTER construction/loading/train-only warmup.
        random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
        state=(random.getstate(),np.random.get_state(),torch.get_rng_state().clone())
        preview=dict(python=random.random(),numpy=float(np.random.random()),torch=float(torch.rand(())))
        random.setstate(state[0]);np.random.set_state(state[1]);torch.set_rng_state(state[2])
        rng_evidence=dict(seed=seed,python_hash_seed=os.environ.get('PYTHONHASHSEED'),preview_after_seed=preview,
            probe_state_restored=True,seed_applied_after_train_warmup=True,
            native_generator='numpy.default_rng(seed)' if method in ['ALNS','VNS'] else 'torch Categorical/native stochastic decoder; Python and NumPy also seeded')
        identity=dict(configuration=cfg,receipt=receipt,method=method,case=a.case,seed=seed,cpu=[a.cpu],
            import_s=import_s,model_load_s=loading,train_only_warmup_s=warming,library_load_s=library_loading,versions=versions,
            command=[sys.executable,'-B',*sys.argv],clock_semantics=clock_semantics,search_rng=rng_evidence,
            CUDA_VISIBLE_DEVICES=os.environ['CUDA_VISIBLE_DEVICES'],torch_threads=torch.get_num_threads(),
            torch_interop_threads=torch.get_num_interop_threads(),formal_test_enabled=False)
        dump(out/'identity.json',identity)
        phase('online_start')
        with access.restricted_scope(access.Scope('run10-one-validation-unit',frozenset([(0,'validation',a.case)]),frozenset(['initialize','infer','search']))):
            t0=time.perf_counter();utc=dt.datetime.now(dt.timezone.utc)
            task=GuardedTask(a.case,fold=0,role='validation',**cond)
            preparation_s=time.perf_counter()-t0
            if task.route.cache_info().currsize:raise ValueError('New unit has nonempty route cache before preparation')
            clock=clock_type(timed_search.SearchClock)(task,start=t0,utc=utc)
            iterations=0;attempts=[]
            if method in ['ALNS','VNS']:
                clock.candidate_source='CLASSICAL_SEARCH'
                constructor=timed_search.SearchClock
                timed_search.SearchClock=lambda *args,**kwargs:clock
                try:
                    result=timed_search.classical_search(task,method.lower(),seconds=max(1e-6,clock.deadline-time.perf_counter()),iterations=1000000,seed=seed)
                    iterations=result['iterations']
                finally:timed_search.SearchClock=constructor
                if clock.failure and ('independent net-benefit audit mismatch' in clock.failure or 'ScopeViolation' in clock.failure):
                    raise ValueError(clock.failure)
            else:
                try:
                    clock.initialize()
                    with torch.no_grad():
                        while clock.elapsed()<60:
                            rr,ss,_,_=rollout(policy,task,starts=4,sample=iterations>0,encode=iterations==0 or method!='DeepACO',deadline=clock.deadline,diagnostic=False)
                            candidates=[(r,s,'MODEL_CONSTRUCTION') for r,s in zip(rr,ss)]
                            if method=='CaR':
                                for routes in rr:
                                    if clock.elapsed()>=60:raise BudgetExpired()
                                    ir,isc,_=policy.improve(task,routes)
                                    if ir is not None:candidates.append((ir,isc,'MODEL_NATIVE_IMPROVEMENT'))
                            for routes,score,source in candidates:
                                clock.candidate_source=source;accepted=clock.offer(routes,iterations+1)
                                attempts.append(dict(clock.last_candidate,accepted=accepted))
                            if method=='DeepACO':policy.update_pheromone(rr,ss)
                            iterations+=1
                except BudgetExpired:pass
                except Exception as e:
                    if isinstance(e,access.ScopeViolation) or 'independent net-benefit audit mismatch' in str(e):raise
                    clock.failure=type(e).__name__+': '+str(e)
                result=clock.finish(method,iterations,attempts=attempts)
            result.update(method=method,case=a.case,seed=seed,configuration_id=receipt['configuration_id'],
                checkpoint_sha256=cfg['checkpoint_sha256'],task=task.identity(),input_preparation_s=preparation_s,
                policy_best=clock.model_best if policy is not None else None,
                policy_best_status='NOT_APPLICABLE_CLASSICAL' if policy is None else 'VALID' if clock.model_best else 'NO_IN_BUDGET_MODEL_SOLUTION',
                selected_origin=clock.events[-1]['source'] if clock.events else 'NO_IN_BUDGET_SOLUTION',
                fallback=bool(clock.events and clock.events[-1]['iteration']==0),
                eligible_primary_result=bool(clock.events) and not clock.failure,formal_test_enabled=False)
            result['timing']['budget_s']=60.
            result['timing'].update(input_preparation_included=True,online_start_utc=utc.isoformat(),
                original_route_cache_size_at_start=0,model_loading_and_train_warmup_excluded=True)
            if clock.events and abs(result['final']['net_benefit_U']-clock.events[-1]['score']['net_benefit_U'])>1e-7:
                raise ValueError('Independent closing audit differs from accepted incumbent')
            dump(out/'result.json',result)
            phase('unit_complete',status=result['status'],eligible=result['eligible_primary_result'])
        dump(out/'unit_complete.json',dict(elapsed_s=time.perf_counter()-process_start,status=result['status']))
        return 0
    except BaseException as e:
        dump(out/'common_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),elapsed_s=time.perf_counter()-process_start))
        return 70


if __name__=='__main__':sys.exit(main())
