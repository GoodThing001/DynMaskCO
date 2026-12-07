"""Read-only waiting and the unstarted delivery stages of the existing job."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shlex
import sys
import time
import traceback
import zipfile

ROOT=Path(__file__).resolve().parent.parent
ATTEMPT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_split_campaign_20261031/attempt01'
sys.path.insert(0,str(Path(__file__).parent/'runtime'))
sys.path.insert(0,str(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
from economic_split_runtime import read,write
from economic_split_execute import collector,stages
import contextual_removal_transport as shared

def observe():
    plan=read(ATTEMPT/'execution.json');paths=plan['paths'];short=Path(__file__).parent
    active=dt.datetime.fromisoformat(plan['active_start_utc']);deadline=dt.datetime.fromisoformat(plan['delivery_deadline_utc'])
    original=read(ATTEMPT/'delivery_failure.json')
    observed_at=dt.datetime.now(dt.timezone.utc)
    setup_s=(observed_at-active).total_seconds()-original['elapsed_s']
    write(ATTEMPT/'observer_continuation.json',dict(utc=observed_at.isoformat(),purpose='existing job read-only observation and unstarted delivery',
        original_failure='delivery_failure.json',worker_restart=False,new_admission=False,new_numerical_calls=0,
        observer_setup_post_s=setup_s,previous_identity_check_post_upper_s=30),new=True)
    shared.LOCAL=ATTEMPT;shared.transport.LOCAL=ATTEMPT
    connection=None;sftp=None;post_start=None
    try:
        connection=shared.connect();sftp=shared.transport.open_sftp(connection);last=None
        while True:
            if dt.datetime.now(dt.timezone.utc)>=deadline:raise TimeoutError('original cumulative deadline')
            try:
                with sftp.open(paths['root']+'/run.exit') as f:exit_code=int(f.read())
                break
            except FileNotFoundError:pass
            try:
                with sftp.open(paths['outputs']+'/campaign_state.json') as f:state=json.loads(f.read())
                marker=(state['stage'],state['ledger']['complete_cells'])
                if marker!=last:
                    print(json.dumps(dict(stage=marker[0],complete=marker[1],started=state['ledger']['search_starts'])),flush=True)
                    last=marker
            except FileNotFoundError:pass
            time.sleep(30)
        post_start=time.monotonic()
        write(ATTEMPT/'recovery_once.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),observer='observer_continuation.json'),new=True)
        collected={}
        def collect():
            command=f'taskset -c {plan["runtime"]["cpu"]} '+shared.PY+' -B -c '+shlex.quote(collector(plan))
            collected.update(json.loads(shared.transport.remote_exec(connection,command)))
        def download():
            for name in ('evidence.zip','postrun_identity.json'):
                sftp.get(paths['recovery']+'/'+name,str(ATTEMPT/name))
        def verify():
            if hashlib.sha256((ATTEMPT/'evidence.zip').read_bytes()).hexdigest()!=collected['archive_sha256']:
                raise ValueError('downloaded archive identity')
            with zipfile.ZipFile(ATTEMPT/'evidence.zip') as z:z.extractall(short/'recovered')
            manifest=read(short/'recovered/output_manifest.json')
            if not all(hashlib.sha256((short/'recovered'/n).read_bytes()).hexdigest()==expected for n,expected in manifest.items()):
                raise ValueError('downloaded source/output identity')
            write(ATTEMPT/'download_verification.json',dict(status='PASS',files=len(manifest),archive=collected),new=True)
        def deliver():
            from economic_split_report import report
            result=report(plan,short/'recovered/outputs',ATTEMPT/'report',identity_passed=True,exit_code=exit_code)
            saved=(result['completion'] or result['failure'])['ledger']
            post_s=saved['post_seconds']+setup_s+30+time.monotonic()-post_start
            if post_s>7200 or dt.datetime.now(dt.timezone.utc)>=deadline:raise TimeoutError('original post/total protection')
            write(ATTEMPT/'delivery_accounting.json',dict(status=result['status'],decision=result['decision'],numerical_exit=exit_code,
                preparation_upper_s=plan['historical_preparation_upper_s'],execution_actual_s=(dt.datetime.now(dt.timezone.utc)-active).total_seconds(),
                post_total_s=post_s,observer_setup_post_s=setup_s,identity_check_post_upper_s=30,
                request_totals=result['aggregate'],resource_admission=read(ATTEMPT/'admission.json'),
                original_read_only_disconnect_preserved='delivery_failure.json'),new=True)
            (ATTEMPT/'RESULTS.md').write_bytes((ATTEMPT/'report/RESULTS.md').read_bytes())
            print(json.dumps(dict(status=result['status'],decision=result['decision'],valid=result['valid_cells'])),flush=True)
            return result
        return stages(collect,download,verify,deliver)
    except BaseException:
        write(ATTEMPT/'observer_continuation_failure.json',dict(status='NOT_COMPLETE',raw_error=traceback.format_exc(),
            numerical_entry_changed=False,numerical_restarted=False,elapsed_s=(dt.datetime.now(dt.timezone.utc)-active).total_seconds()),new=True)
        raise
    finally:
        if sftp:sftp.close()
        if connection:connection.close()

if __name__=='__main__':observe()
