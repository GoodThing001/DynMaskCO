"""One server-location amendment for the fixed-skeleton existence diagnostic."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import traceback
import zipfile
import action_calibration_t2_resume as transport

E,ROOT=transport.E,transport.ROOT
LOCAL=E/'results/static_delivery/fixed_skeleton_gap_20261026/p03_5090'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p03_5090'
SESSION='maskco_fixed_skeleton_gap_p03_5090'
transport.LOCAL=LOCAL


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path,data):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2)


def execute():
    if (LOCAL/'deployment_attempt.json').exists():raise ValueError('one deployment already attempted; stop')
    save(LOCAL/'deployment_attempt.json',dict(attempts=1,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    client=None
    try:
        client,_=transport.connect(ROOT/'.vscode/sftp.json')
        sf=transport.open_sftp(client)
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:pass
            else:raise FileExistsError('exclusive server batch exists; stop')
            transport.base.ssh.parents(sf,REMOTE)
            for row in read(LOCAL/'payload_files.json')['files']:
                target=REMOTE+'/'+row['path']
                transport.base.ssh.parents(sf,target.rsplit('/',1)[0])
                sf.put(str(LOCAL/'payload'/row['path']),target,confirm=True)
        finally:sf.close()
        code='''import os,json,hashlib,sys,importlib.metadata,psutil
from pathlib import Path
r=Path(%r);plan=json.loads((r/'execution_amendment.json').read_text());base=Path(plan['read_only_base_workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem'
for name,expected in plan['source_identity'].items():
 assert hashlib.sha256((base/name).read_bytes()).hexdigest()==expected,name
sys.path[:0]=[str(r/'source'),str(base/'scripts'),str(base/'scripts/static_profit')]
import fixed_skeleton_gap_remote as worker
from project_paths import validate_layout
validate_layout()
import fixed_skeleton_gap_model,profit_core,economic_shortlist_phaseA
assert Path(fixed_skeleton_gap_model.__file__).resolve()==r/'source/fixed_skeleton_gap_model.py'
assert worker.OUT==r/'outputs' and worker.P0==r/'inputs/P0'
assert importlib.metadata.version('scipy')=='1.15.3'
prior=json.loads((r/'inputs/p01_tests.json').read_text());assert prior['status']=='PASS' and prior['tests']==10
allowed=sorted(os.sched_getaffinity(0));loads=psutil.cpu_percent(interval=.5,percpu=True);cpu=min(allowed,key=lambda c:(loads[c],c))
record=dict(status='PASS_IMPORT_PATH_SOURCE_PREFLIGHT',cpu=cpu,initial_cpu_percent=loads[cpu],source_identity_files=len(plan['source_identity']),model_module=fixed_skeleton_gap_model.__file__,base_workspace=str(base),scipy=importlib.metadata.version('scipy'),original_instance_loads=0,route_evaluations=0,solver_calls=0,forwards=0,tests_repeated=0)
(r/'preflight.json').write_text(json.dumps(record));print(json.dumps(record))
'''%REMOTE
        value=json.loads(transport.remote_exec(client,transport.base.PYTHON+' -B -c '+shlex.quote(code)))
        save(LOCAL/'remote_preflight.json',value)
        if value['status']!='PASS_IMPORT_PATH_SOURCE_PREFLIGHT':raise RuntimeError('remote preflight failed')
        worker=[transport.base.PYTHON,'-B',REMOTE+'/source/server_launcher.py']
        command='taskset -c '+str(value['cpu'])+' timeout --kill-after=2s 1800s '+' '.join(map(shlex.quote,worker))
        job='\n'.join(['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export PYTHONDONTWRITEBYTECODE=1',
            'date -u +%Y-%m-%dT%H:%M:%SZ > '+shlex.quote(REMOTE+'/started_utc.txt'),
            command+' > '+shlex.quote(REMOTE+'/run.log')+' 2>&1','rc=$?',
            'printf "%s\\n" "$rc" > '+shlex.quote(REMOTE+'/run.exit'),'exit "$rc"',''])
        (LOCAL/'job.sh').write_text(job,encoding='utf-8')
        save(LOCAL/'actual_launch_command.json',dict(command=command,session=SESSION,cpu=value['cpu'],GPU=False,resource_admission='launcher once'))
        sf=transport.open_sftp(client)
        try:sf.put(str(LOCAL/'job.sh'),REMOTE+'/job.sh',confirm=True)
        finally:sf.close()
        launch='tmux new-session -d -s '+shlex.quote(SESSION)+' '+shlex.quote('bash '+shlex.quote(REMOTE+'/job.sh'))
        save(LOCAL/'start_attempt.json',dict(command=launch,attempt=1))
        transport.remote_exec(client,launch)
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,cpu=value['cpu'],utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),retry=False))
        print(json.dumps(dict(status='STARTED_ONCE',remote=REMOTE,session=SESSION,cpu=value['cpu'],GPU=False)))
    except BaseException as exc:
        save(LOCAL/'deployment_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        raise
    finally:
        if client:client.close()


def status():
    client,_=transport.connect(ROOT/'.vscode/sftp.json')
    try:
        code='''from pathlib import Path
import json,subprocess
r=Path(%r);out=r/'outputs'
record=dict(exited=(r/'run.exit').exists(),exitcode=(r/'run.exit').read_text().strip() if (r/'run.exit').exists() else None,tmux_present=subprocess.run(['tmux','has-session','-t',%r],capture_output=True).returncode==0)
for name in ('current_stage.json','counts.json','summary.json','process_completion.json','failure.json','launcher_failure.json','resource.json'):
 p=out/name
 if p.exists():
  data=json.loads(p.read_text());record[name]={k:v for k,v in data.items() if k not in ('complete_contexts','all_contexts','traceback','cpu_allowed_before','M_records','route_results')}
print(json.dumps(record))
'''%(REMOTE,SESSION)
        value=json.loads(transport.remote_exec(client,transport.base.PYTHON+' -B -c '+shlex.quote(code)))
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        save(LOCAL/('status_'+stamp+'.json'),value)
        print(json.dumps(value,ensure_ascii=False))
        return value
    finally:client.close()


def pull():
    if (LOCAL/'download').exists():raise FileExistsError('download exists; no overwrite')
    client,_=transport.connect(ROOT/'.vscode/sftp.json')
    try:
        code='''from pathlib import Path
import zipfile,json,hashlib
r=Path(%r);assert (r/'run.exit').exists(),'main still running'
target=r/'result_bundle.zip';assert not target.exists(),'collection already made'
files=[p for p in r.rglob('*') if p.is_file() and p!=target]
with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,p.relative_to(r).as_posix())
print(json.dumps(dict(files=len(files),bytes=target.stat().st_size,sha256=hashlib.sha256(target.read_bytes()).hexdigest())))
'''%REMOTE
        manifest=json.loads(transport.remote_exec(client,transport.base.PYTHON+' -B -c '+shlex.quote(code)))
        save(LOCAL/'result_bundle_identity.json',manifest)
        sf=transport.open_sftp(client)
        try:sf.get(REMOTE+'/result_bundle.zip',str(LOCAL/'result_bundle.zip'))
        finally:sf.close()
        if hashlib.sha256((LOCAL/'result_bundle.zip').read_bytes()).hexdigest()!=manifest['sha256']:
            raise ValueError('download archive SHA mismatch')
        with zipfile.ZipFile(LOCAL/'result_bundle.zip') as z:z.extractall(LOCAL/'download')
        save(LOCAL/'download_verification.json',dict(status='PASS_ARCHIVE_SHA',files=manifest['files'],sha256=manifest['sha256']))
        print(json.dumps(dict(status='DOWNLOADED_SHA_PASS',files=manifest['files'],local=str(LOCAL/'download'))))
    finally:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('execute','status','pull'))
    {'execute':execute,'status':status,'pull':pull}[parser.parse_args().action]()
