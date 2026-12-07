"""Register the approved recovery using the measured timing allowance."""
import datetime as dt
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
OLD=BASE/'economic_feedback_resume02_20261116'
PATCH=BASE/'economic_feedback_diagnostics_prepared_20261116/mechanism'
TOKEN='AUTHORIZE_ECONOMIC_FEEDBACK_RESUME03_20261116'


def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def save(path,value):
    with path.open('x',encoding='utf-8') as stream: json.dump(value,stream,ensure_ascii=False,indent=2)


def main():
    start=dt.datetime.now(dt.timezone.utc)
    end=start+dt.timedelta(seconds=18880)
    auth=dict(status='AUTHORIZED',token=TOKEN,token_is_registration_identifier=True,
        user_instruction='恢复时限：前缀110秒、各分叉统一35秒，整块225秒；总预算18880秒。重新核查本方案是否合理，无误后执行。',
        started_utc=start.isoformat(),deadline_utc=end.isoformat(),wall_s=18880,
        explicit_recovery_attempt=3,authorized_recovery_count=1,automatic_numerical_retries=0,
        previous_attempt_roots=[str(BASE/'economic_feedback_20261116'),str(OLD)],
        previous_failure_preserved=True,previous_unused_budget_reused=False,
        previous_partial_results_pooled=False,diagnostic_results_pooled=False,
        training_runs=0,weight_loads=0,forwards=0,max_remote_stage_submissions=3,
        formal_test=False,git_commit_push=False,goal_recreated=False)
    save(ROOT/'authorization.json',auth)
    for subdir in ('engine','online','mechanism'):
        dest=ROOT/subdir
        dest.mkdir()
        for path in (OLD/subdir).iterdir():
            if (path.is_file() and path.suffix in ('.py','.cpp','.json','.csv','.md')
                    and path.name not in ('execution_started.json','campaign_close.json','PREPARATION.md')):
                shutil.copyfile(path,dest/path.name)
    for name in ('fork_engine.py','probe_worker.py','runtime_progress.py'):
        shutil.copyfile(PATCH/name,ROOT/'mechanism'/name)
    for name in ('dispatch.py','preflight.py','write_results.py','review_decisions.py','review_economic_calls_fixture.json'):
        shutil.copyfile(OLD/name,ROOT/name)
    for relative in ('dispatch.py','write_results.py','preflight.py','mechanism/dispatch.py','mechanism/contract.py',
                     'mechanism/stage_plan.py','online/dispatch.py','online/contract.py','online/stage_plan.py'):
        path=ROOT/relative
        text=path.read_text(encoding='utf-8-sig')
        text=text.replace('ECONOMIC_FEEDBACK_RESUME02_20261116','ECONOMIC_FEEDBACK_RESUME03_20261116')
        text=text.replace('economic_feedback_resume02','economic_feedback_resume03')
        text=text.replace('18000','18880')
        if relative=='preflight.py':
            text=text.replace('4500','5380').replace('4300','5180').replace('22*185','22*225')
        path.write_text(text,encoding='utf-8')
    worker=ROOT/'mechanism/probe_worker.py'
    text=worker.read_text(encoding='utf-8').replace('185','225').replace('began+4300','began+5180')
    text=text.replace('deadline-4240','deadline-5120').replace('phase_deadline(origin,70,','phase_deadline(origin,110,').replace('deadline_s=70','deadline_s=110')
    worker.write_text(text,encoding='utf-8')
    stage=ROOT/'mechanism/stage_plan.py'
    text=stage.read_text(encoding='utf-8').replace("MODULES=('probe_worker.py'","MODULES=('runtime_progress.py','probe_worker.py'")
    text=text.replace('seconds=185','seconds=225').replace('prefix_seconds=70','prefix_seconds=110')
    stage.write_text(text,encoding='utf-8')
    check=ROOT/'mechanism/acceptance.py'
    text=check.read_text(encoding='utf-8').replace('60+4330+80+30==4500','60+5210+80+30==5380').replace('22*185+100+60+70==4300','22*225+100+60+70==5180')
    check.write_text(text,encoding='utf-8')
    request=read(OLD/'budget_request.json')
    request.update(wall_s=18880,started_utc=start.isoformat(),deadline_utc=end.isoformat(),
        allocation_s=dict(preparation=700,A=5380,B=6700,C=5600,closing=500))
    request['previous_attempt']='previous_attempts.json'
    save(ROOT/'budget_request.json',request)
    mechanism=ROOT/'mechanism/budget_request.json'
    value=read(mechanism)
    value.update(status='AUTHORIZED_EXPLICIT_RECOVERY',block_wall_s=225,prefix_wall_s=110)
    value['stages']['probe'].update(wall_s=5380,worker_s=5180,shell_s=5210)
    mechanism.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    previous=[]
    for name in ('economic_feedback_20261116','economic_feedback_resume02_20261116'):
        folder=BASE/name
        previous.append(dict(root=str(folder),campaign_close=read(folder/'campaign_close.json'),
                             failure_review=read(folder/'failure_review.json')))
    save(ROOT/'previous_attempts.json',dict(attempts=previous,
        timing_diagnostic=read(BASE/'economic_feedback_timing_diagnostic_20261116/diagnosis.json'),
        costs_refunded=False,partial_results_pooled=False))
    print(json.dumps(dict(root=str(ROOT),started_utc=start.isoformat(),deadline_utc=end.isoformat()),indent=2))


if __name__=='__main__': main()
