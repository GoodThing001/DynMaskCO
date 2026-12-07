"""Deploy and recover the one authorized eight-pool P1 batch."""
import argparse
import datetime
import json
from pathlib import Path
import shlex
import time
import traceback
import fixed_skeleton_gap_5090 as previous

E,ROOT,transport=previous.E,previous.ROOT,previous.transport
LOCAL=E/'results/static_delivery/route_pool_recombination_20261026/r02'
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/route_pool_recombination_20261026/r02'
SESSION='maskco_route_pool_recombination_r02'
PREP=ROOT/'research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_r02_execution_20261026'
PAYLOAD=PREP/'payload'
for name,value in (('LOCAL',LOCAL),('REMOTE',REMOTE),('SESSION',SESSION)):setattr(previous,name,value)
transport.LOCAL=LOCAL


def save(path,data):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)


def execute():
    if LOCAL.exists():raise FileExistsError('exclusive local r02 exists; stop')
    LOCAL.mkdir(parents=True);start=time.perf_counter();client=None
    save(LOCAL/'transport_start.json',dict(monotonic=start,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        deployment_admission_cap_s=120,total_cap_s=600,recovery_report_cap_s=120))
    try:
        tests=previous.read(PREP/'integration_tests.json')
        if tests['status']!='PASS' or tests['tests']!=1:raise RuntimeError('new integration checks not PASS')
        manifest=previous.read(PREP/'payload_files.json')
        files=sorted(p for p in PAYLOAD.rglob('*') if p.is_file())
        if [p.relative_to(PAYLOAD).as_posix() for p in files]!=[r['path'] for r in manifest['files']]:
            raise ValueError('locked transport list differs')
        # P0 pool/model/readout bytes are inherited directly, not reconstructed for deployment.
        p0=PREP.parent/'route_pool_recombination_prepared_20261026'
        if (PAYLOAD/'source/route_pool.py').read_bytes()!=(p0/'route_pool.py').read_bytes():
            raise ValueError('P0 route-pool interface bytes changed')
        for folder in ('pools','models'):
            for p in (PAYLOAD/'inputs'/folder).glob('*.json'):
                if p.read_bytes()!=(p0/folder/p.name).read_bytes():raise ValueError('fixed input bytes changed')
        syntax='/usr/bin/bash -n '+shlex.quote(REMOTE+'/job.sh')
        preflight='/usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 45s '+transport.base.PYTHON+' -B '+shlex.quote(REMOTE+'/source/preflight.py')
        launch='/usr/bin/tmux new-session -d -s '+shlex.quote(SESSION)+' '+shlex.quote('/usr/bin/bash '+shlex.quote(REMOTE+'/job.sh'))
        save(LOCAL/'payload_files.json',manifest)
        save(LOCAL/'locked_actual_commands.json',dict(syntax=syntax,preflight=preflight,start=launch,
            CPU=1,GPU=False,resource_admission='server launcher once after actual preflight',automatic_retries=0))
        client,_=transport.connect(ROOT/'.vscode/sftp.json');sf=transport.open_sftp(client)
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:pass
            else:raise FileExistsError('exclusive remote r02 exists; stop')
            transport.base.ssh.parents(sf,REMOTE)
            for path in files:
                if time.perf_counter()-start>=120:raise TimeoutError('deployment120s exhausted')
                relative=path.relative_to(PAYLOAD).as_posix();target=REMOTE+'/'+relative
                transport.base.ssh.parents(sf,target.rsplit('/',1)[0]);sf.put(str(path),target,confirm=True)
            matched=[]
            for path in files:
                if time.perf_counter()-start>=120:raise TimeoutError('deployment120s exhausted')
                relative=path.relative_to(PAYLOAD).as_posix()
                with sf.open(REMOTE+'/'+relative,'rb') as stream:actual=stream.read()
                if actual!=path.read_bytes():raise ValueError('actual uploaded bytes differ: '+relative)
                matched.append(relative)
                if relative=='job.sh':
                    (LOCAL/'job.remote_readback.bin').write_bytes(actual)
                    record=dict(bytes_equal=True,CR_bytes=actual.count(b'\r'),UTF8_BOM=actual.startswith(b'\xef\xbb\xbf'),final_LF=actual.endswith(b'\n'))
                    save(LOCAL/'job_readback.json',record)
                    if record['CR_bytes'] or record['UTF8_BOM'] or not record['final_LF']:raise ValueError('actual job LF contract failed')
            save(LOCAL/'uploaded_byte_comparison.json',dict(status='PASS',files=matched))
        finally:sf.close()
        result=transport.remote_exec(client,syntax);save(LOCAL/'bash_n.json',dict(exitcode=0,output=result))
        if time.perf_counter()-start>=120:raise TimeoutError('preflight admission window exhausted')
        result=json.loads(transport.remote_exec(client,preflight))
        save(LOCAL/'preflight.json',result)
        if result['status']!='PASS_ACTUAL_PAYLOAD_PREFLIGHT':raise RuntimeError('actual preflight not PASS')
        elapsed=time.perf_counter()-start
        if elapsed>=115:raise TimeoutError('insufficient120s admission window; do not launch')
        deployment=dict(elapsed_s=elapsed,preflight_calls=1,total_guard_s=600,recovery_report_reserve_s=120)
        save(LOCAL/'deployment_completion.json',deployment)
        sf=transport.open_sftp(client)
        try:
            with sf.open(REMOTE+'/deployment_completion.json','w') as stream:stream.write(json.dumps(deployment))
        finally:sf.close()
        save(LOCAL/'start_attempt.json',dict(command=launch,attempt=1,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        transport.remote_exec(client,launch)
        save(LOCAL/'started.json',dict(remote=REMOTE,session=SESSION,CPU=1,GPU=False,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        print(json.dumps(dict(status='START_SENT_ONCE',deployment_s=time.perf_counter()-start,files=len(files),remote=REMOTE)))
    except BaseException as exc:
        save(LOCAL/'deployment_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),elapsed_s=time.perf_counter()-start))
        raise
    finally:
        if client:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('execute','status','pull'));args=parser.parse_args()
    if args.action=='execute':execute()
    elif args.action=='status':previous.status()
    else:previous.pull()
