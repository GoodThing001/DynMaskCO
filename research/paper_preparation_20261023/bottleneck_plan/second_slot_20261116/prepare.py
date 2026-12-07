"""Register and bind the approved second-slot scheduling experiment."""
import datetime as dt
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PREP=BASE/'feedback_followup_20261116'
OLD=BASE/'economic_feedback_resume03_20261116'


def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def save(path,value):
    with path.open('x',encoding='utf-8') as f: json.dump(value,f,ensure_ascii=False,indent=2)


def main():
    now=dt.datetime.now(dt.timezone.utc)
    auth=dict(status='AUTHORIZED',token='APPROVE_SECOND_SLOT_20261116',wall_s=18100,
        started_utc=now.isoformat(),deadline_utc=(now+dt.timedelta(seconds=18100)).isoformat(),
        user_instruction='批准APPROVE_SECOND_SLOT_20261116，按18100秒总预算执行；核查三臂时窗、报告判定与预算，通过后自主推进A及条件B/C，触发停止条件收口，保留失败记录。',
        maximum_submissions=3,numerical_retries=0,training_runs=0,weight_loads=0,forwards=0,
        previous_remaining_budget_reused=False,old_results_pooled=False,formal_test=False,git_commit_push=False)
    save(ROOT/'authorization.json',auth)
    budget=read(PREP/'budget_request.json')
    budget.update(status='AUTHORIZED',started_utc=auth['started_utc'],deadline_utc=auth['deadline_utc'],
        implementation_status='BOUND_PENDING_PREFLIGHT')
    save(ROOT/'budget_request.json',budget)
    online=ROOT/'online';online.mkdir()
    modules=read(OLD/'online/locked_modules.json')
    modules.remove('selected.json')
    for name in set(modules+['dispatch.py','stage_plan.py','contract.py','online_report_base.py']):
        shutil.copyfile(OLD/'online'/name,online/name)
    for name in ('timing_engine.py','feedback.py'):
        shutil.copyfile(PREP/'candidate'/name,online/name)
    for phase in ('screen','dev','confirm'):
        shutil.copyfile(PREP/f'matrix_{phase}.csv',online/f'matrix_{phase}.csv')
    save(online/'budget_request.json',budget)
    save(online/'locked_modules.json',modules)
    shutil.copyfile(PREP/'研究结论与下一轮方案.md',ROOT/'执行方案.md')
    shutil.copyfile(PREP/'local_acceptance.json',ROOT/'scheduler_acceptance.json')
    contract=online/'contract.py'
    contract.write_text(contract.read_text().replace('AUTHORIZE_ECONOMIC_FEEDBACK_RESUME03_20261116','APPROVE_SECOND_SLOT_20261116'),encoding='utf-8')
    path=online/'ejection_worker.py';text=path.read_text(encoding='utf-8')
    text=text.replace('FEEDBACK = None','SELECTED_POLICY = None')
    text=text.replace("feedback_mode = FEEDBACK if cell['arm'] == 'SELECTED' else 'RESET_BOTH'", "feedback_mode = 'RESET_BOTH'\n    policy = cell['policy']")
    text=text.replace('origin=origin, origin_utc=origin_utc, enter_closing=closing):','origin=origin, origin_utc=origin_utc, enter_closing=closing, policy=policy):')
    text=text.replace('feedback_mode=feedback_mode,\n                      alns_native_history','feedback_mode=feedback_mode, timing_policy=policy,\n                      alns_native_history')
    first=text.index('    global COMPONENT, FEEDBACK')
    last=text.index('    xtw_adapter.install(plan)',first)
    text=text[:first]+'''    global COMPONENT, SELECTED_POLICY
    import canonical_split_runtime as runtime
    from timing_engine import WINDOWS
    COMPONENT, SELECTED_POLICY = plan['selected_component'], plan.get('selected_policy')
    if COMPONENT != 'FULL' or plan['timing_contract']['feedback'] != 'RESET_BOTH':
        raise ValueError('Registered component and feedback required')
    if plan['timing_contract']['policy_windows'] != {k:[list(w) for w in v] for k,v in WINDOWS.items()}:
        raise ValueError('Runtime windows differ from the registered plan')
    for cell in plan['cells']:
        expected = SELECTED_POLICY if cell['arm']=='SELECTED' else (None if cell['arm']=='ALNS' else cell['arm'])
        if cell['policy'] != expected or (expected is not None and expected not in WINDOWS):
            raise ValueError('Cell policy differs from registered arm')
''' + text[last:]
    path.write_text(text,encoding='utf-8')
    path=online/'stage_plan.py';text=path.read_text(encoding='utf-8')
    text=text.replace("if limits['total']!=stage['pools']['total_route_request_pools']:","if limits['total']!=sum(stage['pools'][k] for k in KEYS[:-1]):")
    text=text.replace("'_economic_feedback_resume03_{phase}_20261116'","'_second_slot_{phase}_20261116'")
    text=text.replace("f'economic_feedback_resume03_{phase}_20261116'","f'second_slot_{phase}_20261116'")
    text=text.replace("    cells=[]","    selected=read(HERE/'selected.json')['policy'] if phase!='screen' else None\n    cells=[]")
    text=text.replace('search_seed=int(row[\'search_seed\']))',"search_seed=int(row['search_seed']),policy=selected if row['arm']=='SELECTED' else (None if row['arm']=='ALNS' else row['arm']))")
    first=text.index('        timing_contract=dict(');last=text.index('    for name in read',first)
    text=text[:first]+'''        phase=phase,
        timing_contract=dict(policy_windows=read(HERE/'budget_request.json')['policies'],
            feedback='RESET_BOTH',seconds=60,component='FULL',
            trigger='first safe iteration boundary inside the absolute window',
            cache_policy='clear after each actual call',unused_time='return to ALNS'),
        selected_component='FULL',selected_policy=selected)
''' + text[last:]
    path.write_text(text,encoding='utf-8')
    path=online/'dispatch.py';text=path.read_text(encoding='utf-8')
    text=text.replace('18880','18100').replace('economic_feedback_resume03','second_slot')
    first=text.index('def activation_checks(');last=text.index('\ndef run_stage(',first)
    text=text[:first]+'''def activation_checks(phase):
    if phase not in ('screen','dev','confirm'):
        raise ValueError('Unknown registered phase')
    if read(HERE.parent/'preflight.json')['status']!='PASS':
        raise ValueError('Whole-package acceptance required')
    if phase=='screen':
        return
    screen=read(HERE/'screen/summary.json')
    selected=read(HERE/'selected.json')
    if (screen['status'],screen['decision'])!=('COMPLETE','RUN_DEVELOPMENT') or selected['policy']!=screen['selected']:
        raise RuntimeError('Complete screen and locked selection required')
    previous_phase='screen' if phase=='dev' else 'dev'
    if phase=='confirm':
        previous=read(HERE/'dev/summary.json')
        if (previous['status'],previous['decision'])!=('COMPLETE','RUN_CONFIRMATION'):
            raise RuntimeError('Complete development must pass all gates')
    for name in read(HERE/'locked_modules.json'):
        if (HERE/name).read_bytes()!=(HERE/previous_phase/name).read_bytes():
            raise RuntimeError('Recipe must remain unchanged: '+name)

''' +text[last:]
    path.write_text(text,encoding='utf-8')
    print(json.dumps(auth,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
