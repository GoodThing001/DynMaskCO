"""Explicit corrected v2 namespace. Actual ZIP preflights mandatory before one launch."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import zipfile
import static_profit_remote as b
from gvns_qualification_remote import resources

O=b.EXT/'results/static_delivery/gvns_qualification_v2_20261022'
PLAN=b.EXT/'configs/static_delivery/gvns_qualification_execution_v2.json'
LOCAL=O/'remote/gvns02p2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,v):
    if p.exists():raise ValueError('write-once receipt exists: '+str(p))
    b.save(p,v)
def validate_sources(plan):
    assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    for n,h in plan['native_sha256'].items():assert sha(b.EXT/'scripts/static_profit'/n)==h,n
    for n,h in read(O/'protected_before.json').items():assert sha(b.ROOT/n)==h,n
    tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==60 and tests['errors']==tests['failures']==0
    for n,h in tests['source_sha256'].items():assert sha(b.EXT/n)==h,n
    assert sha(b.EXT/plan['access_policy'])==plan['access_sha256']

def build(plan):
    validate_sources(plan);LOCAL.mkdir(parents=True,exist_ok=True)
    if (LOCAL/'payload.zip').exists():raise ValueError('payload exists; no overwrite')
    lock=b.EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    assert sha(lock)==lock.with_suffix('.sha256').read_text().split()[0]
    files=[b.EXT/r['path'] for r in read(lock)['files']]+[lock,lock.with_suffix('.sha256'),PLAN,PLAN.with_suffix('.sha256'),b.EXT/plan['access_policy'],b.EXT/'scripts/project_paths.py']
    for row in read(lock)['files']:assert sha(b.EXT/row['path'])==row['sha256']
    files+=list((b.EXT/'scripts/static_profit').glob('*.py'))+list((b.ROOT/'MASKCO_code').rglob('*.py'))
    files+=[b.EXT/'tools'/n for n in ('gvns_qualification_matrix_v2.py','preflight_gvns_v2_payload.py')]
    upstream=b.EXT/'comparisons/static_coldchain/upstream/ALNS'
    files+=list((upstream/'alns').rglob('*.py'))+list(upstream.glob('LICENSE*'))
    manifest={p.relative_to(b.ROOT).as_posix():sha(p) for p in files}
    support=[Path(__file__),b.EXT/'tools/gvns_qualification_matrix_v2.py',b.EXT/'tools/preflight_gvns_v2_payload.py']
    save(O/'execution_support_lock_p2.json',dict(plan_sha256=sha(PLAN),before_launch=True,source_sha256={p.relative_to(b.ROOT).as_posix():sha(p) for p in support}))
    with zipfile.ZipFile(LOCAL/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
        for n in manifest:z.write(b.ROOT/n,n)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    root=b.ROOT/'.gvns2p2/payload_workspace'
    if root.exists():raise ValueError('local unpack namespace exists; preserve it')
    root.mkdir(parents=True)
    with zipfile.ZipFile(LOCAL/'payload.zip') as z:
        assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist());z.extractall(root)
    entry=root/'C-VRP_Cold-chainVehicleRoutingProblem/tools/preflight_gvns_v2_payload.py'
    env=dict(os.environ,CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONIOENCODING='utf-8')
    result=subprocess.run([sys.executable,'-B',str(entry),'--workspace',str(root),'--out',str(O/'payload_preflight_local_p2.json')],env=env,capture_output=True,text=True,encoding='utf-8')
    save(O/'payload_preflight_local_process_p2.json',dict(exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode:raise RuntimeError('actual local payload preflight failed; primary not started')
    save(LOCAL/'payload_receipt.json',dict(files=len(manifest),manifest=manifest,payload_sha256=sha(LOCAL/'payload.zip'),local_workspace=str(root)))
    print(json.dumps(dict(status='PAYLOAD_LOCAL_PREFLIGHT_PASS',files=len(manifest))))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['build','stage','start','probe','status','pull','raw']);a=p.parse_args();plan=read(PLAN)
    if a.action=='build':build(plan);return
    client,settings=b.ssh.connect(b.ROOT/'.vscode/sftp.json');remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/gvns_qualification_v2_20261022/gvns02p2'
    session='gvns_qualification_v2_20261022_gvns02p2'
    try:
        if a.action in ('status','pull'):
            b.status(client,remote,LOCAL,pull=a.action=='pull')
            if a.action=='pull' and (LOCAL/'download_verification.json').exists():
                sftp=client.open_sftp();manifest=read(LOCAL/'output_manifest.json');verified=[]
                for n,h in manifest.items():
                    if not n.endswith('.log'):continue
                    target=(LOCAL/n).resolve();assert target.is_relative_to(LOCAL.resolve()) and n.startswith('outputs/')
                    sftp.get(remote+'/'+n,str(target));assert sha(target)==h;verified.append(n)
                sftp.close();save(LOCAL/'worker_log_verification.json',dict(files=verified))
            return
        if a.action=='raw':
            sftp=client.open_sftp();records={}
            for source,name in [('run.log','run.raw.log'),('run.exit','run.raw.exit'),('process.exit.original','process.raw.exit.original'),('job.sh','job.remote.sh'),('output_manifest.json','output_manifest.raw.json'),('workspace/payload_manifest.json','payload_manifest.remote.json')]:
                with sftp.file(remote+'/'+source,'rb') as f:data=f.read()
                target=LOCAL/name
                if target.exists():assert target.read_bytes()==data
                else:target.write_bytes(data)
                records[source]=dict(path=target.relative_to(b.EXT).as_posix(),sha256=sha(target),bytes=len(data))
            sftp.close();save(O/'remote_evidence_receipt.json',records);print(json.dumps(dict(raw_files=len(records))));return
        validate_sources(plan)
        if a.action=='stage':
            assert read(O/'payload_preflight_local_p2.json')['status']=='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE'
            assert sha(LOCAL/'payload.zip')==read(LOCAL/'payload_receipt.json')['payload_sha256']
            if (LOCAL/'stage.json').exists():raise ValueError('already staged; no repeat')
            sftp=client.open_sftp()
            try:sftp.lstat(remote)
            except FileNotFoundError:b.ssh.parents(sftp,remote)
            else:raise ValueError('remote v2 namespace exists; preserve')
            sftp.put(str(LOCAL/'payload.zip'),remote+'/payload.zip');sftp.close()
            code="import pathlib,zipfile;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();z=zipfile.ZipFile(r/'payload.zip');assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist());z.extractall(w)"%remote
            b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code))
            entry=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/preflight_gvns_v2_payload.py'
            command='CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 '+shlex.join([b.PYTHON,'-B',entry,'--workspace',remote+'/workspace','--out',remote+'/payload_preflight_remote_p2.json'])
            result=b.ssh.execute(client,command)
            sftp=client.open_sftp();sftp.get(remote+'/payload_preflight_remote_p2.json',str(O/'payload_preflight_remote_p2.json'));sftp.close()
            assert read(O/'payload_preflight_remote_p2.json')['status']=='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE'
            save(LOCAL/'stage.json',dict(remote=remote,manifest=read(LOCAL/'payload_receipt.json')['manifest'],remote_preflight=result,
                local_preflight_sha256=sha(O/'payload_preflight_local_p2.json'),remote_preflight_sha256=sha(O/'payload_preflight_remote_p2.json')))
            print(json.dumps(dict(status='ACTUAL_REMOTE_PREFLIGHT_PASS_NO_SOLVE')));return
        res=resources(client,settings['remotePath']);folder=O/'resource_snapshots';folder.mkdir(exist_ok=True)
        snapshot=folder/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json');save(snapshot,res)
        cores=[];seen=set()
        for i in reversed(res['affinity']):
            physical=tuple(res['topology'][str(i)])
            if i<92 and res['cpu_percent'][i]<10 and physical not in seen:cores.append(i);seen.add(physical)
            if len(cores)==3:break
        if a.action=='probe':print(json.dumps(dict(cores=cores,memory_GiB=res['memory_free_GiB'],disk_GiB=res['disk_free_GiB'])));return
        if (LOCAL/'started.json').exists() or (LOCAL/'job.sh').exists():raise ValueError('v2 already started; no retry')
        assert (LOCAL/'stage.json').exists()
        for name in ('local','remote'):
            record=read(O/f'payload_preflight_{name}_p2.json');assert record['status']=='PASS_ACTUAL_PAYLOAD_IMPORT_ONLY_NO_SOLVE' and all(v==0 for v in record['protected_import_phase'].values())
        for n,h in read(O/'execution_support_lock_p2.json')['source_sha256'].items():assert sha(b.ROOT/n)==h,n
        if len(cores)<3 or res['memory_free_GiB']<8 or res['disk_free_GiB']<10:raise RuntimeError('CPU resource gate failed; remain unstarted')
        if b.ssh.execute(client,'tmux has-session -t '+session+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('tmux already exists')
        w=remote+'/workspace';ext=w+'/C-VRP_Cold-chainVehicleRoutingProblem'
        verify="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%w
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%remote
        command=[b.PYTHON,'-B',ext+'/'+plan['matrix_entry'],'--plan',ext+'/'+PLAN.relative_to(b.EXT).as_posix(),'--cores',','.join(map(str,cores)),'--out',remote+'/outputs/qualification']
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0',
            'export CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'export STATIC_PROFIT_SCOPE_FILE='+shlex.quote(ext+'/'+plan['access_policy']),'cd '+shlex.quote(w),
            b.PYTHON+' -B -c '+shlex.quote(verify)+' || exit 91',
            'timeout 900s nice -n 10 '+shlex.join(command)+' > '+shlex.quote(remote+'/run.log')+' 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+shlex.quote(remote+'/process.exit.original'),
            b.PYTHON+' -B -c '+shlex.quote(verify)+' || code=92',b.PYTHON+' -B -c '+shlex.quote(collect)+' || code=93',
            'printf "%s\\n" "$code" > '+shlex.quote(remote+'/run.exit'),'exit "$code"',''])
        (LOCAL/'job.sh').write_text(script,encoding='utf-8',newline='\n');sftp=client.open_sftp()
        with sftp.file(remote+'/job.sh','wx') as f:f.write(script)
        sftp.close();b.ssh.execute(client,'tmux new-session -d -s '+session+' bash '+shlex.quote(remote+'/job.sh'))
        record=dict(remote=remote,session=session,cores=cores,job_cap_s=900,cell_guard_s=90,gpu=False,plan_sha256=sha(PLAN),
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),resource_snapshot=res,primary_launches=1,primary_retries=0)
        save(LOCAL/'started.json',record);print(json.dumps({k:v for k,v in record.items() if k!='resource_snapshot'}))
    finally:client.close()
if __name__=='__main__':main()
