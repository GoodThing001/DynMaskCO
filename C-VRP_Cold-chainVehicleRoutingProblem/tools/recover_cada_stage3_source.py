"""Complete the pending CaDA diagnosis with its original controller source."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
import traceback
import static_rrp_remote as ssh
from comparison_stage3_remote import LOCAL,remote,old,RESOURCE_CODE,write

RECORD=LOCAL/'cada_source_recovery'
def event(stage,**kw):
    row=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=stage,**kw)
    with (RECORD/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)
def query(c,code):return json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
def main():
    import psutil
    RECORD.mkdir(exist_ok=False);info=json.loads((LOCAL/'completion_process.json').read_text(encoding='utf-8-sig'))
    collector=psutil.Process(info['pid'])
    if not any(str(x).replace('\\','/').endswith('/tools/complete_comparison_stage3.py') for x in collector.cmdline()):raise RuntimeError('Expected owned completion process required')
    if (LOCAL/'finished_job_status.json').exists():raise RuntimeError('Completion already advanced beyond waiting; do not change its delivery inputs')
    collector.suspend();write(RECORD/'collector_hold.json',dict(pid=collector.pid,reason='Wait for completion of the pending CaDA source-dependent diagnosis',training_processes_untouched=True))
    started=False;published=False
    try:
        c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json');r=remote(s);r5=r.rsplit('/',1)[0]+'/run05_degeneration_repair';dest=r5+'/CaDA/source_recovered_r3'
        f=c.open_sftp()
        try:
            with f.file(r5+'/CaDA.exit','rb') as x:failed=x.read()
            if int(failed)!=1:raise RuntimeError('Expected pre-training source failure required')
            if f.listdir(r5+'/CaDA'):raise RuntimeError('CaDA numerical results already exist; do not restart')
            with f.file(r5+'/CaDA.log','rb') as x:data=x.read()
            if b'accept_cada_v2a.py' not in data or b'FileNotFoundError' not in data:raise RuntimeError('Unexpected failure; do not relaunch')
            (RECORD/'original_preflight.log').write_bytes(data);(RECORD/'original_preflight.exit').write_bytes(failed)
            relative='C-VRP_Cold-chainVehicleRoutingProblem/tools/accept_cada_v2a.py';expected='51f4bcf070397338e6b50cd72eb31a12674e05d1ac9b7a9765b4da814bcfc890'
            with f.file(old(s)+'/workspace/'+relative,'rb') as x:source=x.read()
            if hashlib.sha256(source).hexdigest()!=expected:raise RuntimeError('Actual historical controller source does not match checkpoint identity')
            (RECORD/'accept_cada_v2a.py').write_bytes(source)
            with f.file(r+'/workspace/'+relative,'wx') as x:x.write(source)
            f.chmod(r+'/workspace/'+relative,0o444)
            base=(ssh.EXT/'tools/diagnose_repair_comparison_stage3.py').read_text(encoding='utf-8')
            if base.count('diagnosis_deadline=start+3600')!=1:raise RuntimeError('Unexpected diagnosis controller')
            revised=base.replace('diagnosis_deadline=start+3600','diagnosis_deadline=start+3570').replace('max_diagnosis_seconds=3600','max_diagnosis_seconds=3570').replace('diagnosis_limit_s=3600','diagnosis_limit_s=3570')
            local=RECORD/'diagnose_repair_comparison_stage3_r3.py';local.write_text(revised,encoding='utf-8')
            entry=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'+local.name
            with f.file(entry,'wx') as x:x.write(local.read_bytes())
            res=query(c,RESOURCE_CODE);cores=[i for i in res['idle_candidates'] if i in [90,93,94]]
            if not cores:raise RuntimeError('No idle core in the existing owned pool')
            core=cores[-1]
            command=[old(s)+'/envs/CaDA/bin/python','-B',entry,'--method','CaDA','--old-root',old(s),'--out',dest,'--cpu',str(core)]
            plan=dict(original_source_sha256=expected,original_exit_retained=True,numerical_updates_before_source_failure=0,conservative_failed_preflight_charge_s=30,remaining_diagnosis_seconds=3570,acceptance_seconds=3600,recipes=['encoding_unit_rms','author_coordinate_range'],new_output=dest,command=command,resource=res,formal_test_enabled=False,validation_allowed=False)
            write(RECORD/'plan.json',plan)
            with f.file(r5+'/CaDA_source_recovery_plan.json','wx') as x:x.write((RECORD/'plan.json').read_bytes())
            shell='export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1; cd '+shlex.quote(r+'/workspace')+'; timeout --signal=INT --kill-after=60s 7110s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(r5+'/CaDA_source_recovered_r3.log')+' 2>&1; echo $? > '+shlex.quote(r5+'/CaDA_source_recovered_r3.exit')
            ssh.execute(c,'tmux new-session -d -s compare_stage3_cada_source_recovered_r3 '+shlex.quote(shell));started=True
            event('pending_diagnosis_started',core=core,remaining_diagnosis_seconds=3570,acceptance_seconds=3600,output=dest)
        finally:f.close()
        until=time.monotonic()+7350
        while time.monotonic()<until:
            state=query(c,'import pathlib,json; p=pathlib.Path('+repr(r5+'/CaDA_source_recovered_r3.exit')+'); print(json.dumps(dict(done=p.exists(),exit=p.read_text() if p.exists() else None)))')
            if state['done']:break
            time.sleep(20)
        else:raise TimeoutError('Bounded pending diagnosis did not exit')
        code='''import pathlib,json,shutil
p=pathlib.Path(OUTPUT);parent=p.parent;copied={}
for name in ['preregistered_recipes.json','step0_before_first_update.json','after_first_update.json','actual_first_update.json','first_update_historical_comparison.json','original_epoch2.json','selected_recipe.json','diagnosis_resource_accounting.json','failure.json','repair_acceptance/train_acceptance_review.json','repair_acceptance/timeout.json','repair_acceptance/failure.json','repair_acceptance/resource_accounting.json']:
 source=p/name
 if source.exists():
  target=parent/name;assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);copied[str(target)]=str(source)
record=dict(actual_output=str(p),report_records=copied,original_missing_source_exit_retained=True,training_sequences_only_in_actual_output=True)
(parent/'source_recovered_publication.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record))'''.replace('OUTPUT',repr(dest))
        publication=query(c,code);write(RECORD/'publication.json',publication);published=True
        c.close();collector.resume();event('pending_diagnosis_complete_collector_resumed',exit=state['exit'],collector_pid=collector.pid)
        write(RECORD/'complete.json',dict(exit=state['exit'],publication=publication,collector_resumed=True,formal_test_enabled=False))
    except BaseException as e:
        write(RECORD/'failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),started=started,published=published,collector_pid=collector.pid,collector_held=started and not published))
        if not started or published:collector.resume()
        event('source_recovery_blocked',error=str(e),collector_held=started and not published);raise
if __name__=='__main__':main()
