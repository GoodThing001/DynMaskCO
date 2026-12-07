"""One authorized scope-propagation repair, preserving completed same-semantics cells."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import ast
import zipfile
import completion_lookahead_study as study

ORIGINAL=study.LOCAL;PRIOR_REMOTE=study.REMOTE
LOCAL=ORIGINAL/'attempt02';REMOTE=PRIOR_REMOTE.rsplit('/',1)[0]+'/attempt02'
study.LOCAL=LOCAL;study.REMOTE=REMOTE;study.shared.LOCAL=LOCAL;study.shared.REMOTE=REMOTE;study.shared.transport.LOCAL=LOCAL
read=study.read;save=study.save

def verify_semantics(completed=None):
    if completed is None:completed=read(LOCAL/'execution_before_resources.json')['inherit_successful_cells']
    worker='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_worker.py'
    repair='C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/completion_lookahead_repair.py'
    with zipfile.ZipFile(ORIGINAL/'payload.zip') as z:
        old_ast=ast.parse(z.read(worker));new_ast=ast.parse((study.ROOT/worker).read_text(encoding='utf-8'))
        bindings={}
        for name in ('solve','matrix','aggregate','Quota'):
            old_node=next(n for n in old_ast.body if getattr(n,'name',None)==name)
            new_node=next(n for n in new_ast.body if getattr(n,'name',None)==name)
            bindings[name]=ast.dump(old_node)==ast.dump(new_node)
        bindings['repair_module_bytes']=z.read(repair)==(study.ROOT/repair).read_bytes()
    if not all(bindings.values()):raise ValueError('numeric semantics changed; cannot reuse successful units')
    save(LOCAL/'semantic_reuse_proof.json',dict(status='PASS_UNCHANGED_NUMERIC_KERNELS',bindings=bindings,inherited=list(completed)))

def prepare():
    LOCAL.mkdir(exist_ok=False)
    failed=read(ORIGINAL/'remote/outputs/completion.json');plan=read(ORIGINAL/'execution.json')
    if failed['error']!='RuntimeError: ALNS subprocess failed R1_dev_r101_4300_ALNS':raise ValueError('unexpected failure identity')
    if read(ORIGINAL/'remote/postrun_identity.json')['status']!='PASS':raise ValueError('old source identity')
    units=sorted((ORIGINAL/'remote/outputs/R1_development/cells').glob('*.json'))
    completed={read(p)['id']:PRIOR_REMOTE+'/outputs/R1_development' for p in units if read(p).get('selected_incumbent_in_budget') and not read(p).get('failure')}
    if len(completed)!=3:raise ValueError('expected three successful inherited cells')
    verify_semantics(completed)
    plan['workspace']=REMOTE+'/workspace';plan['inherit_outputs']=PRIOR_REMOTE+'/outputs';plan['inherit_successful_cells']=completed
    ledger=failed['ledger'].copy();ledger['launch_attempts_total']=ledger['search_units_started'];ledger['search_units_started']=ledger['search_units_complete']
    ledger['prior_attempt_worker_seconds']=failed['worker_elapsed_s']
    plan['inherited_accounting']=dict(ledger=ledger,quota=failed['quota'],prior_gpu_seconds=failed['worker_elapsed_s'],
        failed_pre_numeric_launches=1,failed_scope_check_before_instance_IO=True,successful_cells_reused=3,
        semantics='only child access-policy transport changed; no math, random stream, objective or search rule change')
    save(LOCAL/'execution_before_resources.json',plan)
    for n in ('scope.json','remote_inventory.json'):(LOCAL/n).write_bytes((ORIGINAL/n).read_bytes())
    state=read(ORIGINAL/'campaign_state.json');state.update(status='ENGINEERING_REPAIR_1',engineering_repairs_used=1,
        attempts=[dict(attempt='attempt01',status='NOT_COMPLETE',cause='ALNS child did not inherit ContextVar task scope; rejected before instance read',
            worker_seconds=failed['worker_elapsed_s'],complete_cells=3,source=str(ORIGINAL/'remote'))],
        repair='pass the existing scope.json explicitly to child via STATIC_PROFIT_SCOPE_FILE',new_numeric_semantics=False)
    save(LOCAL/'campaign_state.json',state)
    save(ORIGINAL/'campaign_state.json',dict(state,status='CONTINUED_IN_ATTEMPT02',current_attempt=str(LOCAL)))
    (LOCAL/'README.md').write_text('# 前瞻修复attempt02\n\n仅修复ALNS子进程范围策略传递；保留attempt01全部原件。继承3个成功单元及8次接入记录，不重跑。原合同、顺序、金额门槛、总额度与截止时间不变。\n',encoding='utf-8')

def package():study.package()
def deploy():study.deploy()
def start():
    assert read(LOCAL/'preflight.json')['status']=='PASS_REAL_PAYLOAD_PREFLIGHT'
    if (LOCAL/'start_attempt.json').exists():raise RuntimeError('already attempted')
    if dt.datetime.now(dt.timezone.utc)>dt.datetime.fromisoformat(read(LOCAL/'execution.json')['implementation_deadline_utc']):raise TimeoutError('implementation2h cap')
    save(LOCAL/'start_attempt.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),engineering_repair=1));c=study.shared.connect()
    try:
        study.shared.transport.remote_exec(c,'tmux new-session -d -s completion_lookahead_20261027_attempt02 '+shlex.quote('bash '+REMOTE+'/job.sh'))
        save(LOCAL/'started.json',dict(remote=REMOTE,session='completion_lookahead_20261027_attempt02',once=True))
    finally:c.close()
def status():study.status()
def pull():study.pull()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=('prepare','verify_semantics','package','deploy','start','status','pull'));a=p.parse_args();globals()[a.command]()
