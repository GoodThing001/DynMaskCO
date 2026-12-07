"""Fixed archived N1 replay only. No initialization, trajectory feedback or search.

register -> profile -> (separately reviewed optimization) -> compare -> seal.
Every phase refuses to overwrite its existing receipt.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time
from contextlib import ExitStack
from unittest.mock import patch
import zipfile

for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E, WORKSPACE_ROOT as ROOT, configure_imports
configure_imports(('static_profit',))
from experiment_scope import Scope, restricted_scope
from profit_core import ProfitTask, verify_research_freeze
from gvns_framework import canonical, syntactic_moves, neighborhood

O=E/'results/static_delivery/gvns_replay_profile_20261022'
V=E/'results/static_delivery/gvns_qualification_v2_20261022'
A=E/'results/static_delivery/algorithm_mechanism_archives/gvns_train_qualification_v2'
CASES=('r101','r201','rc101','rc201')
POLICY=E/'configs/static_delivery/gvns_replay_access_v1.json'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def encoded(x):return json.dumps(x,separators=(',',':'),allow_nan=False).encode()
def objsha(x):return hashlib.sha256(encoded(x)).hexdigest()
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def blocked(*a,**k):raise RuntimeError('REPLAY ONLY: new initialization/search/training forbidden')

def register():
    if O.exists():raise ValueError('replay directory exists: registration cannot be replaced')
    plan=read(E/'configs/static_delivery/gvns_qualification_execution_v2.json')
    allowed=set(CASES);selected=[]
    # Selection is independent of objective values: first complete N1, each case/seed.
    for i,spec in enumerate(plan['runs']):
        if spec['method']!='gvns':continue
        if spec['case'] not in allowed or spec['seed'] not in (1000,1001):raise ValueError('scope')
        p=V/f'remote/gvns02p2/outputs/qualification/cell_{i:02d}.json'
        raw=read(p);assert raw['spec']==spec
        j,s=next((j,s) for j,s in enumerate(raw['scans']) if s['complete'] and s['neighborhood']=='relocate')
        assert raw['task']['fold']==0 and raw['task']['role']=='train'
        routes=canonical(s['source_routes'])
        selected.append(dict(cell=i,case=spec['case'],seed=spec['seed'],scan_index=j,
            file=str(p.relative_to(E)).replace('\\','/'),file_sha256=sha(p),
            routes=routes,source_sha256=objsha(routes),scan_counts={k:s[k] for k in ('syntactic','unique','noops','duplicates')},
            archived_best_neighbor=s['best_neighbor_routes'],archived_best_U=s['best_neighbor_U']))
    assert len(selected)==8
    protected=read(V/'protected_before.json')
    for tree in (V,A):
        for p in tree.rglob('*'):
            if p.is_file():protected[str(p.relative_to(ROOT)).replace('\\','/')]=sha(p)
    for p in (ROOT/'AGENTS.md',E/'scripts/static_profit/profit_core.py',E/'scripts/static_profit/gvns_framework.py',
              E/'scripts/static_profit/gvns_framework_v2.py',E/'scripts/static_profit/gvns_deadline_guard.py',
              E/'scripts/static_profit/experiment_scope.py',E/'tools/preflight_publication_model_v1.py',
              E/'comparisons/static_coldchain/adapters/publication_model_v1.py',
              E/'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
              E/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json'):
        protected[str(p.relative_to(ROOT)).replace('\\','/')]=sha(p)
    O.mkdir(parents=True)
    write(O/'protected_before.json',protected)
    policy=dict(schema='static-profit-scope-v1',status='ACTIVE_ACCESS_POLICY',scope_id='GVNS-N1-ARCHIVED-REPLAY-v1',
                allowed=[dict(case=c,fold=0,role='train') for c in CASES],operations=[],artifacts=[])
    write(POLICY,policy)
    write(O/'registration.json',dict(protocol='GVNS-N1-ARCHIVED-ENGINEERING-v1',selected=selected,
        selection='first completed relocate scan in each of the eight registered GVNS cells, no objective-based selection',
        scope_sha256=sha(POLICY),no_feedback=True,new_searches=0,new_validation=0,
        base_fold0_used=12,vns_parent_used=4,WM='STOP',m1='STOP',monitor='PAUSED',
        timings=dict(profile='one cold and immediately following hot fixed-list pass per source; capacity probe is separate non-additive work on actual misses',
            comparison='two cold/hot pairs per source, AB then BA; both actual 30000-entry LRU; source setup and proof issuance included separately and in end-to-end totals',
            audit='all feasible fixed candidates independently audited outside throughput timing; no candidate feeds back',
            limit_seconds=3600,threads=1,gpu=False),
        decision=dict(tolerance_U=1e-7,reporting_tolerance_U=1e-6,strict_best='value > best+EPS; exact-equal neighbor ties lexicographic',
            unchanged=['neighborhood order','best improvement','restart','shake','acceptance','parameters','EPS','hard constraints','late-candidate handling']),
        artifact_generator_sha256=sha(E/'scripts/static_profit/gvns_framework.py'),tool_registration_sha256=sha(__file__)))
    print(json.dumps(dict(status='REGISTERED_8_ARCHIVED_N1_STATES',path=str(O))))

def load_plan():
    plan=read(O/'registration.json');assert sha(POLICY)==plan['scope_sha256']
    for name,h in read(O/'protected_before.json').items():assert sha(ROOT/name)==h,name
    for name,h in read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json').items():assert sha(ROOT/name)==h,name
    for name,h in read(E/'configs/static_delivery/gvns_qualification_execution_v2.json')['native_sha256'].items():assert sha(E/'scripts/static_profit'/name)==h,name
    verify_research_freeze()
    for s in plan['selected']:
        assert (0,'train',s['case']) in Scope.from_dict(read(POLICY)).allowed
        assert sha(E/s['file'])==s['file_sha256'] and objsha(s['routes'])==s['source_sha256']
    return plan

def resource():
    import psutil
    p=psutil.Process();available=p.cpu_affinity();usage=psutil.cpu_percent(interval=1,percpu=True)
    core=min(available,key=lambda n:(usage[n],n));p.cpu_affinity([core])
    try:disk=dict(free_bytes=psutil.disk_usage(str(ROOT)).free)
    except Exception as exc:disk=dict(status='UNAVAILABLE',error=repr(exc))
    return dict(platform=platform.platform(),python=sys.version,cpu=platform.processor(),affinity=p.cpu_affinity(),
        prior_affinity=available,selected_core_usage_pct=usage[core],ram_available_bytes=psutil.virtual_memory().available,
        disk=disk,threads_environment={k:os.environ[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},
        gpu_used=False,pid=os.getpid(),psutil=psutil.__version__)

def tripwires(stack):
    import gvns_framework,gvns_framework_v2,preflight_publication_model_v1,profit_core
    for cls in (gvns_framework.GVNS,gvns_framework_v2.GVNS):
        for name in ('run','vnd','shake'):
            if hasattr(cls,name):stack.enter_context(patch.object(cls,name,blocked))
    stack.enter_context(patch.object(ProfitTask,'initial',blocked))
    for module in (profit_core,preflight_publication_model_v1):
        stack.enter_context(patch.object(module,'nearest_neighbour_witness',blocked))

def candidates(source):
    t=time.perf_counter();raw=list(syntactic_moves(source,'relocate'));generation=time.perf_counter()-t
    t=time.perf_counter();values=[];seen=set();noops=duplicates=0
    for r in raw:
        v=canonical(r)
        if v==source:noops+=1;continue
        if v in seen:duplicates+=1;continue
        seen.add(v);values.append(v)
    norm=time.perf_counter()-t
    assert values==list(neighborhood(source,'relocate'))
    return values,dict(generation_s=generation,normalization_dedup_s=norm,syntactic=len(raw),unique=len(values),noops=noops,duplicates=duplicates,candidate_order_sha256=objsha(values))

def measured_reference(task,routes,totals):
    # Same operations/order as frozen ProfitTask.evaluate; verified against it below.
    t=time.perf_counter();routes=tuple(tuple(r) for r in routes)
    if not routes or len(routes)>100 or any(not r for r in routes):raise ValueError('invalid route count/empty route')
    totals['normalization_s']+=time.perf_counter()-t
    t=time.perf_counter();coverage=[i for r in routes for i in r]
    if any(type(i) is not int for i in coverage) or sorted(coverage)!=list(range(1,101)):raise ValueError('coverage')
    totals['coverage_s']+=time.perf_counter()-t
    t=time.perf_counter();scores=[task.route(r) for r in routes]
    totals['route_inclusive_capacity_s']+=time.perf_counter()-t
    t=time.perf_counter();feasible=all(r.feasible for r in scores)
    totals['feasibility_s']+=time.perf_counter()-t
    if not feasible:raise ValueError('infeasible')
    t=time.perf_counter();benefit=math.fsum(r.net_benefit for r in scores)
    nominal=task.model.price*sum(row[3] for row in task.ins['nodes'])
    answer=dict(net_benefit_U=benefit,equivalent_loss_cost_U=nominal-benefit,
        quality_loss_value_U=math.fsum(r.quality_loss_value for r in scores),distance_km=math.fsum(r.distance for r in scores),
        refrigeration_cost_U=math.fsum(r.refrigeration_cost for r in scores),used_vehicles=len(routes),
        minimum_quality=min(r.min_quality for r in scores),independently_audited=False)
    totals['summation_s']+=time.perf_counter()-t
    return answer

def attempt(fn,r):
    try:return fn(r)
    except ValueError as e:
        from experiment_scope import ScopeViolation
        if isinstance(e,ScopeViolation):raise
        return None

def profile():
    from functools import lru_cache
    plan=load_plan();res=resource();rows=[];start=time.perf_counter()
    with ExitStack() as stack:
        tripwires(stack);stack.enter_context(restricted_scope(Scope.from_dict(read(POLICY))))
        for spec in plan['selected']:
            source=canonical(spec['routes']);values,gen=candidates(source)
            assert {k:gen[k] for k in spec['scan_counts']}==spec['scan_counts']
            task=ProfitTask(spec['case'],fold=0,role='train');t=time.perf_counter();task.evaluate(source,audit=True);setup=time.perf_counter()-t
            misses=[]
            def miss(route):misses.append(route);return task.model.route(route)
            task.route=lru_cache(maxsize=30000)(miss)
            for cache in ('cold','hot'):
                before=task.route.cache_info();miss_start=len(misses)
                phases={k:0.0 for k in ('normalization_s','coverage_s','route_inclusive_capacity_s','feasibility_s','summation_s')}
                t=time.perf_counter();results=[attempt(lambda r:measured_reference(task,r,phases),r) for r in values];elapsed=time.perf_counter()-t
                after=task.route.cache_info();t=time.perf_counter()
                # A separate capacity-only probe on exactly the actual cache-miss keys.
                # Non-additive: frozen route inclusive timing above already contains this check.
                capacity_failed=sum(sum(task.ins['nodes'][i][3] for i in r)>task.c['routing']['capacity_kg']+1e-7 for r in misses[miss_start:])
                cap=time.perf_counter()-t
                t=time.perf_counter();audited=0
                for r,score in zip(values,results):
                    ref=attempt(task.evaluate,r);assert ref==score
                    if score is not None:
                        audited_score=task.evaluate(r,audit=True);assert abs(audited_score['net_benefit_U']-score['net_benefit_U'])<=1e-7;audited+=1
                audit_seconds=time.perf_counter()-t
                row=dict(cell=spec['cell'],case=spec['case'],seed=spec['seed'],cache=cache,**gen,**phases,
                    measured_pass_s=elapsed,source_audit_setup_s=setup,cache_misses=after.misses-before.misses,cache_hits=after.hits-before.hits,
                    feasible=sum(s is not None for s in results),capacity_probe_nonadditive_s=cap,capacity_failed_misses=capacity_failed,
                    independent_audit_and_reference_check_s=audit_seconds,independent_audits=audited)
                rows.append(row)
                print(json.dumps({k:row[k] for k in ('cell','case','cache','unique','measured_pass_s','cache_misses','feasible')}),flush=True)
            if time.perf_counter()-start>plan['timings']['limit_seconds']:raise RuntimeError('protection limit')
    write(O/'profile.json',dict(resources=res,rows=rows,total_s=time.perf_counter()-start,freeze=verify_research_freeze(),search_calls=0,initialization_calls=0))

def independent_components(task,routes):
    """Fresh routes + frozen independent backward/forward audit + money rebuild."""
    from preflight_publication_model_v1 import independent_audit
    scores=[task.model.route(r) for r in routes]  # uncached; independent of both replay caches
    if not all(r.feasible for r in scores):raise AssertionError('independent infeasible')
    independent_U=independent_audit(task.model,scores,True)
    c=task.c;rows=task.ins['nodes'];q=c['quality'];p=q['profiles'][task.model.profile]
    rate=p['k_ref_per_s']*60*math.exp(p['Ea_J_per_mol']/q['R_J_per_mol_K']*(1/q['T_ref_K']-1/q['T_cabin_K']))
    wall=c['money']['refrigeration']
    cold_rate=wall['conductivity_W_per_m_K']*wall['surface_m2']/wall['wall_m']*(q['T_ambient_K']-q['T_cabin_K'])*wall['coefficient_U_per_W_min']
    losses=[];distances=[];colds=[];benefits=[];minimums=[]
    for scored in scores:
        previous=0;clock=scored.departure;distance=value=0.;minimum=1.
        for i,stop in zip(scored.route,scored.stops):
            arc=math.hypot(rows[i][1]-rows[previous][1],rows[i][2]-rows[previous][2]);distance+=arc
            arrival=clock+arc/c['routing']['speed_km_per_min'];start=max(arrival,rows[i][4]);clock=start+rows[i][6]
            retained=1-rate*(clock-scored.departure);minimum=min(minimum,retained)
            assert abs(arrival-stop['arrival'])<=1e-7 and abs(start-stop['start'])<=1e-7
            assert abs((start-arrival)-stop['wait'])<=1e-7
            value+=rows[i][3]*c['money']['reference_value_U_per_kg']*retained;previous=i
        arc=math.hypot(rows[previous][1]-rows[0][1],rows[previous][2]-rows[0][2]);distance+=arc;clock+=arc/c['routing']['speed_km_per_min']
        assert abs(clock-scored.returned)<=1e-7
        cold=cold_rate*(clock-scored.departure);nominal=c['money']['reference_value_U_per_kg']*sum(rows[i][3] for i in scored.route)
        losses.append(nominal-value);distances.append(distance);colds.append(cold);minimums.append(minimum)
        benefits.append(value-distance*c['money']['distance_U_per_km']-cold)
    U=math.fsum(benefits);assert abs(U-independent_U)<=1e-7
    return dict(net_benefit_U=U,equivalent_loss_cost_U=task.model.price*sum(r[3] for r in rows)-U,
        quality_loss_value_U=math.fsum(losses),distance_km=math.fsum(distances),refrigeration_cost_U=math.fsum(colds),
        used_vehicles=len(routes),minimum_quality=min(minimums),independently_audited=True)

def best_neighbor(values,scores):
    best=None
    for routes,score in zip(values,scores):
        if score is None:continue
        u=score['net_benefit_U']
        if best is None or u>best[0] or (u==best[0] and routes<best[1]):best=(u,routes)
    return best

def compare():
    from gvns_replay_reuse import SourceReuse
    plan=load_plan();tests=read(O/'tests_verified_final/result.json');assert tests['errors']==tests['failures']==0
    pins={str(p.relative_to(E)).replace('\\','/'):sha(p) for p in
          (Path(__file__),E/'scripts/static_profit/gvns_replay_reuse.py',E/'scripts/tests/test_gvns_replay_reuse.py',E/'tools/test_gvns_replay_datafree.py')}
    write(O/'comparison_source_lock.json',dict(source_sha256=pins,profile_sha256=sha(O/'profile.json'),decision_sha256=sha(O/'optimization_decision.json')))
    res=resource();start=time.perf_counter();rows=[];equivalence=[];audit_count=0
    output=O/'candidate_equivalence.jsonl'
    with ExitStack() as stack,output.open('x',encoding='utf-8') as out:
        tripwires(stack);stack.enter_context(restricted_scope(Scope.from_dict(read(POLICY))))
        for spec in plan['selected']:
            source=canonical(spec['routes']);reference_values,gen=candidates(source);old_reference=None
            max_diff={};audited=0
            for repeat in (0,1):
                order=('old','reuse') if repeat==0 else ('reuse','old')
                pair={}
                for method in order:
                    t=time.perf_counter();task=ProfitTask(spec['case'],fold=0,role='train');loading=time.perf_counter()-t
                    t=time.perf_counter()
                    if method=='old':
                        task.evaluate(source,audit=True);setup=time.perf_counter()-t
                        t=time.perf_counter();count={};items=list(neighborhood(source,'relocate',count));generation=time.perf_counter()-t
                        assert items==reference_values;fn=task.evaluate;task.route.cache_clear();cache_fn=task.route
                    else:
                        oracle=SourceReuse(task,source);setup=time.perf_counter()-t
                        t=time.perf_counter();count={};items=list(oracle.neighbors(count));generation=time.perf_counter()-t
                        assert [p.routes for p in items]==reference_values;fn=oracle.evaluate;cache_fn=oracle._changed
                    assert count==spec['scan_counts']
                    for cache in ('cold','hot'):
                        before=cache_fn.cache_info();requests=0 if method=='old' else oracle.route_requests
                        reused=0 if method=='old' else oracle.reused_routes
                        t=time.perf_counter();scores=[attempt(fn,item) for item in items];elapsed=time.perf_counter()-t
                        after=cache_fn.cache_info()
                        if old_reference is None and method=='old':old_reference=scores
                        pair[(method,cache)]=scores
                        row=dict(cell=spec['cell'],case=spec['case'],seed=spec['seed'],repeat=repeat,method=method,cache=cache,
                            candidates=len(items),feasible=sum(s is not None for s in scores),loading_s=loading,source_audit_setup_s=setup,
                            generation_and_proofs_s=generation,evaluation_s=elapsed,throughput_per_s=len(items)/elapsed,
                            end_to_end_without_loading_s=setup+generation+elapsed,cache_misses=after.misses-before.misses,cache_hits=after.hits-before.hits,
                            route_requests=sum(len(r) for r in reference_values) if method=='old' else oracle.route_requests-requests,
                            unchanged_route_reuses=0 if method=='old' else oracle.reused_routes-reused,
                            score_sha256=objsha(scores),candidate_order_sha256=gen['candidate_order_sha256'])
                        rows.append(row)
                        print(json.dumps({k:row[k] for k in ('cell','repeat','method','cache','evaluation_s','cache_misses')}),flush=True)
                for cache in ('cold','hot'):
                    old=pair[('old',cache)];new=pair[('reuse',cache)]
                    assert len(old)==len(new)==len(reference_values)
                    for a,b in zip(old,new):
                        assert (a is None)==(b is None)
                        if a is None:continue
                        for k,v in a.items():
                            if k=='independently_audited':assert b[k]==v;continue
                            delta=abs(v-b[k]);max_diff[k]=max(max_diff.get(k,0.),delta)
                            assert delta<=1e-7,(k,delta)
                    assert best_neighbor(reference_values,old)==best_neighbor(reference_values,new)
            # No timing or selection feedback. Audit every feasible member once.
            t=time.perf_counter();old_best=best_neighbor(reference_values,old_reference)
            assert old_best[1]==canonical(spec['archived_best_neighbor']) and abs(old_best[0]-spec['archived_best_U'])<=1e-7
            audit_task=ProfitTask(spec['case'],fold=0,role='train')
            for i,(routes,score) in enumerate(zip(reference_values,old_reference)):
                independent=None
                if score is not None:
                    independent=independent_components(audit_task,routes);audited+=1
                    for k,v in score.items():
                        if k=='independently_audited':continue
                        delta=abs(v-independent[k]);assert delta<=1e-7,(spec['case'],i,k,delta)
                        max_diff['independent_'+k]=max(max_diff.get('independent_'+k,0.),delta)
                out.write(json.dumps(dict(cell=spec['cell'],index=i,routes=routes,reference=score,independent=independent),separators=(',',':'))+'\n')
            audit_s=time.perf_counter()-t;audit_count+=audited
            equivalence.append(dict(cell=spec['cell'],case=spec['case'],seed=spec['seed'],candidates=len(reference_values),independent_audits=audited,
                max_difference=max_diff,best_routes=old_best[1],best_U=old_best[0],matches_archived_neighbor=True,
                independent_audit_s=audit_s,candidate_order_sha256=gen['candidate_order_sha256']))
            if time.perf_counter()-start>plan['timings']['limit_seconds']:raise RuntimeError('protection limit')
    write(O/'comparison.json',dict(resources=res,rows=rows,equivalence=equivalence,total_s=time.perf_counter()-start,
        independent_audits=audit_count,status='PASS_FIXED_N1_EQUIVALENCE_ONLY',freeze=verify_research_freeze(),
        search_calls=0,initialization_calls=0,baseline_or_engine_integration=False))

ARCHIVE=E/'results/static_delivery/algorithm_engineering_archives/gvns_n1_replay_v1'

def tab(headers,rows):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,r))+'|' for r in rows])+'\n'

def seal():
    plan=load_plan();c=read(O/'comparison.json');p=read(O/'profile.json')
    assert c['status']=='PASS_FIXED_N1_EQUIVALENCE_ONLY'
    tests=read(O/'tests_verified_final/result.json');assert tests['tests']==80 and tests['errors']==tests['failures']==0
    source_lock=read(O/'comparison_source_lock.json')['source_sha256']
    for name,h in source_lock.items():assert sha(O/'source_snapshot'/Path(name).name)==h
    phases=('normalization_s','coverage_s','route_inclusive_capacity_s','feasibility_s','summation_s')
    summary={}
    for cache in ('cold','hot'):
        group={m:[r for r in c['rows'] if r['cache']==cache and r['method']==m] for m in ('old','reuse')}
        old=sum(r['evaluation_s'] for r in group['old']);new=sum(r['evaluation_s'] for r in group['reuse'])
        old_total=sum(r['end_to_end_without_loading_s'] for r in group['old']);new_total=sum(r['end_to_end_without_loading_s'] for r in group['reuse'])
        ratios=[a['evaluation_s']/b['evaluation_s'] for a,b in zip(group['old'],group['reuse'])]
        summary[cache]=dict(old_evaluation_s=old,new_evaluation_s=new,evaluation_speedup=old/new,
            old_total_s=old_total,new_total_s=new_total,total_speedup=old_total/new_total,
            minimum_pair_speedup=min(ratios),maximum_pair_speedup=max(ratios),
            old_cache_misses=sum(r['cache_misses'] for r in group['old']),new_cache_misses=sum(r['cache_misses'] for r in group['reuse']),
            old_route_requests=sum(r['route_requests'] for r in group['old']),new_route_requests=sum(r['route_requests'] for r in group['reuse']))
    record=dict(status='PASS_ENGINEERING_FIXED_N1_REPLAY_ONLY',source_states=8,candidates=sum(r['candidates'] for r in c['equivalence']),
        independently_audited_feasible=c['independent_audits'],all_old_new_score_differences_zero=True,summary=summary,
        protected_files_unchanged=len(read(O/'protected_before.json')),freeze=verify_research_freeze(),
        readonly_sources_unchanged=len(read(E/'results/static_delivery/alns_mechanism_20261021/readonly_before.json')),
        tests=tests['tests'],search_integration=False,new_searches=0,new_validation=0,
        vns_parent_used=4,vns_parent_remaining=8,maskco_fold0_used=12,WM='STOP',m1='STOP',monitor='PAUSED',formal_test_open=False,
        next_60s_matrix_authorized=False,strong_baseline_qualified=False,previous_v2_conclusion_unchanged=True)
    write(O/'engineering_verdict.json',record)
    text=['# GVNS封存N1轨迹回放：耗时与语义保持工程核验v1\n',
      '**固定N1候选的等价核验通过；只确认回放吞吐提速，未启动任何新路由搜索。v2机制资格通过、性能较弱和未获强基线资格的结论不变。**\n',
      '## 范围、选择与身份\n',
      '登记registration.json先于测量创建：按v2登记顺序，四例r101/r201/rc101/rc201、开发种子1000/1001各取首个完整N1扫描，共8个源状态，均为fold0/train；不按净效益挑选。固定源状态、原JSON、源路线和生成器SHA均已锁定。新访问策略operations=[]、无教师/权重权限；初始化、GVNS.run/vnd/shake和在线近邻入口设置拒绝探针。只展开封存语法生成器，不接受候选反馈，不产生新搜索轨迹。\n',
      f"总计{record['candidates']:,}个有序唯一候选，其中{record['independently_audited_feasible']:,}个完整可行候选逐件独立重算；其余为真实不可行，未补0。每个源状态旧/新、冷/热各两轮，预登记AB/BA顺序；冷与热结果全部保留。\n",
      '实现仅新增scripts/static_profit/gvns_replay_reuse.py的SourceReuse，未替换或接入封存GVNS执行器，也未修改冻结评价器、物理模型或第三方代码。后续如接入搜索，需要单独核验生命周期/预算内证明开销并另行登记，不把本轮当成新60秒成绩。\n',
      '## 剖析\n',
      '以下是带逐段时钟的参考实现分解，单位秒，不能直接当作无插桩吞吐。route项包含原容量检查；容量另对实际miss路线运行同一求和/阈值表达式作为单独探针，其耗时不与route重复相加。\n']
    labels=['冷/热','输入规范化','覆盖','路线含容量','可行性归约','求和','候选评价总计','容量单独探针（不相加）','独立审计＋参照复核']
    text.append(tab(labels,[[cache]+[f"{sum(r[k] for r in p['rows'] if r['cache']==cache):.6f}" for k in phases+('measured_pass_s','capacity_probe_nonadditive_s','independent_audit_and_reference_check_s')] for cache in ('cold','hot')]))
    first=[r for r in p['rows'] if r['cache']=='cold']
    text.append(f"另计8个源状态候选生成{sum(r['generation_s'] for r in first):.6f}s、规范化/去重{sum(r['normalization_dedup_s'] for r in first):.6f}s（每个固定列表只算一次）。覆盖检查占候选评价总计{100*sum(r['coverage_s'] for r in p['rows'])/sum(r['measured_pass_s'] for r in p['rows']):.2f}%，支持验证生成器证明与未变路线复用。没有据此尝试其他参数或邻域。\n")
    text.append('剖析阶段的hot在同列表完整审计/复核之后执行，复核也访问LRU，属于测量顺序的小偏差；真实hot miss为0。下方独立无插桩吞吐比较严格冷→热相接、AB/BA平衡，不采用剖析分解作为速度结论。容量探针是工作表达式的额外测量，不是从冻结函数逐行无扰提取出的独占时间。\n')
    text.append('## 优化、证明与回退\n')
    text.append('每个源状态先完整严格评价和独立审计。封存N1生成器从这个已证覆盖状态移除一个客户并插入一次；规范化仅删空路径及排序，不改变路线方向。因此只有该生成器直接签发、仍在该SourceReuse对象身份集合中的不可变证明对象可走快速路径。未证明的原始路线、外来/重建证明都回退ProfitTask.evaluate，完整覆盖/容量/时窗/品质/回仓检查保留。证明不是可序列化的信任标记，也不把任务范围守卫当OS安全沙箱。\n')
    text.append('未变路线使用私有不可变分值快照；变化路线使用独立30000项LRU和冻结严格model.route，未跳过容量/连续等待/完成品质等物理检查。所有金额依然按规范路线顺序math.fsum；不使用减旧加新的浮点增量，也不反转有向路线。去重、顺序、精确平分和EPS均保持。源模型按协议必须不变；此私有副本/证书生命周期仅核验固定源状态，不宣称任意可变Python对象或恶意篡改安全。\n')
    text.append('## 无插桩吞吐（含全部重复和负项）\n')
    text.append(tab(['缓存','旧评价s','新评价s','评价倍数','旧初始化＋生成＋评价s','新初始化＋证明＋评价s','含准备倍数','逐对倍数范围'],
        [[k]+[f"{summary[k][n]:.6f}" for n in ('old_evaluation_s','new_evaluation_s','evaluation_speedup','old_total_s','new_total_s','total_speedup')]+[f"{summary[k]['minimum_pair_speedup']:.3f}—{summary[k]['maximum_pair_speedup']:.3f}"] for k in ('cold','hot')]))
    text.append(tab(['缓存','旧route请求','新变化route请求','旧miss','新miss'],[[k]+[summary[k][n] for n in ('old_route_requests','new_route_requests','old_cache_misses','new_cache_misses')] for k in ('cold','hot')]))
    text.append('“含准备”在每个冷/热口径都计入一次对应源状态完整审计/私有副本准备和候选生成/证明；不是把cold和hot两个含准备总数直接相加。加载另见comparison.json.loading_s；独立逐候选审计另列，未计入评价内核吞吐。旧cold刻意清空候选LRU（连源路线缓存一起清空），新cold的变化路线LRU为空但保留已支付准备成本的源路线不可变快照，因此miss差额主要是源路线数；hot均0miss。该缓存定义与额外证明/快照存储必须随速度同时披露。\n')
    text.append(tab(['实例','种子','候选','可行逐件审计','旧新最大差','封存最好邻居一致','独立审计s'],
        [[r['case'],r['seed'],r['candidates'],r['independent_audits'],max(r['max_difference'].values()),r['matches_archived_neighbor'],f"{r['independent_audit_s']:.6f}"] for r in c['equivalence']]))
    text.append('所有旧新可行判定、U/等价损失/品质损失/距离/制冷/车辆数/最小品质与最好邻居都相同，本次最大绝对差0；全部独立重算的覆盖、容量、后向发车/连续等待、完成品质、回仓和金额亦通过1e-7严格差额标准（报告允许1e-6），没有解释不清的决策差异。逐候选数据candidate_equivalence.jsonl；每轮计时、实际miss、独立缓存和分值/顺序SHA见comparison.json。\n')
    text.append('## 资源、测试及保留的失败\n')
    text.append(f"冻结72项、{record['readonly_sources_unchanged']}项只读源码、575项历史保护清单及v2全部登记原生源码SHA复查通过。哈希完整性读取不解析其他角色实例；实际回放只构造授权四例。\n")
    text.append(f"本地Windows CPU，{c['resources']['cpu']}，Python{sys.version.split()[0]}；单进程绑定逻辑核{c['resources']['affinity']}，线程环境均1，不导入/使用GPU。剖析进程绑定核{p['resources']['affinity']}；两个阶段在不同时间先后运行，同一阶段AB/BA比较硬件相同。RAM可用约{c['resources']['ram_available_bytes']/2**30:.2f}GiB；硬件非独占，未做多机统计推断。剖析总实测{p['total_s']:.6f}s，对照及独立重算总实测{c['total_s']:.6f}s；加载/准备/收尾细项见JSON，不等同60秒求解。\n")
    text.append('80项显式白名单数据无关测试通过，包括旧v2扫描/空邻域/迟到/局部最优边界及新增覆盖证明、外来证明回退、对象别名/缓存独立、审计恰好截止/迟到/未完成、读取前范围拒绝。未运行通用discover。最初两版mock断言选择了N1无法生成或不可行/跨路线的token组合，分别2个ERROR、1个ERROR＋1个FAIL；修正的是mock选择，非算法，原日志和测试源码保留于tests/及tests_verified/。一次psutil Windows磁盘探针在回放前报SystemError，原退出1和资源失败记录保留；降级为明确UNAVAILABLE元数据，CPU准入和矩阵未变。后续PowerShell磁盘快照成功，CIM处理器查询拒绝亦保留。\n')
    text.append('## 结论和限制\n')
    text.append('已有证据：这8个已见训练状态的固定N1候选可以等价地减少重复覆盖检查和未变路线查询，并提升回放吞吐。解释假设：真实60秒搜索可能因更高吞吐改善净效益；尚未验证，禁止作为结论。N2—N4没有真实下降轨迹的限制原样保留，N1回放不补其资格证据。冻结GVNS的邻域顺序、best-improvement、重启、shake、接受和所有参数未改。\n')
    text.append('下一步仍须本轮审查、搜索集成及其数据无关测试、单独预登记资源/矩阵/截止成本后才可决定是否运行新的60秒矩阵；本轮未授权也未执行。吞吐不构成强基线资格。WM/m1继续STOP；validation新增0，VNS父谱系4/12（余8），基础fold0仍12/12；正式种子和outer-test关闭，监控PAUSED，未提交/推送。\n')
    text.append('复查（只核验固定回放与封存，不搜索）：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/gvns_replay_engineering.py verify`。重复白名单测试须显式给新的输出目录：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/test_gvns_replay_datafree.py --out <新的目录>`。\n')
    report='\n'.join(text)
    with (O/'RESULTS.md').open('x',encoding='utf-8') as f:f.write(report)
    doc=E/'docs/static_delivery_research_20261021/GVNS封存轨迹工程核验_v1.md'
    with doc.open('x',encoding='utf-8') as f:f.write(report)
    # Append new status while preserving the prior entry bytes as evidence.
    entries=[E/'项目当前状态.md',E/'docs/文档索引与版本状态.md',E/'scripts/static_profit/README.md',E/'results/static_delivery/algorithm_dev_20261021/development_ledger.json']
    snap=O/'entry_before';snap.mkdir()
    for i,entry in enumerate(entries):(snap/f'{i}_{entry.name}').write_bytes(entry.read_bytes())
    banner='> 新增GVNS工程回放已完成：8个封存N1源状态、102699固定候选，等价核验通过；吞吐提速仅属回放，不代表60秒净效益提升或强基线资格。结果：results/static_delivery/gvns_replay_profile_20261022/RESULTS.md。v2结论/原封存不变，validation新增0，VNS4/12、基础12/12，WM/m1 STOP，监控PAUSED；本轮未搜索。以下历史保留。\n\n'
    for entry in entries[:3]:entry.write_text(banner+entry.read_text(encoding='utf-8'),encoding='utf-8')
    ledger=read(entries[3]);ledger['gvns_n1_engineering_replay_v1']={**record,'previous_ledger_sha256':sha(snap/f'3_{entries[3].name}'),'result':str((O/'RESULTS.md').relative_to(E)).replace('\\','/')}
    entries[3].write_text(json.dumps(ledger,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    load_plan()  # Recheck protected history after writing mutable entry points.
    ARCHIVE.mkdir(parents=True,exist_ok=False)
    paths=[p for p in O.rglob('*') if p.is_file()]+[POLICY,doc,Path(__file__),E/'scripts/static_profit/gvns_replay_reuse.py',E/'scripts/tests/test_gvns_replay_reuse.py',E/'tools/test_gvns_replay_datafree.py']+entries
    manifest={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in sorted(set(paths))}
    write(ARCHIVE/'MANIFEST.json',manifest)
    with zipfile.ZipFile(ARCHIVE/'bundle.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
        for name in manifest:z.write(ROOT/name,name)
    write(ARCHIVE/'LOCK.json',dict(protocol=plan['protocol'],manifest_sha256=sha(ARCHIVE/'MANIFEST.json'),zip_sha256=sha(ARCHIVE/'bundle.zip'),members=len(manifest),status=record['status']))
    print(json.dumps(dict(status='SEALED_ENGINEERING_ONLY',members=len(manifest),summary=summary),ensure_ascii=False))

def verify():
    load_plan();lock=read(ARCHIVE/'LOCK.json');manifest=read(ARCHIVE/'MANIFEST.json')
    assert sha(ARCHIVE/'bundle.zip')==lock['zip_sha256'] and sha(ARCHIVE/'MANIFEST.json')==lock['manifest_sha256']
    with zipfile.ZipFile(ARCHIVE/'bundle.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(manifest)
        for name,h in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==h,name
    for name,h in manifest.items():
        # Status entry points may receive future append-only updates; archived
        # bytes remain authoritative. This study's own files must match in place.
        if (ROOT/name).is_relative_to(O):assert sha(ROOT/name)==h,name
    # Saved candidate receipts only, no generator/initial/search call on this path.
    allowed={s['cell']:s for s in read(O/'registration.json')['selected']};tasks={};count=audited=0;state_counts={}
    expected=read(O/'comparison.json');digests={i:hashlib.sha256(b'[') for i in allowed};first={i:True for i in allowed}
    resource()
    with ExitStack() as stack:
        tripwires(stack);stack.enter_context(restricted_scope(Scope.from_dict(read(POLICY))))
        for line in (O/'candidate_equivalence.jsonl').open(encoding='utf-8'):
            row=json.loads(line);i=row['cell'];spec=allowed[i]
            if i not in tasks:tasks[i]=ProfitTask(spec['case'],fold=0,role='train')
            routes=tuple(tuple(r) for r in row['routes']);old=row['reference']
            actual=attempt(tasks[i].evaluate,routes);assert actual==old
            if old is not None:
                independent=independent_components(tasks[i],routes)
                for k,v in row['independent'].items():
                    if k=='independently_audited':assert v is True
                    else:assert abs(independent[k]-v)<=1e-7
                audited+=1
            if not first[i]:digests[i].update(b',')
            digests[i].update(encoded(routes));first[i]=False
            state_counts[i]=state_counts.get(i,0)+1;count+=1
    for r in expected['equivalence']:
        digests[r['cell']].update(b']')
        assert digests[r['cell']].hexdigest()==r['candidate_order_sha256'] and state_counts[r['cell']]==r['candidates']
    assert count==sum(r['candidates'] for r in expected['equivalence']) and audited==expected['independent_audits']
    print(json.dumps(dict(status='PASS_SHA_AND_FIXED_RECEIPT_INDEPENDENT_RECALC',archive_members=len(manifest),candidates=count,
        independently_recomputed_feasible=audited,freeze=verify_research_freeze(),new_searches=0,new_validation=0,lock_sha256=sha(ARCHIVE/'LOCK.json'))))

def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=('register','profile','compare','seal','verify'));a=p.parse_args()
    if a.phase=='register':register()
    elif a.phase=='profile':profile()
    elif a.phase=='compare':compare()
    elif a.phase=='seal':seal()
    else:verify()
if __name__=='__main__':main()
