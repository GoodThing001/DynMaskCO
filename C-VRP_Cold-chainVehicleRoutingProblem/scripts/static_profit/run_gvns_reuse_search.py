"""CPU-only paired comparison of exact-reuse GVNS and fixed references."""
import argparse
import copy
import datetime
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E
sys.path.insert(0,str(E/'scripts/static_profit'))
from experiment_scope import current_scope,restricted_scope,require_case,require_operation

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def solve(spec):
    require_case(spec['case'],0,'train');require_operation('search');require_operation('initialize')
    from profit_core import ProfitTask
    from timed_search import classical_search,single_cpu_guard
    from gvns_framework import canonical
    from gvns_framework_v2 import GVNS
    affinity=single_cpu_guard();load=time.perf_counter();task=ProfitTask(spec['case'],fold=0,role='train');loading=time.perf_counter()-load
    original_route=task.route;requests=[0];evals=dict(calls=0,feasible=0,infeasible=0,independent_audits=0)
    original_evaluate=task.evaluate
    def route(r):requests[0]+=1;return original_route(tuple(r))
    def evaluate(routes,*,audit=False):
        evals['calls']+=1
        try:value=original_evaluate(routes,audit=audit)
        except ValueError:evals['infeasible']+=1;raise
        evals['feasible']+=1;evals['independent_audits']+=int(audit);return value
    task.route,task.evaluate=route,evaluate;clock=time.perf_counter();utc=datetime.datetime.now(datetime.timezone.utc)
    if spec['method'] in ('gvns_reuse','gvns_v2'):
        from gvns_reuse_search import GVNS as ReuseGVNS
        engine=(ReuseGVNS(task,seed=spec['seed'],seconds=60,start=clock) if spec['method']=='gvns_reuse' else
                GVNS(lambda r:task.evaluate(r),lambda r:task.evaluate(r,audit=True),seed=spec['seed'],seconds=60,start=clock))
        best=engine.run(task.initial);end=time.perf_counter()-clock;closing_begin=time.perf_counter()
        final=task.evaluate(best.routes,audit=True) if best else None;closing=time.perf_counter()-closing_begin
        reuse=getattr(engine,'reuse',None)
        reuse_scans=getattr(engine,'reuse_scans',[])
        events=engine.history
        for event in events:event['completed_at_utc']=(utc+datetime.timedelta(seconds=event['elapsed_s'])).isoformat()
        result=dict(method=spec['method'],status=engine.terminated,failure=engine.failure,routes=best.routes if best else None,
            final=final,history=events,anytime={str(t):next((e for e in reversed(events) if e['elapsed_s']<=t),None) for t in (1,10,60)},
            reuse_stats=reuse,reuse_scans=reuse_scans,live_source_at_end=getattr(engine,'_context',None) is not None,
            stats=engine.stats,scans=engine.scans,transitions=engine.transitions,local_optima=engine.local_optima,
            states={name:dict(routes=s.routes,value=s.value) if s else None for name in ('current','shaken','descent','best') for s in (getattr(engine,name),)},
            iterations=engine.stats['outer_proposals'],timing=dict(budget_s=60,initialization_s=engine.initialization_s,
                search_finished_s=end,search_overrun_s=max(0,end-60),closing_audit_s=closing,total_measured_s=time.perf_counter()-clock),
            acceptance_identity='independent audited RVNS/VND/outer accepts in stats; shake steps are separate; best history independent',
            accepted_in_budget=engine.stats['rvns_accepts']+engine.stats['vnd_accepts']+engine.stats['outer_accepts'])
    else:
        # Pinned legacy search and acceptance remain unchanged. The wrapper only
        # observes independently validated best events and real oracle calls.
        result=classical_search(task,spec['method'],seconds=60,iterations=1000000,seed=spec['seed'])
        result['anytime']={k:v['incumbent'] for k,v in result['anytime'].items()}
        result.update(stats=None,scans=[],transitions=[],local_optima=[],states=None,
            accepted_in_budget=max(0,len(result['history'])-1),
            acceptance_identity='independently audited best-incumbent updates, not full ALNS working-acceptance count; legacy internals unchanged')
    result.update(spec=spec,task=task.identity(),fold=0,role='train',formal_experiment=False,cpu_affinity=affinity,
        problem_loading_outside_budget_s=loading,route_work=dict(route_requests=requests[0],**original_route.cache_info()._asdict()),
        solution_evaluations=evals,source_kind='SELF_IMPLEMENTED_GVNS_FRAMEWORK_ADAPTATION' if spec['method'] in ('gvns_reuse','gvns_v2') else 'UNCHANGED_FIXED_LEGACY_REFERENCE')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--cell',type=int,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    plan=json.loads(args.plan.read_text(encoding='utf-8'))
    assert sha(args.plan)==args.plan.with_suffix('.sha256').read_text().split()[0]
    assert plan['status']=='ACTIVE_TRAIN_PAIRED_COMPARISON_ONLY' and plan['protocol_id']=='GVNS-EXACT-REUSE-SEARCH-v1' and len(plan['runs'])==32
    spec=plan['runs'][args.cell];scope=current_scope()
    assert sha(Path(os.environ['STATIC_PROFIT_SCOPE_FILE']))==plan['access_sha256']
    assert scope.allowed==frozenset((0,'train',c) for c in plan['cases']) and scope.operations==frozenset({'initialize','search'}) and not scope.artifacts
    require_case(spec['case'],0,'train');require_operation('search')
    assert os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('JAX_PLATFORMS')=='cpu'
    for n,h in plan['native_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    if args.out.exists():raise ValueError('cell already exists; no rerun/overwrite')
    with restricted_scope(scope):
        from crossfold import Resources
        from profit_core import verify_research_freeze
        begin=time.perf_counter()
        with Resources() as resources:
            result=solve(spec);result['resources']=resources.report()
        import resource
        result.update(os_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
            plan_sha256=sha(args.plan),versions={n:md.version(n) for n in ('numpy','scipy','psutil')},
            cpu_model=Path('/proc/cpuinfo').read_text().split('model name')[1].split('\n')[0].strip(' :\t'),
            process_cell_elapsed_s=time.perf_counter()-begin,freeze=verify_research_freeze())
        args.out.parent.mkdir(parents=True,exist_ok=True);dump(args.out,result)
        print(json.dumps(dict(cell=args.cell,**spec,status=result['status'],failure=result['failure'],net_benefit_U=result['final']['net_benefit_U'] if result['final'] else None)),flush=True)
        if result['failure'] or not result['history'] or result['final'] is None:raise SystemExit(1)

if __name__=='__main__':main()
