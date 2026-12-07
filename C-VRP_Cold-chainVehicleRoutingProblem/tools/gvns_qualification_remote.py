"""One bounded, CPU-only, isolated qualification job. No automation or retries."""
import argparse
import ast
import datetime
import hashlib
import json
import shlex
import zipfile
import static_profit_remote as b

O=b.EXT/'results/static_delivery/gvns_qualification_20261022'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def resources(client,root):
    code='''import os,psutil,shutil,platform,json,pathlib
aff=sorted(os.sched_getaffinity(0));usage=psutil.cpu_percent(interval=1,percpu=True)
top={str(i):[(pathlib.Path('/sys/devices/system/cpu/cpu'+str(i)+'/topology')/n).read_text().strip() for n in ('physical_package_id','core_id')] for i in aff}
print(json.dumps(dict(affinity=aff,cpu_percent=usage,topology=top,memory_free_GiB=psutil.virtual_memory().available/2**30,disk_free_GiB=shutil.disk_usage(%r).free/2**30,python=platform.python_version(),created_utc=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())))'''%root
    return json.loads(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code)))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['probe','start','status','pull','raw']);a=p.parse_args()
    planpath=b.EXT/'configs/static_delivery/gvns_qualification_execution_v1.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    policy=b.EXT/plan['access_policy'];assert sha(policy)==plan['access_sha256']
    local=O/'remote/gvns01';local.mkdir(parents=True,exist_ok=True)
    client,settings=b.ssh.connect(b.ROOT/'.vscode/sftp.json');remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/gvns_qualification_20261022/gvns01'
    session='gvns_qualification_20261022_gvns01'
    try:
        if a.action in ('status','pull'):
            b.status(client,remote,local,pull=a.action=='pull')
            if a.action=='pull' and (local/'download_verification.json').exists():
                sftp=client.open_sftp();manifest=read(local/'output_manifest.json');verified=[]
                for n,h in manifest.items():
                    if not n.endswith('.log'):continue
                    target=(local/n).resolve();assert target.is_relative_to(local.resolve()) and n.startswith('outputs/')
                    target.parent.mkdir(parents=True,exist_ok=True);sftp.get(remote+'/'+n,str(target));assert sha(target)==h;verified.append(n)
                sftp.close();b.save(local/'worker_log_verification.json',dict(files=verified))
            return
        if a.action=='raw':
            if (O/'remote_evidence_receipt.json').exists():raise ValueError('receipt exists')
            sftp=client.open_sftp();record={}
            for source,name in [('run.log','run.raw.log'),('run.exit','run.raw.exit'),('process.exit.original','process.raw.exit.original'),('job.sh','job.remote.sh'),('output_manifest.json','output_manifest.raw.json'),('workspace/payload_manifest.json','payload_manifest.remote.json')]:
                with sftp.file(remote+'/'+source,'rb') as f:data=f.read()
                path=local/name
                if path.exists():assert path.read_bytes()==data
                else:path.write_bytes(data)
                record[source]=dict(path=path.relative_to(b.EXT).as_posix(),sha256=sha(path),bytes=len(data))
            sftp.close();assert int((local/'run.raw.exit').read_text())==read(local/'download_verification.json')['exit_code']
            b.save(O/'remote_evidence_receipt.json',record);print(json.dumps(dict(raw_files=len(record))));return
        res=resources(client,settings['remotePath']);snap=O/'resource_snapshots';snap.mkdir(exist_ok=True)
        path=snap/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json');b.save(path,res)
        candidates=[i for i in res['affinity'] if i<92 and res['cpu_percent'][i]<10];cores=[];seen=set()
        for i in reversed(candidates):
            physical=tuple(res['topology'][str(i)])
            if physical not in seen:cores.append(i);seen.add(physical)
            if len(cores)==3:break
        if a.action=='probe':print(json.dumps(dict(cores=cores,memory_GiB=res['memory_free_GiB'],disk_GiB=res['disk_free_GiB'],snapshot=str(path))));return
        if any((local/n).exists() for n in ('payload.zip','stage.json','started.json')):raise ValueError('already staged/started; no retry')
        if len(cores)<3 or res['memory_free_GiB']<8 or res['disk_free_GiB']<10:raise RuntimeError('CPU/RAM/disk admission failed; no launch')
        if b.ssh.execute(client,'tmux has-session -t '+session+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux exists')
        for n,h in plan['native_sha256'].items():assert sha(b.EXT/'scripts/static_profit'/n)==h,n
        for n,h in read(O/'protected_before.json').items():assert sha(b.ROOT/n)==h,n
        tests=read(O/'datafree_tests_v2/result.json');assert tests['tests']==41 and tests['failures']==tests['errors']==0
        for n,h in tests['source_sha256'].items():assert sha(b.EXT/n)==h
        lock=b.EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
        assert sha(lock)==lock.with_suffix('.sha256').read_text().split()[0]
        for row in read(lock)['files']:assert sha(b.EXT/row['path'])==row['sha256']
        tools=[b.EXT/'tools/gvns_qualification_matrix.py',b.EXT/'tools/gvns_qualification_remote.py']
        for path in tools:ast.parse(path.read_text(encoding='utf-8'))
        b.save(O/'execution_support_lock.json',dict(plan_sha256=sha(planpath),before_launch=True,source_sha256={p.relative_to(b.ROOT).as_posix():sha(p) for p in tools}))
        files=[b.EXT/row['path'] for row in read(lock)['files']]+[lock,lock.with_suffix('.sha256'),planpath,planpath.with_suffix('.sha256'),policy,b.EXT/'scripts/project_paths.py']
        files+=list((b.EXT/'scripts/static_profit').glob('*.py'))+tools
        # CPU-only still obeys project_paths' upstream directory contract.
        # This post-failure repair is not permission to retry gvns01.
        files+=list((b.ROOT/'MASKCO_code').rglob('*.py'))
        upstream=b.EXT/'comparisons/static_coldchain/upstream/ALNS'
        files+=list((upstream/'alns').rglob('*.py'))+list(upstream.glob('LICENSE*'))
        manifest={p.relative_to(b.ROOT).as_posix():sha(p) for p in files}
        with zipfile.ZipFile(local/'payload.zip','x',zipfile.ZIP_DEFLATED) as z:
            for n in manifest:z.write(b.ROOT/n,n)
            z.writestr('payload_manifest.json',json.dumps(manifest))
        sftp=client.open_sftp()
        try:sftp.lstat(remote)
        except FileNotFoundError:b.ssh.parents(sftp,remote)
        else:raise ValueError('remote namespace exists; no overwrite')
        sftp.put(str(local/'payload.zip'),remote+'/payload.zip');sftp.close()
        unpack="import pathlib,zipfile,json,hashlib;r=pathlib.Path(%r);w=r/'workspace';w.mkdir();z=zipfile.ZipFile(r/'payload.zip');assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist());z.extractall(w);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%remote
        b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(unpack))
        layout="import sys;sys.path.insert(0,%r);from project_paths import validate_layout;validate_layout()"%(remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts')
        b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(layout))
        b.save(local/'stage.json',dict(remote=remote,manifest=manifest,layout_contract_validated_before_launch=True))
        w=remote+'/workspace';ext=w+'/C-VRP_Cold-chainVehicleRoutingProblem';runtime_plan=ext+'/'+planpath.relative_to(b.EXT).as_posix()
        verify="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%w
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%remote
        command=[b.PYTHON,'-B',ext+'/tools/gvns_qualification_matrix.py','--plan',runtime_plan,'--cores',','.join(map(str,cores)),'--out',remote+'/outputs/qualification']
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0',
            'export CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'export STATIC_PROFIT_SCOPE_FILE='+shlex.quote(ext+'/'+plan['access_policy']),'cd '+shlex.quote(w),
            b.PYTHON+' -B -c '+shlex.quote(verify)+' || exit 91',
            'timeout 900s nice -n 10 '+shlex.join(command)+' > '+shlex.quote(remote+'/run.log')+' 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+shlex.quote(remote+'/process.exit.original'),
            b.PYTHON+' -B -c '+shlex.quote(verify)+' || code=92',b.PYTHON+' -B -c '+shlex.quote(collect)+' || code=93',
            'printf "%s\\n" "$code" > '+shlex.quote(remote+'/run.exit'),'exit "$code"',''])
        (local/'job.sh').write_text(script,encoding='utf-8',newline='\n');sftp=client.open_sftp()
        with sftp.file(remote+'/job.sh','wx') as f:f.write(script)
        sftp.close();b.ssh.execute(client,'tmux new-session -d -s '+session+' bash '+shlex.quote(remote+'/job.sh'))
        record=dict(remote=remote,session=session,cores=cores,job_cap_s=900,gpu=False,plan_sha256=sha(planpath),
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),resource_snapshot=res)
        b.save(local/'started.json',record);print(json.dumps({k:v for k,v in record.items() if k!='resource_snapshot'}))
    finally:client.close()

if __name__=='__main__':main()
