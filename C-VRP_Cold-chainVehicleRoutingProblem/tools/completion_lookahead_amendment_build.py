"""Register the approved continuation and bind unchanged repair/search semantics."""
import ast
import datetime as dt
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
E = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OLD = E/'results/static_delivery/completion_lookahead_campaign_20261027'
OUT = OLD/'attempt03'
REMOTE = '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/completion_lookahead_campaign_20261027/attempt03'
START = '2026-10-27T03:53:01+00:00'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p, v): p.write_text(json.dumps(v, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def main():
    OUT.mkdir(exist_ok=False)
    start = dt.datetime.fromisoformat(START)
    save(OUT/'authorization.json', dict(status='AUTHORIZED_AMENDMENT_AND_FINAL_ENGINEERING_REPAIR',
        registered_utc=dt.datetime.now(dt.timezone.utc).isoformat(), start_utc=START,
        authority='direct user instruction in current chat, 2026-10-27',
        amendment='research/paper_preparation_20261023/bottleneck_plan/completion_lookahead_resume_amendment_DRAFT_20261027.md',
        engineering_repairs_used=2, engineering_repairs_allowed=2, historical_results_read_only=True,
        new_search_starts_max=129, cumulative_search_starts_max=134, no_retry=True,
        history_known_actual_total=19952279, history_conservative_total=27952279,
        history_unknown_split=dict(failed_ALNS_total=8000000, core_strict=None, independent=None),
        historical_e2e_s=1994.7, historical_GPU_s=222,
        historical_stages_s=dict(implementation=1994.7, load=8.397870, post=1994.7, wait=.155235),
        stage_policy='unresolved historical implementation/transport/report portions charged conservatively to both implementation and post; overlapping upper bounds, not additive measured stage times',
        base_budget=[16,5,4,4], monitor='PAUSED', training=0, fits=0, new_labels=0, validation_added=0,
        formal=False, commit=False, push=False))
    plan = read(OLD/'attempt02/execution.json')
    plan.update(campaign='completion_lookahead_20261027_attempt03',
        authorization='AUTHORIZED_FINAL_REPAIR_AND_BUDGET_AMENDMENT', budget_start_utc=START,
        deadline_utc=(start+dt.timedelta(hours=4, seconds=-600)).isoformat(),
        delivery_deadline_utc=(start+dt.timedelta(hours=4)).isoformat(),
        implementation_deadline_utc=(start+dt.timedelta(seconds=7200-1994.7)).isoformat(),
        workspace=REMOTE+'/workspace', inherit_outputs=REMOTE.rsplit('/',1)[0]+'/attempt01/outputs',
        historical_time=dict(end_to_end_s=1994.7, implementation_s=1994.7, post_s=1994.7,
                             load_s=8.397870, GPU_s=222, wait_s=.155235),
        cumulative_request_limits=dict(core_strict=1200000000,post_closing_strict=4000000,
            independent=12000000,total=1216000000,cell_core_strict=30000000),
        historical_accounting=dict(known_actual_total=19952279, conservative_total=27952279,
            failed_child_known_total=8000000, failed_child_core=None, failed_child_independent=None))
    plan['limits'].update(core_strict=1200000000,post_strict=4000000,independent=12000000,
        total_requests=1216000000,cell_requests=30000000,new_starts=129,total_starts=134,
        continuation_s=14400,new_online_s=7740)
    ledger=read(OLD/'attempt02/remote/outputs/completion.json')['ledger'].copy()
    ledger.update(search_units_started=3,search_units_complete=3,launch_attempts_total=5,new_search_starts=0,
        post_seconds=1994.7,resource_wait_seconds=.155235,load_seconds=8.397870,
        historical_known_requests=19952279,historical_conservative_requests=27952279)
    cells={}
    for cid in plan['inherit_successful_cells']:
        unit=read(OLD/'remote/outputs/R1_development/cells'/(cid+'.json'))
        count=unit['counts']; closing=unit['final']['used_vehicles']
        cells[cid]=count['route_requests']+count['direct_model_requests']-closing
    cells['R1_dev_r101_4300_ALNS']=8000000
    plan['inherited_accounting']=dict(ledger=ledger,prior_gpu_seconds=222,
        quota=dict(core_strict=19945735,post_closing_strict=125,independent=8006419,
                   forward_attempts=13102), logical_cells=cells,
        semantics='request bookkeeping and durable child lifecycle only; numerical repair, search, RNG, model and acceptance unchanged')
    save(OUT/'execution_before_resources.json',plan)
    (OUT/'scope.json').write_bytes((OLD/'scope.json').read_bytes())
    save(OUT/'campaign_state.json',dict(status='IMPLEMENTING_FINAL_REPAIR',start_utc=START,
        history_status='NOT_COMPLETE',engineering_repairs_used=2,remaining_repairs=0,
        valid_inherited=3,new_search_starts=0,cumulative_starts=5,monitor='PAUSED'))
    source=E/'scripts/static_profit/completion_lookahead_worker.py'
    text=source.read_text(encoding='utf-8')
    a=text.index('class Quota(PreviousQuota):');b=text.index('\ndef matrix(',a)
    text=text[:a]+'''from completion_lookahead_accounting import Quota, instrument, solve_classical, launch_child, child_main
'''+text[b:]
    old='''        if ledger['search_units_started']>132:raise RuntimeError('132 unit cap')'''
    new='''        ledger['new_search_starts']+=1
        if ledger['new_search_starts']>129 or ledger['launch_attempts_total']>134:raise RuntimeError('amended launch cap')'''
    text=text.replace(old,new)
    a=text.index("                request=folder/(cell['id']+'_request.json')")
    b=text.index("            else:result=solve(cell,predictor,quota,folder)",a)
    text=text[:a]+'''                result=launch_child(cell,quota,folder,alns_environment(plan),Path(__file__).resolve())
'''+text[b:]
    text=text.replace("    quota=Quota(ledger);progress=", "    quota=Quota(ledger,limits=plan['cumulative_request_limits'],cells=inherited['logical_cells']);progress=")
    text=text.replace("if time.perf_counter()-waiting>=1800:","if ledger['resource_wait_seconds']+time.perf_counter()-waiting>=1800:")
    text=text.replace("time.sleep(min(60,1800-(time.perf_counter()-waiting)))", "time.sleep(min(60,1800-ledger['resource_wait_seconds']-(time.perf_counter()-waiting)))")
    text=text.replace("    if a.alns:\n        request=read(a.alns);q=Quota({});result=solve_classical(request['cell'],q,a.out);result['child_usage']=q.snapshot()\n        (a.out/'cells'/(request['cell']['id']+'.json')).write_text(json.dumps(result),encoding='utf-8');return", "    if a.alns:\n        child_main(read(a.alns),a.out,regression=a.regression_child);return")
    text=text.replace(";a=parser.parse_args()", ";parser.add_argument('--regression-child',action='store_true');a=parser.parse_args()")
    text=text.replace("endswith(('completion_lookahead_repair.py','completion_lookahead_worker.py'))", "endswith(('completion_lookahead_repair.py','completion_lookahead_amended_worker.py','completion_lookahead_accounting.py'))")
    # A stopped neural core is saved by the original Clock before closing.
    # Additional exception context does not alter the repair or offer decisions.
    before=ast.parse(source.read_text(encoding='utf-8'));after=ast.parse(text)
    unchanged={}
    for name in ('solve','integrate','matrix','aggregate'):
        node=lambda tree:next(n for n in tree.body if getattr(n,'name',None)==name)
        unchanged[name]=ast.dump(node(before))==ast.dump(node(after))
    repair='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_repair.py'
    with zipfile.ZipFile(OLD/'attempt02/payload.zip') as z:
        unchanged['repair_bytes']=z.read(repair)==(ROOT/repair).read_bytes()
    if not all(unchanged.values()):raise ValueError('numeric semantics cannot be inherited')
    save(OUT/'semantic_reuse_proof.json',dict(status='PASS_UNCHANGED_NUMERICAL_SEMANTICS',
        bindings=unchanged,inherited=list(plan['inherit_successful_cells']),
        differences='pool counters, subprocess lifecycle, admission and amended budget registration'))
    (E/'scripts/static_profit/completion_lookahead_amended_worker.py').write_text(text,encoding='utf-8',newline='\n')
    print(json.dumps(dict(status='REGISTERED',attempt=str(OUT),start_utc=START,deadline=plan['delivery_deadline_utc'],semantics=unchanged)))


if __name__=='__main__':main()
