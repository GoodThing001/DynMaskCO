"""Recompute every selected route and emit the evidence behind the comparison workbook."""
import hashlib
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as EXT, WORKSPACE_ROOT as ROOT, configure_imports
configure_imports(('static_profit',))
from profit_core import ProfitTask, verify_research_freeze

OUT=ROOT/'CC_Compare/results/validation_baselines_20261021'
OLD=EXT/'results/static_delivery/algorithm_dev_20261021/remote/dev11'
CASES=['c205','c206','c207','c208']


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def recompute(task,routes,expected):
    score=task.evaluate(routes,audit=True)
    for k,v in score.items():
        if isinstance(v,bool):continue
        if not math.isclose(v,expected[k],rel_tol=1e-11,abs_tol=1e-6):
            raise ValueError('route score mismatch: '+k)
    rs=[task.route(tuple(r)) for r in routes]
    score.update(waiting_min=sum(s['wait'] for r in rs for s in r.stops),
                 vehicle_time_min=sum(r.returned-r.departure for r in rs),
                 nominal_value_U=task.model.price*sum(r[3] for r in task.ins['nodes']))
    assert math.isclose(score['equivalent_loss_cost_U'],score['quality_loss_value_U']+score['distance_km']+score['refrigeration_cost_U'],abs_tol=1e-6)
    return score


def audited_row(path, method, batch):
    r=read(path)
    task=ProfitTask(r['task']['case'],fold=0,role='validation')
    assert task.identity()['source_sha256']==r['task']['source_sha256']
    assert task.identity()['geometry_sha256']==r['task']['geometry_sha256']
    score=recompute(task,r['routes'],r['final']) if r.get('final') is not None else None
    history_count=0
    if 'history' in r and r.get('selected_incumbent_in_budget'):
        history=r['history'];last=-math.inf;last_t=-1
        assert history and history[-1]['routes']==r['routes']
        for e in history:
            recompute(task,e['routes'],e['score']);history_count+=1
            assert last_t<=e['elapsed_s']<=60 and e['score']['net_benefit_U']>last
            last,last_t=e['score']['net_benefit_U'],e['elapsed_s']
        for t in (1,10,60):
            eligible=[e for e in history if e['elapsed_s']<=t]
            entry=r['anytime'][str(t)]
            if eligible:
                assert entry['status']=='VALID' and entry['incumbent']==eligible[-1]
            else:assert entry['status']=='NO_VALID_INCUMBENT'
        accepted=history[-1]['elapsed_s']
    else:accepted=None
    if score is None and r.get('routes'):
        try:task.evaluate(r['routes'],audit=True)
        except ValueError:pass
        else:raise ValueError('a feasible control was marked invalid')
    return dict(method=method,case=r['task']['case'],batch=batch,status=r['status'],
                final=score,routes=r.get('routes'),failure=r.get('failure'),
                feasible=score is not None,primary=method in ('alns','vns','maskco_base','directed_only'),
                elapsed_s=r.get('elapsed_s',r.get('total_elapsed_s')),
                accepted_s=accepted,anytime={str(t):r.get('anytime',{}).get(str(t),{}).get('incumbent',{}).get('score',{}).get('net_benefit_U') if r.get('anytime',{}).get(str(t),{}).get('incumbent') else None for t in (1,10,60)},
                evidence=path.relative_to(ROOT).as_posix(),sha256=sha(path),
                audited_history_events=history_count,invalid_routes=r.get('invalid_routes',[]))


def main():
    frozen=verify_research_freeze()
    verified={}
    for label in ('run01','run03'):
        local=OUT/label
        m=read(local/'download_verification.json')['remote_outputs']
        assert all(sha(local/'outputs'/n)==h for n,h in m.items())
        verified[label]=len(m)
    old_manifest=read(OLD/'output_manifest.json')
    rows=[]
    for method in ('alns','vns','maskco_base','directed_only','ortools','pyvrp'):
        for case in CASES:
            if method in ('alns','vns'):
                path=OUT/'run01/outputs/main'/f'{case}_{method}.json';batch='run01 新运行 CPU 1核'
            elif method=='ortools':
                path=OUT/'run01/outputs/controls'/f'{case}_{method}.json';batch='run01 距离控制'
            elif method=='pyvrp':
                path=OUT/'run03/outputs/controls'/f'{case}_{method}.json';batch='run03 兼容0.11.3补跑'
            else:
                path=OLD/'outputs/diagnostics/wall'/f'{method}_{case}_trained_top8_m10.json';batch='dev11 已有记录 本轮重算'
                assert sha(path)==old_manifest[path.relative_to(OLD).as_posix()]
            rows.append(audited_row(path,method,batch))
    # Failures remain individual expected attempts; the repaired run is not a rewrite.
    failed_attempts=[]
    for case in CASES:
        p=OUT/'run01/outputs/controls'/f'{case}_pyvrp.json'
        failed_attempts.append(dict(case=case,method='pyvrp',batch='run01 原安装0.11.3',
                                    status=read(p)['status'],failure=read(p).get('failure'),
                                    evidence=p.relative_to(ROOT).as_posix(),sha256=sha(p)))
    old_identity=read(OLD/'outputs/diagnostics/identity.json')
    base=Path(__file__).resolve().parents[1]/'scripts/static_profit'
    oldsrc=OLD/'outputs/diagnostics/source_at_run'
    assert all(sha(base/n)==sha(oldsrc/n) for n in ('profit_core.py','profit_search.py','profit_neural.py'))
    # guided_search and SearchClock are unchanged; only CPU guard and classical import accounting differ.
    oldtext=(oldsrc/'timed_search.py').read_text(encoding='utf-8')
    newtext=(base/'timed_search.py').read_text(encoding='utf-8')
    assert oldtext[oldtext.index('class SearchClock:'):oldtext.index('def single_cpu_guard')]==newtext[newtext.index('class SearchClock:'):newtext.index('def single_cpu_guard')]
    dataset=read(EXT/'results/static_delivery/publication_protocol_v1_preflight_20261021/dataset_manifest.json')
    folds=read(EXT/'results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json')
    pins=read(ROOT/'CC_Compare/configs/SOURCE_PINS.json')
    results=dict(study_id='validation_baselines_20261021',rows=rows,failed_attempts=failed_attempts,
                 environment_failure=dict(batch='run02',phase='isolated PyVRP 0.14.0 install',
                    cause='Requires Python >=3.11; server runtime is 3.10.19',
                    log_sha256=sha(OUT/'run02/install.log'),validation_cases_executed=0),
                 source_verification=verified,source_pins=pins,dataset=dataset,folds=folds,
                 neural_hardware={k:old_identity[k] for k in ('cpu_affinity','backend','gpu')},
                 neural_identity_sha256=sha(OLD/'outputs/diagnostics/identity.json'),
                 legacy_10s_reference=read(EXT/'results/static_delivery/algorithm_baselines/v1_dev09_dev10_validation/comparison.json'),
                 scientific_freeze=frozen,scientific_freeze_after=verify_research_freeze(),
                 method_gate='DEVELOPMENT_VALIDATION_ONLY',formal_experiment=False,outer_test_cases_used=0,
                 new_native_attempts=20,reused_neural_routesets=8,selected_routesets=24,
                 independent_history_routesets=sum(r['audited_history_events'] for r in rows),
                 machine=read(OUT/'run01/started.json')['resource_probe'],
                 summary={m:dict(n=len(v:=[r for r in rows if r['method']==m]),feasible=sum(r['feasible'] for r in v),
                       mean_net_benefit_U=sum(r['final']['net_benefit_U'] for r in v)/len(v) if all(r['feasible'] for r in v) else None,
                       mean_equivalent_loss_cost_U=sum(r['final']['equivalent_loss_cost_U'] for r in v)/len(v) if all(r['feasible'] for r in v) else None)
                       for m in ('alns','vns','maskco_base','directed_only','ortools','pyvrp')})
    save(OUT/'comparison.json',results)
    print(json.dumps(dict(summary=results['summary'],audited_history_routesets=results['independent_history_routesets'],original_pyvrp_attempts=failed_attempts,freeze=frozen),ensure_ascii=True))


if __name__=='__main__':main()
