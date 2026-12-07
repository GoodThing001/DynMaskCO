"""One serial, single-GPU MASKCO refresh diagnostic in an owned tmux."""
import argparse
import datetime
import hashlib
import json
import shlex
import zipfile
import static_profit_remote as b

O=b.EXT/'results/static_delivery/heatmap_refresh_20261022'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))

def probe(client,root):
    p=b.resource_probe(client)
    p['compute_apps']=b.ssh.execute(client,'nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv,noheader,nounits')
    code='import shutil,json;print(json.dumps(dict(disk_free_GB=shutil.disk_usage(%r).free/2**30)))'%root
    p.update(json.loads(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code))))
    return p

def stage(client,remote,local,planpath,scopepath):
    lock=b.EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
    files=[b.EXT/r['path'] for r in read(lock)['files']]+[lock,lock.with_suffix('.sha256')]
    files+=list((b.EXT/'scripts/static_profit').glob('*.py'))+list((b.ROOT/'MASKCO_code').rglob('*.py'))
    files+=[b.EXT/'scripts/project_paths.py',planpath,planpath.with_suffix('.sha256'),scopepath,O/'tests_pass/result.json',
        b.EXT/'scripts/tests/test_heatmap_refresh.py',b.EXT/'scripts/tests/test_static_profit_scope.py',b.EXT/'tools/test_heatmap_refresh_datafree.py']
    manifest={p.relative_to(b.ROOT).as_posix():sha(p) for p in files}
    payload=local/'payload.zip'
    with zipfile.ZipFile(payload,'x',zipfile.ZIP_DEFLATED) as z:
        for n in manifest:z.write(b.ROOT/n,n)
        z.writestr('payload_manifest.json',json.dumps(manifest))
    sftp=client.open_sftp()
    try:
        try:sftp.lstat(remote)
        except FileNotFoundError:b.ssh.parents(sftp,remote)
        else:raise ValueError('remote namespace already exists; never overwrite/retry')
        sftp.put(str(payload),remote+'/payload.zip')
    finally:sftp.close()
    code='''import pathlib,zipfile,json,hashlib
r=pathlib.Path(%r);w=r/'workspace';w.mkdir()
with zipfile.ZipFile(r/'payload.zip') as z:
 assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
 z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
print(len(m))'''%remote
    count=int(b.ssh.execute(client,b.PYTHON+' -B -c '+shlex.quote(code)))
    b.save(local/'stage.json',dict(remote=remote,manifest=manifest,remote_verified_files=count,credentials_in_payload=False,
        unused_teacher_files_staged=False,validation_results_staged=False,whole_freeze_bytes_for_integrity_only=True))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['probe','resource-snapshot','start','status','pull','raw']);p.add_argument('--gpu-index',type=int,choices=[0,1]);p.add_argument('--expected-gpu-uuid');args=p.parse_args()
    planpath=b.EXT/'configs/static_delivery/heatmap_refresh_execution_v1.json';plan=read(planpath)
    assert sha(planpath)==planpath.with_suffix('.sha256').read_text().split()[0]
    scopepath=b.EXT/plan['access_policy'];assert sha(scopepath)==plan['access_policy_sha256']
    local=O/'remote/refresh01';local.mkdir(parents=True,exist_ok=True)
    client,settings=b.ssh.connect(b.ROOT/'.vscode/sftp.json')
    remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/heatmap_refresh_20261022/refresh01'
    session='heatmap_refresh_20261022_refresh01'
    assert plan['runtime_scope_path'].startswith(remote+'/workspace/')
    try:
        if args.action in ('status','pull'):
            b.status(client,remote,local,pull=args.action=='pull')
            if args.action=='pull' and (local/'download_verification.json').exists():
                sftp=client.open_sftp();downloaded=[]
                for name,h in read(local/'output_manifest.json').items():
                    if not name.endswith('.npz'):continue
                    target=local/name;target.parent.mkdir(parents=True,exist_ok=True)
                    sftp.get(remote+'/'+name,str(target));assert sha(target)==h;downloaded.append(name)
                sftp.close();b.save(local/'first_forward_download.json',dict(files=downloaded))
            return
        if args.action=='raw':
            sftp=client.open_sftp();files={}
            for name in ('run.log','run.exit','process.exit.original','job.sh'):
                with sftp.file(remote+'/'+name,'rb') as f:data=f.read()
                target=local/('raw_'+name);target.write_bytes(data);files[name]=dict(path=target.relative_to(b.EXT).as_posix(),sha256=sha(target))
            sftp.close();b.save(O/'raw_evidence.json',files);print(json.dumps(dict(raw_files=len(files))));return
        resources=probe(client,settings['remotePath'])
        if args.action in ('probe','resource-snapshot'):
            stamp=datetime.datetime.now(datetime.timezone.utc)
            if args.action=='probe':path=O/'resource_preflight.json'
            else:
                folder=O/'resource_snapshots';folder.mkdir(exist_ok=True)
                path=folder/(stamp.strftime('%Y%m%dT%H%M%S%fZ')+'.json')
            if path.exists():raise ValueError('probe already recorded; no overwrite')
            b.save(path,dict(created_utc=stamp.isoformat(),**resources));print(json.dumps({k:resources[k] for k in ('gpu_summary','compute_apps','available_memory_GB','disk_free_GB')}));return
        if any((local/n).exists() for n in ('stage.json','started.json','payload.zip')):raise ValueError('already staged/started; no primary retry')
        if args.gpu_index is None:raise ValueError('explicit GPU index required')
        if b.ssh.execute(client,'tmux has-session -t '+session+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux already exists')
        gpu=next(r.split(', ') for r in resources['gpu_summary'].strip().splitlines() if int(r.split(',')[0])==args.gpu_index)
        if args.expected_gpu_uuid is None or gpu[2]!=args.expected_gpu_uuid:raise RuntimeError('explicit expected GPU UUID missing/mismatch; no launch')
        apps=[r for r in resources['compute_apps'].splitlines() if r.split(',')[0].strip()==gpu[2]]
        if '5090' not in gpu[1] or float(gpu[4])<16000 or float(gpu[5])>30 or apps:raise RuntimeError('selected5090 busy; do not launch/stop others')
        cores=[i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10]
        if not cores or resources['available_memory_GB']<8 or resources['disk_free_GB']<10:raise RuntimeError('CPU/RAM/disk admission failed; no launch')
        core=cores[-1:]
        for n,h in plan['source_sha256'].items():assert sha(b.EXT/'scripts/static_profit'/n)==h
        tests=read(O/'tests_pass/result.json');assert tests['tests']==33 and tests['failures']==tests['errors']==0
        for n,h in read(O/'protected_before.json').items():assert sha(b.ROOT/n)==h,n
        for n,h in read(b.EXT/'results/static_delivery/alns_mechanism_20261021/readonly_before.json').items():assert sha(b.ROOT/n)==h,n
        lock=b.EXT/'results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json'
        assert sha(lock)==lock.with_suffix('.sha256').read_text().split()[0]
        for row in read(lock)['files']:assert sha(b.EXT/row['path'])==row['sha256']
        stamp=datetime.datetime.now(datetime.timezone.utc)
        waiting_since=datetime.datetime.fromisoformat(read(O/'resource_preflight.json')['created_utc'])
        admission=dict(created_utc=stamp.isoformat(),gpu_index=args.gpu_index,expected_gpu_uuid=args.expected_gpu_uuid,
            selected_gpu=gpu,selected_compute_apps=apps,cores=core,resources=resources,
            queue_observed_since_utc=waiting_since.isoformat(),queue_observed_elapsed_s=(stamp-waiting_since).total_seconds(),
            queue_in_experiment_budget=False,experiment_cap_s=4500,sharing_permitted=False,
            all_registered_native_and_test_sources_verified=True,protected_old_files_verified=True,readonly_sources_verified=True,scientific_files_verified=72)
        path=local/'prelaunch_admission.json'
        if path.exists():raise ValueError('prelaunch admission exists; no duplicate launch')
        b.save(path,admission)
        stage(client,remote,local,planpath,scopepath)
        w=remote+'/workspace';entry=w+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_heatmap_refresh.py'
        runtime_plan=w+'/C-VRP_Cold-chainVehicleRoutingProblem/'+planpath.relative_to(b.EXT).as_posix()
        preflight="import sys;sys.path.insert(0,%r);sys.path.insert(0,%r);from project_paths import validate_layout;validate_layout();import run_heatmap_refresh;print('PASS_LAYOUT_WORKER_IMPORT_NO_SEARCH')"%(w+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts',w+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')
        preflight_result=b.ssh.execute(client,'JAX_PLATFORMS=cpu '+b.PYTHON+' -B -c '+shlex.quote(preflight))
        b.save(local/'payload_import_preflight.json',dict(status=preflight_result.strip(),search_called=False))
        command=[b.PYTHON,'-B',entry,'--plan',runtime_plan,'--out',remote+'/outputs/refresh']
        check="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%w
        collect="import pathlib,json,hashlib;r=pathlib.Path(%r);m={p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file()};(r/'output_manifest.json').write_text(json.dumps(m))"%remote
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0',
            'export JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1',
            'export CUDA_VISIBLE_DEVICES='+str(args.gpu_index)+' XLA_PYTHON_CLIENT_MEM_FRACTION=0.35',
            'export XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export STATIC_PROFIT_SCOPE_FILE='+shlex.quote(plan['runtime_scope_path']),
            'export JAX_COMPILATION_CACHE_DIR='+shlex.quote(remote+'/compile_cache'),'cd '+shlex.quote(w),
            b.PYTHON+' -B -c '+shlex.quote(check)+' || exit 91',
            'timeout 4500s nice -n 10 taskset -c '+str(core[0])+' '+shlex.join(command)+' > '+shlex.quote(remote+'/run.log')+' 2>&1',
            'code=$?','printf "%s\\n" "$code" > '+shlex.quote(remote+'/process.exit.original'),
            b.PYTHON+' -B -c '+shlex.quote(check)+' || code=92',b.PYTHON+' -B -c '+shlex.quote(collect)+' || code=93',
            'printf "%s\\n" "$code" > '+shlex.quote(remote+'/run.exit'),'exit "$code"',''])
        (local/'job.sh').write_text(script,encoding='utf-8',newline='\n')
        sftp=client.open_sftp()
        with sftp.file(remote+'/job.sh','wx') as f:f.write(script)
        sftp.close()
        final_resources=probe(client,settings['remotePath'])
        final_gpu=next(r.split(', ') for r in final_resources['gpu_summary'].strip().splitlines() if int(r.split(',')[0])==args.gpu_index)
        final_apps=[r for r in final_resources['compute_apps'].splitlines() if r.split(',')[0].strip()==args.expected_gpu_uuid]
        b.save(local/'launch_resource_snapshot.json',dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            gpu=final_gpu,compute_apps=final_apps,core=core,resources=final_resources))
        if final_gpu[2]!=args.expected_gpu_uuid or final_apps or float(final_gpu[4])<16000 or float(final_gpu[5])>30 or final_resources['cpu_percent'][core[0]]>=10:
            raise RuntimeError('Resources changed before launch; no experiment started')
        b.ssh.execute(client,'tmux new-session -d -s '+session+' bash '+shlex.quote(remote+'/job.sh'))
        record=dict(remote=remote,session=session,cores=core,gpu_index=args.gpu_index,gpu_identity=gpu,timeout_s=4500,
            command=command,resource_probe=resources,role='train',fold=0,formal_experiment=False,plan_sha256=sha(planpath),
            launch_recorded_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),queue_in_experiment_budget=False,
            prelaunch_admission_sha256=sha(path),sharing_permitted=False)
        b.save(local/'started.json',record)
        print(json.dumps({k:v for k,v in record.items() if k not in ('resource_probe','command')}))
    finally:client.close()

if __name__=='__main__':main()
