"""Deploy the independent p07 isolated-binding payload once."""
import argparse
import ast
import datetime
import json
from pathlib import Path
import shlex
import time
import traceback
import fixed_skeleton_gap_5090 as previous

E,ROOT,transport=previous.E,previous.ROOT,previous.transport
LOCAL=E/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090'
SESSION='maskco_fixed_skeleton_gap_p07_5090'
PREPARED=ROOT/'research/paper_preparation_20261023/bottleneck_plan/incumbent_consistency_p07_execution_20261026/payload'
for name,value in (('LOCAL',LOCAL),('REMOTE',REMOTE),('SESSION',SESSION)):
    setattr(previous,name,value)
transport.LOCAL=LOCAL


def save(path,data):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)


def execute():
    if LOCAL.exists():raise FileExistsError('exclusive local p07 already exists; stop')
    LOCAL.mkdir(parents=True,exist_ok=False)
    checks=json.loads((PREPARED.parent/'integration_tests.json').read_text(encoding='utf-8'))
    if checks['status']!='PASS' or checks['tests']!=2:raise RuntimeError('Actual gate integration checks not passed')
    start=time.perf_counter();client=None
    save(LOCAL/'transport_start.json',dict(monotonic=start,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        preparation_recovery_cap_s=600,end_to_end_cap_s=2400,numeric_cap_s=1800))
    try:
        files=sorted(p for p in PREPARED.rglob('*') if p.is_file())
        names=[p.relative_to(PREPARED).as_posix() for p in files]
        expected=['inputs/P0/numerical_request_DRAFT.json','inputs/archived_contexts8_DRAFT.json',
            'inputs/start_evidence.json','inputs/adapter_regression.json','source/incumbent_adapter.py','job.sh','source/fixed_skeleton_gap_model.py',
            'source/fixed_skeleton_gap_remote.py','source/server_launcher.py',
            'source/isolated_core.py','source/return_consistency.py','source/returned_endpoint_gate.py','inputs/stage_A_identity.json']
        if sorted(names)!=sorted(expected):raise ValueError('reviewed payload file list differs')
        old_model=E/'results/static_delivery/fixed_skeleton_gap_20261026/p03_5090/payload/source/fixed_skeleton_gap_model.py'
        if (PREPARED/'source/fixed_skeleton_gap_model.py').read_bytes()!=old_model.read_bytes():
            raise ValueError('mathematical model changed from p03')
        job=(PREPARED/'job.sh').read_bytes()
        save(LOCAL/'payload_files.json',dict(source=str(PREPARED),destination=REMOTE,
            files=[dict(path=p.relative_to(PREPARED).as_posix(),bytes=p.stat().st_size) for p in files],
            total_bytes=sum(p.stat().st_size for p in files),shell_regenerated=False,credentials_included=False))
        client,_=transport.connect(ROOT/'.vscode/sftp.json')
        sf=transport.open_sftp(client)
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:pass
            else:raise FileExistsError('exclusive remote p07 exists; stop')
            transport.base.ssh.parents(sf,REMOTE)
            for path in files:
                if time.perf_counter()-start>=600:raise TimeoutError('preparation/recovery reserve exhausted')
                relative=path.relative_to(PREPARED).as_posix();target=REMOTE+'/'+relative
                transport.base.ssh.parents(sf,target.rsplit('/',1)[0])
                sf.put(str(path),target,confirm=True)
            with sf.open(REMOTE+'/job.sh','rb') as stream:actual=stream.read()
            (LOCAL/'job.remote_readback.bin').write_bytes(actual)
            record=dict(remote_file=REMOTE+'/job.sh',bytes_equal=actual==job,CR_bytes=actual.count(b'\r'),
                UTF8_BOM=actual.startswith(b'\xef\xbb\xbf'),final_LF=actual.endswith(b'\n'),bytes=len(actual))
            save(LOCAL/'job_readback.json',record)
            if not(record['bytes_equal'] and record['CR_bytes']==0 and not record['UTF8_BOM'] and record['final_LF']):
                raise ValueError('uploaded actual job bytes do not meet LF contract')
            # Direct readback also checks the remaining small reviewed files;
            # no generated source or separate fingerprint scheme is introduced.
            compared=[]
            for path in files:
                relative=path.relative_to(PREPARED).as_posix()
                with sf.open(REMOTE+'/'+relative,'rb') as stream:remote_bytes=stream.read()
                if remote_bytes!=path.read_bytes():raise ValueError('uploaded bytes differ: '+relative)
                compared.append(relative)
            save(LOCAL/'uploaded_bytes_comparison.json',dict(status='PASS',files=compared))
        finally:sf.close()
        syntax_command='/usr/bin/bash -n '+shlex.quote(REMOTE+'/job.sh')
        syntax_output=transport.remote_exec(client,syntax_command)
        save(LOCAL/'actual_remote_bash_n.json',dict(command=syntax_command,exitcode=0,stdout=syntax_output))
        code=r'''import os,sys,json,platform,shutil,inspect,ast
from pathlib import Path
r=Path(%r)
sys.path.insert(0,str(r/'source'))
import fixed_skeleton_gap_remote as worker
import server_launcher as launcher
import fixed_skeleton_gap_model as model
import incumbent_adapter
from isolated_core import core,identity
import returned_endpoint_gate
assert sys.modules['scipy.optimize._highspy._core'] is core
assert Path(core.__file__).resolve()==Path(identity['artifact']).resolve()
assert Path(returned_endpoint_gate.__file__).resolve()==r/'source/returned_endpoint_gate.py'
import profit_core,project_paths,economic_shortlist_phaseA
import numpy,scipy,psutil
expected_base=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem')
assert worker.OUT==launcher.OUT==r/'outputs'
assert worker.P0==launcher.P0==r/'inputs/P0'
assert launcher.WORKER.resolve()==Path(worker.__file__).resolve()==r/'source/fixed_skeleton_gap_remote.py'
assert Path(model.__file__).resolve()==r/'source/fixed_skeleton_gap_model.py'
assert Path(incumbent_adapter.__file__).resolve()==r/'source/incumbent_adapter.py'
assert Path(profit_core.__file__).resolve()==expected_base/'scripts/static_profit/profit_core.py'
assert Path(project_paths.__file__).resolve()==expected_base/'scripts/project_paths.py'
assert Path(economic_shortlist_phaseA.__file__).resolve()==expected_base/'scripts/static_profit/economic_shortlist_phaseA.py'
project_paths.validate_layout()
tree=ast.parse(inspect.getsource(worker.run_numeric))
node=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='manifest' for t in n.targets))
context_path=eval(compile(ast.Expression(node.value.args[0]),'<actual context path>','eval'),vars(worker))
assert context_path==launcher.P0.parent/'archived_contexts8_DRAFT.json'
request=json.loads((worker.P0/'numerical_request_DRAFT.json').read_text())
contexts=json.loads(context_path.read_text())['contexts']
ids=[c['id'] for c in contexts]
assert ids==request['context_ids_in_order'] and len(ids)==8
assert all(c['role']=='fold0/train' and c['case'] in ('r101','r201','rc101','rc201') and len(c['removed'])==10 for c in contexts)
versions=dict(python=platform.python_version(),numpy=numpy.__version__,scipy=scipy.__version__,psutil=psutil.__version__)
assert versions==dict(python='3.10.19',numpy='2.2.6',scipy='1.15.3',psutil='7.2.1')
assert sys.executable=='/home/hzeng/envs/MASKCO_env/bin/python'
tools={name:shutil.which(name) for name in ('bash','tmux','taskset','timeout')}
assert all(path=='/usr/bin/'+name for name,path in tools.items())
record=dict(status='PASS_ACTUAL_UPLOADED_PATH_VERSION_PREFLIGHT',worker_file=worker.__file__,worker_OUT=str(worker.OUT),launcher_OUT=str(launcher.OUT),worker_P0=str(worker.P0),launcher_P0=str(launcher.P0),launcher_WORKER=str(launcher.WORKER),model_file=model.__file__,profit_core_file=profit_core.__file__,project_paths_file=project_paths.__file__,independent_auditor_file=economic_shortlist_phaseA.__file__,isolated_core_file=core.__file__,build_identity=identity['build_identity'],qualified_artifact_sha256=identity['sha256'],actual_context_path=str(context_path),request_path=str(worker.P0/'numerical_request_DRAFT.json'),context_ids=ids,versions=versions,executable=sys.executable,tools=tools,original_TXT_reads=0,solver_calls=0,route_evaluations=0,forwards=0,tests_run=0,resource_admission_attempts=0)
(r/'uploaded_path_preflight.json').write_text(json.dumps(record));print(json.dumps(record))
'''%REMOTE
        preflight_command=('/usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 45s '+
            transport.base.PYTHON+' -B -c '+shlex.quote(code))
        result=json.loads(transport.remote_exec(client,preflight_command))
        save(LOCAL/'uploaded_path_preflight.json',result)
        elapsed=time.perf_counter()-start
        if elapsed>=600:raise TimeoutError('preparation/recovery reserve exhausted before launch')
        save(LOCAL/'preparation_completion.json',dict(elapsed_s=elapsed,remaining_preparation_recovery_s=600-elapsed,
            fixed_CPU=1,GPU=False,numeric_calls_before_launch=0,actual_server_tests_before_launch=0))
        launch='/usr/bin/tmux new-session -d -s '+shlex.quote(SESSION)+' '+shlex.quote('/usr/bin/bash '+shlex.quote(REMOTE+'/job.sh'))
        save(LOCAL/'start_attempt.json',dict(command=launch,attempt=1,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        transport.remote_exec(client,launch)
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,CPU=1,GPU=False,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        print(json.dumps(dict(status='START_SENT_ONCE',preflight=result['status'],CPU=1,GPU=False,remote=REMOTE)))
    except BaseException as exc:
        save(LOCAL/'deployment_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),elapsed_s=time.perf_counter()-start))
        raise
    finally:
        if client:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('execute','status','pull'))
    action=parser.parse_args().action
    if action=='execute':execute()
    elif action=='status':previous.status()
    else:previous.pull()
