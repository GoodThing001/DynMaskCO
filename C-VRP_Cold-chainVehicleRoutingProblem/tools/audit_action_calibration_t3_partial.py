"""Independent postprocessing of saved T3 states; no search, inference or retry."""
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

E=Path(__file__).resolve().parents[1]
ROOT=E.parent
OUT=E/'results/static_delivery/action_utility_calibration_20261024/t3_01'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def run():
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ[name]='1'
    import psutil
    process=psutil.Process()
    process.cpu_affinity([3])
    output=OUT/'postprocessing_partial_audit'
    output.mkdir(exist_ok=False)
    start=time.perf_counter()
    completion=read(OUT/'outputs/completion.json')
    quota=dict(total_requests=completion['all_route_requests'],online_requests=completion['online_route_requests'])
    manifest=read(OUT/'payload_manifest.json')
    sources=['scripts/static_profit/profit_core.py','scripts/static_profit/economic_shortlist_phaseA.py',
        'comparisons/static_coldchain/adapters/publication_model_v1.py',
        'comparisons/static_coldchain/adapters/publication_model_v1_strict.py',
        'tools/preflight_publication_model_v1.py','configs/static_delivery/publication_model_v1.json']
    for name in sources:
        full=E/name
        if hashlib.sha256(full.read_bytes()).hexdigest()!=manifest[full.relative_to(ROOT).as_posix()]:
            raise ValueError('postprocessing evaluator differs from executed payload')
    sys.path.insert(0,str(E/'scripts/static_profit'))
    from experiment_scope import Scope, restricted_scope
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    states={}
    def add(case,routes,score,source):
        key=(case,tuple(tuple(r) for r in routes))
        if key in states:
            if abs(states[key]['score']['net_benefit_U']-score['net_benefit_U'])>1e-7:
                raise ValueError('saved complete-state amount differs')
            states[key]['sources'].append(source)
            return
        if len(states)>=8000:raise RuntimeError('required archived states exceed original 8000 limit')
        states[key]=dict(case=case,routes=routes,score=score,sources=[source])
    results=[read(p) for p in (OUT/'outputs/cells').glob('*.json')]
    for result in results:
        for event in result['history']:
            add(result['case'],event['routes'],event['score'],result['id']+':credited-incumbent')
        add(result['case'],result['routes'],result['final'],result['id']+':final')
    trace_counts={}
    for path in (OUT/'outputs/candidates').glob('*.jsonl'):
        count=Counter()
        for line in path.read_text(encoding='utf-8').splitlines():
            row=json.loads(line);count[row['kind']]+=1
            if row['kind'] in ('initial','audited_offer') or (row['kind']=='candidate' and row['regime']=='fixed32'):
                add(row['case'],row['routes'],row['score'],path.stem+':'+row['kind'])
        trace_counts[path.stem]=dict(count)
    class Limits:
        count=Counter()
        def request(self,name):
            if time.perf_counter()-start>=1200:raise TimeoutError('original T4 protection 1200 seconds')
            if quota['total_requests']>=32000000:raise RuntimeError('original global route quota')
            if self.count['independent_route_recomputations']>=800000:raise RuntimeError('original T4 route cap')
            quota['total_requests']+=1
        @contextmanager
        def timing(self,name):
            yield
    limits=Limits()
    policy=read(OUT/'scope.json');policy['operations']=[];policy['artifacts']=[]
    max_error=0.0
    with restricted_scope(Scope.from_dict(policy)), (output/'independent_routes.jsonl').open('x',encoding='utf-8') as log:
        tasks={}
        for index,state in enumerate(states.values()):
            case=state['case']
            if case not in tasks:tasks[case]=ProfitTask(case,fold=0,role='train')
            task,routes=tasks[case],state['routes']
            if sorted(i for route in routes for i in route)!=list(range(1,101)) or not 1<=len(routes)<=100:
                raise ValueError('archived state coverage mismatch')
            records=[]
            for rid,route in enumerate(routes):
                limits.request('strict_route_comparison')
                score=task.route(tuple(route))
                if not score.feasible:raise ValueError('archived route infeasible')
                record,error=independent_route(task,tuple(route),score,limits,log,
                    dict(state=index,case=case,route=rid))
                records.append(record);max_error=max(max_error,error)
            actual=dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),
                quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
                distance_km=math.fsum(r['distance'] for r in records),
                refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records),
                equivalent_loss_cost_U=task.model.price*sum(row[3] for row in task.ins['nodes'])-math.fsum(r['net_benefit'] for r in records),
                minimum_quality=min(r['min_quality'] for r in records))
            for name,value in actual.items():
                error=abs(value-state['score'][name]);max_error=max(max_error,error)
                if error>1e-7:raise ValueError('archived amount differs: '+name)
            if len(routes)!=state['score']['used_vehicles']:raise ValueError('vehicle-count mismatch')
        proof=dict(status='PASS_SAVED_SUBSET_ONLY',main_status='NOT_COMPLETE',
            completed_cells=len(results),archived_required_states=len(states),
            independent_route_recomputations=limits.count['independent_route_recomputations'],
            max_absolute_error=max_error,elapsed_s=time.perf_counter()-start,
            total_route_requests_including_failed_main_and_post=quota['total_requests'],
            post_requests=quota['total_requests']-completion['all_route_requests'],
            CPU=3,affinity=process.cpu_affinity(),host='local Windows; postprocessing only; no GPU',
            evaluator_identity='same source bytes as executed payload',
            includes='all saved seven-cell initial/incumbent/final states, all fixed32 complete candidates, archived audited offers including failed cell',
            failed_cell_time_qualification='terminal result and acceptance timestamps absent; offers audited for feasibility/amount only, no reconstructed 60-second score',
            trace_counts=trace_counts,source_states=[dict(case=s['case'],sources=s['sources']) for s in states.values()],
            inference_calls=0,optimizer_updates=0,search_calls=0,new_candidates=0)
    (output/'verification.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
    members={p.relative_to(output).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.is_file()}
    (output/'manifest.json').write_text(json.dumps(members,indent=2),encoding='utf-8')
    print(json.dumps({k:proof[k] for k in ('status','completed_cells','archived_required_states','independent_route_recomputations','max_absolute_error','elapsed_s','post_requests')},ensure_ascii=False))


if __name__=='__main__':
    run()
