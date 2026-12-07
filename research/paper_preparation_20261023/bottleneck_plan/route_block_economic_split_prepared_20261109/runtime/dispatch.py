"""Single future-authorized local controller: deploy, run once, recover, report."""
import argparse,datetime as dt,hashlib,json,math,shlex,subprocess,sys,time,traceback,zipfile
from pathlib import Path
from canonical_split_runtime import read,write
from canonical_split_plan import TOKEN,validate,activate
from canonical_split_report import report,exit_code
from rbs_transport import (SERVER_PY,prepare,package_payload,make_job,collector,
    shared_transport,admission,preflight_command)


class Activity:
    def __init__(self,prior_s,now=time.perf_counter,*,start=None):
        self.now=now;self.start=now() if start is None else start;self.prior_s=prior_s
    def elapsed(self):return self.now()-self.start
    def remaining(self):return 36000-self.prior_s-self.elapsed()
    def require(self,seconds):
        if self.remaining()<seconds:raise TimeoutError('remaining total activity cannot cover reserved work')


def verify_acceptance(prepared):
    accepted=read(prepared/'LOCAL_ACCEPTANCE.json')
    if accepted['status']!='LOCAL_ACCEPTANCE':raise ValueError('local acceptance incomplete')
    for name,expected in accepted['runtime_sha256'].items():
        if hashlib.sha256((prepared/'runtime'/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('accepted runtime source differs: '+name)
    for name,expected in accepted['prepared_sha256'].items():
        if hashlib.sha256((prepared/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('accepted fixed plan differs: '+name)


def remote_exit(sftp,plan):
    try:
        with sftp.open(plan['paths']['root']+'/run.exit') as f:return int(f.read())
    except FileNotFoundError:return None


def stop_owned(shared,connection,sftp,plan,call):
    code=remote_exit(sftp,plan)
    if code is not None:return code
    script='''import os,signal,json,time,subprocess,sys
from pathlib import Path
import psutil
root=Path(%r)
if not (root/'owned.pid').exists():
 if subprocess.run(['tmux','has-session','-t',%r],capture_output=True).returncode!=0:
  print('NOT_STARTED');sys.exit(0)
 raise RuntimeError('owned session exists without worker identity')
pid=int((root/'owned.pid').read_text())
try:
 p=psutil.Process(pid)
 if %r not in ' '.join(p.cmdline()) or os.getpgid(pid)!=pid:raise RuntimeError('owned group identity mismatch')
 os.killpg(pid,signal.SIGTERM)
except psutil.NoSuchProcess:pass
end=time.monotonic()+10
while time.monotonic()<end and not (root/'run.exit').exists():time.sleep(.2)
if not (root/'run.exit').exists():raise RuntimeError('worker exit unconfirmed')
print((root/'run.exit').read_text())
'''%(plan['paths']['root'],plan['session'],plan['worker_entry'])
    value=call(lambda:shared.execute(connection,script),30).strip()
    return None if value=='NOT_STARTED' else int(value)


def recover(plan,attempt,shared,connection,sftp,activity,code,call):
    begin=activity.now()
    try:
        def state():
            with sftp.open(plan['paths']['outputs']+'/campaign_state.json') as f:return json.loads(f.read())['ledger']
        ledger=call(state,65)
    except FileNotFoundError:ledger={}
    closure_deadline=begin+min(activity.remaining(),3600)
    def bounded(action,limit=150):
        left=closure_deadline-activity.now()
        if left<=0:raise TimeoutError('shared closure deadline')
        return call(action,min(limit,left))
    write(attempt/'recovery_once.json',dict(started_utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
    info=json.loads(bounded(lambda:shared.transport.remote_exec(connection,
        'timeout --signal=TERM --kill-after=3s 140s taskset -c '+str(plan['runtime']['cpu'])+' '+SERVER_PY+' -B -X utf8 -c '+shlex.quote(collector(plan))),150))
    write(attempt/'collection_receipt.json',info,new=True)
    for name in ('evidence.zip','postrun_identity.json'):
        bounded(lambda n=name:sftp.get(plan['paths']['recovery']+'/'+n,str(attempt/n)),activity.remaining())
    left=closure_deadline-activity.now()
    if left<=0:raise TimeoutError('local report deadline')
    with (attempt/'finalize.log').open('xb') as log:
        completed=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).with_name('finalize_delivery.py')),
            '--attempt',str(attempt),'--numerical-exit',str(code)],stdout=log,stderr=subprocess.STDOUT,timeout=left)
    result=read(attempt/'report/summary.json')
    if completed.returncode!=exit_code(code,result):raise RuntimeError('report subprocess exit mismatch')
    ledger=(result['completion'] or result['failure'] or {}).get('ledger',{})
    closure=ledger.get('post_seconds',0)+activity.now()-begin
    shared_used=ledger.get('shared_used_s',0)
    if shared_used>928 or activity.now()-begin>3600 or closure>7200 or activity.remaining()<0:raise TimeoutError('shared/global closure protection')
    write(attempt/'recovery_receipt.json',dict(status='PASS',elapsed_s=activity.now()-begin,closure_s=closure),new=True)
    return result


def execute(prepared,authorization,*,transport_factory=shared_transport):
    invoked=time.perf_counter()
    prepared=Path(prepared).resolve()
    if authorization!=TOKEN:raise ValueError('future explicit RBS authorization required')
    ledger=read(prepared/'activity.json');activity=Activity(ledger['cumulative_activity_s'],start=invoked)
    journal=prepared/'execution_activity_once.json'
    start_record=dict(prior_activity_s=activity.prior_s,started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        started_monotonic=activity.start,global_limit_s=36000)
    write(journal,dict(status='RUNNING',**start_record),new=True)
    attempt=None;attempt_created=False
    connection=sftp=shared=plan=None;launched=False;deployed=False;code=None;first_error=None;recovery_error=None;result=None;phase='qualification'
    def call(action,limit=150):
        activity.require(.1)
        available=activity.remaining()
        if phase=='qualification':available=min(available,1800-activity.elapsed())
        elif phase=='search':available-=3600
        if available<=0:raise TimeoutError('phase deadline or recovery reserve reached')
        close=connection.close if connection is not None else lambda:None
        return shared.transport.bounded(action,min(limit,available),close)
    try:
        approval_file=prepared/'authorization_once.json'
        if not approval_file.exists():
            write(approval_file,dict(authorization=TOKEN,status='AUTHORIZED',
                source='Explicit future run command; tool-level execution approval required',
                recorded_utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
        approval=read(approval_file)
        if approval.get('authorization')!=TOKEN or approval.get('status')!='AUTHORIZED':raise ValueError('approval record required')
        draft=read(prepared/'plan_DISABLED.json');attempt=Path(draft['paths']['local_attempt'])
        if attempt.exists():raise FileExistsError('batch exists; restart prohibited')
        attempt.mkdir(parents=True);attempt_created=True
        write(attempt/'activity_start.json',start_record,new=True)
        validate(draft);verify_acceptance(prepared);activity.require(304*68+max(0.,1800-activity.elapsed())+7200)
        shared=transport_factory(draft['project'],attempt)
        connection=call(shared.connect,65);sftp=call(lambda:shared.transport.open_sftp(connection),65)
        inventory,runtime=call(lambda:admission(shared,connection));write(attempt/'admission.json',inventory,new=True)
        plan,scope=activate(draft,read(prepared/'scope_DISABLED.json'),authorization=authorization,runtime=runtime,
            prior_activity_s=activity.prior_s,start=dt.datetime.now(dt.timezone.utc),remaining_s=activity.remaining(),transport_spent_s=activity.elapsed())
        p=plan['paths']
        try:sftp.stat(p['root'])
        except FileNotFoundError:pass
        else:raise FileExistsError('remote batch already exists')
        from static_rrp_remote import parents
        call(lambda:parents(sftp,p['workspace']));deployed=True
        write(attempt/'execution.json',plan,new=True);write(attempt/'scope.json',scope,new=True)
        package_payload(plan,scope,draft['project'],prepared/'runtime',attempt/'payload.zip')
        (attempt/'job.sh').write_bytes(make_job(plan).encode('utf-8'))
        for name in ('payload.zip','job.sh'):call(lambda n=name:sftp.put(str(attempt/n),p['root']+'/'+n))
        checked=call(lambda:shared.transport.remote_exec(connection,'timeout --kill-after=3s 140s '+preflight_command(plan)),150)
        (attempt/'preflight.log').write_text(checked,encoding='utf-8')
        if checked.strip()!='PASS_RBS_ENTRY':raise ValueError('remote actual entry qualification failed')
        call(lambda:shared.transport.remote_exec(connection,'bash -n '+shlex.quote(p['root']+'/job.sh')))
        if activity.elapsed()>1800:raise TimeoutError('qualification/transport protection')
        activity.require(304*68+max(0.,1800-activity.elapsed())+7200)
        # Send remaining duration, never compare monotonic values across hosts.
        allocation=math.floor(activity.remaining()-3600-60)
        transport_s=activity.elapsed()
        write(attempt/'launch_once.json',dict(allocated_worker_s=allocation,transport_actual_s=transport_s,utc=dt.datetime.now(dt.timezone.utc).isoformat()),new=True)
        command='tmux new-session -d -s '+shlex.quote(plan['session'])+' '+shlex.quote(
            'RBS_ALLOCATED_SECONDS='+str(allocation)+' RBS_TRANSPORT_SECONDS='+str(transport_s)+' bash '+p['root']+'/job.sh')
        launched=True
        phase='search'
        call(lambda:shared.transport.remote_exec(connection,command))
        last=None
        while code is None:
            activity.require(3600)
            code=call(lambda:remote_exit(sftp,plan),65)
            if code is not None:break
            try:
                def state():
                    with sftp.open(p['outputs']+'/campaign_state.json') as f:return json.loads(f.read())
                progress=call(state,65);marker=(progress['stage'],progress['ledger']['complete_cells'])
                if marker!=last:print(json.dumps(dict(stage=marker[0],complete=marker[1])),flush=True);last=marker
            except FileNotFoundError:pass
            time.sleep(min(30,max(.01,activity.remaining()-3600)))
        phase='recovery';result=recover(plan,attempt,shared,connection,sftp,activity,code,call)
    except BaseException:
        first_error=traceback.format_exc()
        if phase=='recovery':
            recovery_error=first_error
            write(attempt/'recovery_failure.json',dict(status='NOT_COMPLETE',raw_error=recovery_error),new=True)
            if code:first_error='Worker exit '+str(code)+'; raw worker cause UNKNOWN until evidence recovery'
        if attempt_created:write(attempt/'first_failure.json',dict(status='NOT_COMPLETE',phase=phase,raw_error=first_error,launched=launched,elapsed_s=activity.elapsed()),new=True)
        if deployed and not (attempt/'recovery_once.json').exists():
            try:
                phase='recovery'
                if connection is None or not connection.get_transport().is_active():
                    connection=call(shared.connect,65);sftp=call(lambda:shared.transport.open_sftp(connection),65)
                if launched:code=stop_owned(shared,connection,sftp,plan,call)
                result=recover(plan,attempt,shared,connection,sftp,activity,code or 1,call)
            except BaseException:
                recovery_error=traceback.format_exc();write(attempt/'recovery_failure.json',dict(status='NOT_COMPLETE',raw_error=recovery_error),new=True)
    finally:
        close_errors=[]
        for handle in (sftp,connection):
            if handle:
                try:handle.close()
                except BaseException:close_errors.append(traceback.format_exc())
        status='COMPLETE' if not first_error and result and result['status']=='COMPLETE' else 'NOT_COMPLETE'
        worker_error=(result.get('failure') or {}).get('raw_error') if result else None
        if close_errors:status='NOT_COMPLETE'
        elapsed=activity.elapsed()
        remote_ledger=(result.get('completion') or result.get('failure') or {}).get('ledger',{}) if result else {}
        transport_s=read(attempt/'launch_once.json')['transport_actual_s'] if attempt_created and (attempt/'launch_once.json').exists() else None
        recovered_s=read(attempt/'recovery_receipt.json')['elapsed_s'] if attempt_created and (attempt/'recovery_receipt.json').exists() else None
        controller_overhead_s=max(0.,elapsed-transport_s-remote_ledger['worker_elapsed_s']-recovered_s) if transport_s is not None and recovered_s is not None and 'worker_elapsed_s' in remote_ledger else 'UNKNOWN'
        shared_used_s=remote_ledger.get('shared_used_s',0)+controller_overhead_s if controller_overhead_s!='UNKNOWN' else 'UNKNOWN'
        if status=='COMPLETE' and (code!=0 or shared_used_s=='UNKNOWN'):
            status='NOT_COMPLETE';first_error=first_error or 'numerical exit or activity reconstruction incomplete'
        if activity.remaining()<0 or (shared_used_s!='UNKNOWN' and shared_used_s>928):
            status='NOT_COMPLETE';first_error=first_error or 'global/shared activity protection'
        closed=dict(**start_record,status=status,decision=result['decision'] if status=='COMPLETE' else 'NOT_COMPLETE',
            execution_activity_s=elapsed,cumulative_activity_s=activity.prior_s+elapsed,
            remaining_s=36000-activity.prior_s-elapsed,numerical_exit=code,first_error=first_error or worker_error,
            worker_error=worker_error,recovery_error=recovery_error,
            controller_overhead_s=controller_overhead_s,shared_used_s=shared_used_s,
            close_errors=close_errors,closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            recovery='PASS' if attempt_created and (attempt/'recovery_receipt.json').exists() else 'NOT_APPLICABLE' if not deployed else 'NOT_COMPLETE')
        write(journal,closed)
        if attempt_created:write(attempt/'activity_close.json',closed,new=True)
    return 0 if status=='COMPLETE' else 1


def main(argv=None):
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--project',required=True);a.add_argument('--prepared',required=True)
    a=sub.add_parser('run');a.add_argument('--prepared',required=True);a.add_argument('--authorized',required=True)
    a=p.parse_args(argv)
    if a.command=='prepare':
        prepare(a.project,None,a.prepared,Path(a.prepared)/'runtime');print('PREPARED_DISABLED');return 0
    return execute(a.prepared,a.authorized)

if __name__=='__main__':raise SystemExit(main())
