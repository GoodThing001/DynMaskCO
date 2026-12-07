"""Prepare the authorized one-block timing diagnostic."""
import datetime as dt
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
OLD=BASE/'economic_feedback_resume02_20261116/mechanism'
PATCH=BASE/'economic_feedback_diagnostics_prepared_20261116/mechanism'


def save(path,value):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2)


def main():
    start=dt.datetime.now(dt.timezone.utc)
    save(ROOT/'authorization.json',dict(status='AUTHORIZED',user_instruction=
        '批准做一次带新记录的真实计时诊断，先用同一 n101／17000 起点核查 CPU 时间和失败进度，据实确定前缀、各分叉时限及总预算，再向我汇报，暂不启动完整 A/B/C。',
        started_utc=start.isoformat(),deadline_utc=(start+dt.timedelta(seconds=1800)).isoformat(),
        wall_s=1800,maximum_submissions=1,numerical_retries=0,blocks=1,
        case='xtw_n101_derived',seed=17000,training_runs=0,weight_loads=0,forwards=0,
        complete_ABC_authorized=False,previous_balance_reused=False))
    here=ROOT/'mechanism'
    here.mkdir()
    for path in OLD.iterdir():
        if path.is_file() and path.suffix in ('.py','.cpp') and path.name not in ('dispatch.py','acceptance.py','report.py'):
            shutil.copyfile(path,here/path.name)
    for name in ('fork_engine.py','probe_worker.py','runtime_progress.py'):
        shutil.copyfile(PATCH/name,here/name)
    worker=(here/'probe_worker.py').read_text(encoding='utf-8')
    for before,after in [('185','465'),('began+4300','began+650'),('deadline-4240','deadline-590'),
                         ('phase_deadline(origin,70,','phase_deadline(origin,180,'),
                         ('deadline_s=70','deadline_s=180'),('phase_deadline(branch_begin,35,','phase_deadline(branch_begin,90,')]:
        assert before in worker,before
        worker=worker.replace(before,after)
    (here/'probe_worker.py').write_text(worker,encoding='utf-8')
    stage=(here/'stage_plan.py').read_text(encoding='utf-8')
    stage=stage.replace('_economic_feedback_resume02_mechanism_20261116','_economic_feedback_timing_diagnostic_20261116')
    stage=stage.replace("MODULES=('probe_worker.py'","MODULES=('runtime_progress.py','probe_worker.py'")
    stage=stage.replace('cells,blocks=matrix(old)',"cells,blocks=matrix(old)\n    blocks=[b for b in blocks if b['case']=='xtw_n101_derived' and b['seed']==17000]\n    assert len(blocks)==1\n    cells=[c for c in cells if c['block_id']==blocks[0]['id']]\n    for cell in cells: cell['seconds']=465\n    old=dict(old,derived_instances={k:v for k,v in old['derived_instances'].items() if k=='xtw_n101_derived'})")
    stage=stage.replace('search_starts_max=88','search_starts_max=4')
    stage=stage.replace('experiment=dict(blocks=22','experiment=dict(blocks=1')
    stage=stage.replace('branches=66','branches=3').replace('economic_calls=22','economic_calls=1')
    stage=stage.replace('block_seconds=185,prefix_seconds=70,branch_seconds=35','block_seconds=465,prefix_seconds=180,branch_seconds=90')
    stage=stage.replace("scope_id='economic_feedback_resume02_mechanism_20261116'","scope_id='economic_feedback_timing_diagnostic_20261116'")
    (here/'stage_plan.py').write_text(stage,encoding='utf-8')
    budget=json.loads((OLD/'budget_request.json').read_text(encoding='utf-8-sig'))['stages']['probe']
    budget.update(wall_s=900,worker_s=650,shell_s=680,blocks=1,branches=3,accounting_slots=4,
                  allocation=dict(qualification=90,post=100,recovery=90,local_close=40))
    budget['load_limits']=dict(prep_strict=200,independent=100,forward_attempts=0)
    save(here/'budget_request.json',dict(stages=dict(probe=budget)))
    save(ROOT/'budget_request.json',dict(wall_s=1800,allocation_s=dict(preparation=600,diagnostic=900,report=300),
        prefix_s=180,branch_s=90,block_s=465,worker_s=650,shell_s=680,
        prefix_iterations=128,branch_iterations=64,economic_window_s=1,
        maximum_worker_submissions=1,numerical_retries=0,ABC='NOT_RUN',
        recommendation_rule=dict(margin=1.5,round_up_s=5,
            throughput='normalize each measured phase CPU time by the minimum measured CPU/wall ratio',
            prefix_lower_bound_s=70.72585699381307,branch_historical_floor_s=18.532381622,
            final_budget_formula='13930 + 22 * (prefix + 3 * branch + 10)',
            scope='engineering estimate from one geometry; not a guarantee for 22 blocks')))
    print(ROOT)


if __name__=='__main__': main()
