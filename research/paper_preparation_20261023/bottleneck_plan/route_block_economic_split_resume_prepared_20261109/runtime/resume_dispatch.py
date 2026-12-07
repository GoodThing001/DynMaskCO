"""Local one-shot submission and read-only attach/recovery for attempt02."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
import zipfile

from canonical_split_plan import TOKEN, activate, validate
from canonical_split_runtime import read, write
from rbs_transport import SERVER_PY, admission, package_payload, preflight_command, shared_transport
from resume_contract import PRIOR, require

PREPARED = Path(__file__).resolve().parents[1]


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def local_boot():
    import psutil
    return psutil.boot_time()


def execute_script(shared, connection, code):
    return shared.execute(connection, code)


def clock_sample(shared, connection):
    return json.loads(execute_script(shared,connection,
        "import json,time;from pathlib import Path;"
        "print(json.dumps(dict(now=time.perf_counter(),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())))"))


def resources(shared, connection, draft):
    inventory, _ = admission(shared,connection)
    old = draft['resume']['original_runtime']
    gpu = next((row.split(',') for row in inventory['gpus'].splitlines() if row.split(',')[1].strip()==old['gpu_uuid']),None)
    require(gpu is not None and '5090' in gpu[2] and float(gpu[3])>=5120, 'original shared 5090 not admissible')
    require(old['cpu'] in inventory['cpus'] and old['threads']==1, 'original CPU affinity unavailable')
    return inventory,dict(old,gpu_index=int(gpu[0]))


def build_payload(plan, scope, prepared, target):
    package_payload(plan,scope,plan['project'],prepared/'runtime',target)
    resume = plan['resume']
    archive = Path(resume['archive'])
    require(hashlib.sha256(archive.read_bytes()).hexdigest()==resume['archive_sha256'], 'historical archive changed')
    # Rewrite the manifest once as we add the exact archived producers used by the worker.
    pending = target.with_suffix('.pending')
    with zipfile.ZipFile(target) as src, zipfile.ZipFile(archive) as history, zipfile.ZipFile(pending,'x',zipfile.ZIP_DEFLATED) as dst:
        manifest = json.loads(src.read('payload_manifest.json'))
        historical_manifest = json.loads(history.read('output_manifest.json'))
        runtime_members = {'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+p.name
                           for p in (prepared/'runtime').glob('*.py')}
        for name,digest in manifest.items():
            if name not in runtime_members and name not in ('execution.json','scope.json'):
                require(historical_manifest.get('source/'+name)==digest,'frozen input differs: '+name)
        for n in src.namelist():
            if n!='payload_manifest.json':
                dst.writestr(n,src.read(n))
        for n in resume['files']:
            name = 'history/outputs/'+n
            data = history.read('outputs/'+n)
            dst.writestr(name,data)
            manifest[name] = hashlib.sha256(data).hexdigest()
        dst.writestr('payload_manifest.json',json.dumps(manifest))
    pending.replace(target)


def remote_submit_code(plan):
    args = [SERVER_PY,'-B','-X','utf8',plan['worker_entry'],'--supervise',
            '--plan',plan['paths']['workspace']+'/execution.json','--out',plan['paths']['outputs']]
    return f"""from pathlib import Path
import json,subprocess,time
root=Path({plan['paths']['root']!r})
clock={plan['resume']['remote_clock']!r}
assert clock['boot_id']==Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert time.perf_counter()<clock['qualification_deadline']
with (root/'submit_intent.json').open('x') as f:
 json.dump(dict(job={plan['session']!r},monotonic=time.perf_counter()),f)
subprocess.run({['tmux','new-session','-d','-s',plan['session'],shlex.join(args)]!r},check=True,timeout=10)
for _ in range(40):
 f=root/'launch_receipt.json'
 if f.exists():
  try:
   print(json.dumps(json.loads(f.read_text())))
   break
  except ValueError:pass
 time.sleep(.1)
else:
 print(json.dumps(dict(status='UNKNOWN',job={plan['session']!r})))
"""


def remote_status_code(draft):
    return f"""from pathlib import Path
import json,time
r=Path({draft['paths']['root']!r})
names={{'intent':'submit_intent.json','launch':'launch_receipt.json','exit':'exit_receipt.json',
 'archive':'archive_receipt.json','archive_failure':'archive_failure.json','progress':'outputs/campaign_state.json',
 'failure':'outputs/failure.json','supervisor_failure':'supervisor_failure.json'}}
result=dict(job={draft['session']!r})
for k,n in names.items():
 p=r/n
 if p.is_file():
  try: result[k]=json.loads(p.read_text())
  except ValueError: pass
for k in ('launch','exit','archive','intent'):
 if k in result: assert result[k]['job']==result['job']
result['clock']=dict(now=time.perf_counter(),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())
result['status']='ARCHIVED' if 'archive' in result else 'EXITED' if 'exit' in result else 'LAUNCHED' if 'launch' in result else 'UNKNOWN'
print(json.dumps(result))
"""


def connect(shared, allowance):
    left = min(65,allowance())
    if left<=0:
        raise TimeoutError('continuation connection deadline')
    conn = shared.transport.bounded(shared.connect,left,lambda:None)
    def call(action, limit=150):
        left = min(limit,allowance())
        if left<=0:
            raise TimeoutError('continuation activity deadline')
        return shared.transport.bounded(action,left,conn.close)
    return conn,call


def submit(prepared, draft, authorization, *, transport_factory=shared_transport,
           clock=time.perf_counter):
    invoked = clock()
    require(authorization==TOKEN,'separate explicit continuation authorization required')
    validate(draft)
    acceptance = read(prepared/'LOCAL_ACCEPTANCE.json')
    require(acceptance['status']=='LOCAL_ACCEPTANCE','continuation acceptance')
    for n,h in acceptance['locked_files'].items():
        require(hashlib.sha256((prepared/n).read_bytes()).hexdigest()==h,'accepted file changed: '+n)
    prior = read(prepared/'activity.json')['cumulative_activity_s']
    require(PRIOR<=prior<=PRIOR+1800,'continuation preparation budget')
    limits = draft['resume']['phase_remaining']
    require(36000-prior>=limits['qualification']+117*68+limits['post']+limits['recovery'],
            'remaining global wall budget')
    a = Path(draft['paths']['local_attempt'])
    a.mkdir(parents=True,exist_ok=False)
    write(a/'local_submit_intent.json',dict(job=draft['session'],prior_wall_s=prior,started_utc=utc(),
          started_monotonic=invoked,local_boot_s=local_boot(),original_attempt='attempt01'),new=True)
    shared = transport_factory(draft['project'],a)
    allowance = lambda: limits['qualification']-(clock()-invoked)
    conn = None
    try:
        conn,call = connect(shared,allowance)
        sftp = call(lambda:shared.transport.open_sftp(conn),65)
        anchor = call(lambda:clock_sample(shared,conn),30)
        upper = clock()-invoked
        available = 36000-prior-upper
        inventory,runtime = call(lambda:resources(shared,conn,draft),30)
        write(a/'admission.json',dict(inventory=inventory,selected=runtime,recorded_utc=utc()),new=True)
        plan,scope = activate(draft,read(prepared/'scope_DISABLED.json'),authorization=TOKEN,
            runtime=runtime,prior_activity_s=prior,
            start=dt.datetime.now(dt.timezone.utc),remaining_s=available,transport_spent_s=upper)
        plan['resume']['remote_clock'] = dict(anchor=anchor['now'],boot_id=anchor['boot_id'],
            intake_upper_s=upper,global_deadline=anchor['now']+available,
            numerical_deadline=anchor['now']+available-limits['recovery']-3,
            qualification_deadline=anchor['now']+limits['qualification']-upper)
        write(a/'execution.json',plan,new=True)
        p = plan['paths']
        call(lambda:sftp.mkdir(p['root']),30)
        call(lambda:sftp.mkdir(p['workspace']),30)
        build_payload(plan,scope,prepared,a/'payload.zip')
        call(lambda:sftp.put(str(a/'payload.zip'),p['root']+'/payload.zip'))
        check = preflight_command(plan)
        qualified = call(lambda:shared.transport.remote_exec(conn,'timeout --kill-after=3s 140s '+check))
        require(qualified.strip()=='PASS_RBS_ENTRY','remote qualification')
        write(a/'qualification.json',dict(status='PASS_RBS_ENTRY',runtime=plan['runtime'],utc=utc()),new=True)
        # A failed response is ambiguous. The only follow-up is remote_status_code.
        write(a/'launch_request.json',dict(job=plan['session'],utc=utc()),new=True)
        result = json.loads(call(lambda:execute_script(shared,conn,remote_submit_code(plan)),25))
        require(result['job']==plan['session'],'launch receipt identity')
        if result.get('status')=='UNKNOWN':
            raise RuntimeError('durable launch response not yet visible')
        write(a/'launch_receipt.json',result,new=True)
        return dict(status='LAUNCHED',**result)
    except BaseException as error:
        sent = (a/'launch_request.json').exists()
        record = dict(status='UNKNOWN' if sent else 'NOT_COMPLETE',job=draft['session'],
                      error=f'{type(error).__name__}: {error}',utc=utc(),launch_requested=sent,
                      known_local_activity_s=clock()-invoked)
        write(a/'submission_issue.json',record,new=True)
        if sent and isinstance(error,Exception):
            try:
                if conn is not None:
                    conn.close()
                conn,call = connect(shared,allowance)
                observed = query(shared,conn,call,draft)
                if 'launch' in observed:
                    write(a/'launch_receipt.json',observed['launch'],new=True)
                    return dict(status=observed['status'],job=draft['session'],launch=observed['launch'])
            except Exception as lookup_error:
                write(a/'submission_lookup_issue.json',dict(status='UNKNOWN',
                      error=f'{type(lookup_error).__name__}: {lookup_error}'),new=True)
        if not sent:
            elapsed = clock()-invoked
            write(a/'delivery_close.json',dict(record,decision='NOT_COMPLETE',search_starts=0,
                  recovery='NOT_APPLICABLE',continuation_actual_s=elapsed,
                  cumulative_activity_s=prior+elapsed,remaining_s=36000-prior-elapsed),new=True)
        return record
    finally:
        if conn is not None:
            conn.close()


def query(shared, conn, call, draft):
    result = json.loads(call(lambda:execute_script(shared,conn,remote_status_code(draft)),30))
    require(result['job']==draft['session'],'observed job identity')
    return result


def close_failed_recovery(attempt, intent, state, elapsed, error):
    cumulative = intent['prior_wall_s']+elapsed
    result = dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',job=intent['job'],
                  worker_exit=state['exit']['worker_exit'],recovery='NOT_COMPLETE',
                  failure=state.get('failure') or state.get('supervisor_failure'),
                  recovery_error=error,continuation_actual_s=elapsed,
                  cumulative_activity_s=cumulative,remaining_s=36000-cumulative)
    write(attempt/'delivery_close.json',result,new=True)
    return result


def attached(draft, action, *, transport_factory=shared_transport, clock=time.perf_counter):
    a = Path(draft['paths']['local_attempt'])
    intent = read(a/'local_submit_intent.json')
    require(intent['job']==draft['session'],'original submission identity')
    if action=='recover-existing' and (a/'delivery_close.json').exists():
        return read(a/'delivery_close.json')
    shared = transport_factory(draft['project'],a)
    begin = clock()
    same_boot = abs(local_boot()-intent['local_boot_s'])<=2 and begin>=intent['started_monotonic']
    if not same_boot:
        return dict(status='UNKNOWN',job=draft['session'],activity_actual_s='UNKNOWN',
                    error='local clock epoch unavailable for a bounded attachment')
    allowance = lambda: min(90-(clock()-begin),36000-intent['prior_wall_s']-
                            (clock()-intent['started_monotonic']))
    conn = None
    state = None
    try:
        conn,call = connect(shared,allowance)
        state = query(shared,conn,call,draft)
        if action=='observe-existing':
            return state
        if state['status']!='ARCHIVED':
            if 'archive_failure' in state and 'exit' in state:
                return close_failed_recovery(a,intent,state,clock()-intent['started_monotonic'],
                                             state['archive_failure'])
            return dict(status='UNKNOWN',job=draft['session'],observed=state)
        plan = read(a/'execution.json')
        sample = state['clock']
        window = plan['resume']['remote_clock']
        require(sample['boot_id']==window['boot_id'],'remote epoch unknown; retain UNKNOWN elapsed')
        snapshot_at = clock()
        elapsed = snapshot_at-intent['started_monotonic']
        # The whole query bounds the uncertain remote-to-local handoff for the recovery phase.
        recovery_upper = sample['now']-state['exit']['exited_monotonic']+(snapshot_at-begin)
        prior = intent['prior_wall_s']
        allowed = min(36000-prior-elapsed,plan['resume']['phase_remaining']['recovery']-recovery_upper)
        if allowed<=0:
            return close_failed_recovery(a,intent,state,elapsed,'original cumulative recovery/global protection')
        allowance = lambda: allowed-(clock()-snapshot_at)
        sftp = call(lambda:shared.transport.open_sftp(conn),65)
        archive = a/'evidence.zip'
        receipt = state['archive']
        if not archive.exists():
            tmp = a/'evidence.zip.part'
            call(lambda:sftp.get(plan['paths']['recovery']+'/evidence.zip',str(tmp)),allowance())
            require(hashlib.sha256(tmp.read_bytes()).hexdigest()==receipt['archive_sha256'],'archive transfer mismatch')
            tmp.replace(archive)
        write(a/'collection_receipt.json',receipt)
        elapsed_record = dict(prior_wall_s=prior,activity_at_snapshot_s=elapsed,
                              recovery_upper_at_snapshot_s=recovery_upper,
                              local_snapshot_monotonic=snapshot_at,recovery_limit_s=plan['resume']['phase_remaining']['recovery'])
        write(a/'recovery_clock.json',elapsed_record)
        try:
            finished = subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).with_name('resume_delivery.py')),
                                      '--attempt',str(a)],timeout=max(.001,allowance()))
        except subprocess.TimeoutExpired:
            if (a/'delivery_close.json').exists():
                return read(a/'delivery_close.json')
            return close_failed_recovery(a,intent,state,clock()-intent['started_monotonic'],
                                         'report exceeded remaining recovery/global protection')
        result = read(a/'delivery_close.json')
        require(finished.returncode==(0 if result['status']=='COMPLETE' else 1),'delivery exit disagreement')
        return result
    except Exception as error:
        from canonical_split_runtime import append
        status = 'NOT_COMPLETE' if (action=='recover-existing' and state and 'exit' in state) else 'UNKNOWN'
        failure = dict(action=action,status=status,utc=utc(),error=f'{type(error).__name__}: {error}',
                       observed_failure=(state or {}).get('failure') or (state or {}).get('supervisor_failure'))
        append(a/'attach_issues.jsonl',failure)
        return dict(failure,job=draft['session'])
    finally:
        if conn is not None:
            conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=('submit-once','observe-existing','recover-existing'))
    parser.add_argument('--prepared',type=Path,required=True)
    parser.add_argument('--authorized')
    parser.add_argument('--job')
    args = parser.parse_args(argv)
    prepared = args.prepared.resolve()
    require(prepared==PREPARED,'absolute prepared identity')
    draft = read(prepared/'plan_DISABLED.json')
    if args.action=='submit-once':
        result = submit(prepared,draft,args.authorized)
    else:
        require(args.job==draft['session'],'explicit existing job identity')
        result = attached(draft,args.action)
    print(json.dumps(result,ensure_ascii=False))
    if result['status']=='UNKNOWN':
        return 2
    return int(result['status']=='NOT_COMPLETE')


if __name__=='__main__':
    raise SystemExit(main())

