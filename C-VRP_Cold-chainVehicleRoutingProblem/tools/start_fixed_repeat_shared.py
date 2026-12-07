"""One-shot shared-GPU resource admission for the registered repetition panel."""
import argparse
import datetime
import json
import shlex
from pathlib import Path
import fixed_repeat_study as study

E,O,L,REMOTE,WORK,SESSION=study.E,study.O,study.L,study.REMOTE,study.WORK,study.SESSION
AMENDMENT=E/'configs/static_delivery/fixed_adapt_repeat_shared_resource_amendment_v1.json'


def choose(resources):
    if resources['available_memory_GB']<8 or resources['disk_free_GB']<15:return None
    cpus=[i for i in resources['affinity'] if i<92 and resources['cpu_percent'][i]<10]
    gpus=[line.split(', ') for line in resources['gpu_summary'].strip().splitlines()]
    gpus=[g for g in gpus if '5090' in g[1] and float(g[4])>=5120]
    if not cpus or not gpus:return None
    gpu=sorted(gpus,key=lambda g:(-float(g[4]),int(g[0])))[0]
    return gpu,cpus[-1]


def register():
    if (L/'started.json').exists():raise ValueError('main already started')
    plan=study.read(study.PLAN)
    study.save(AMENDMENT,dict(protocol='FIXED-COLD-CHAIN-MASKCO-SHARED-RESOURCE-AMENDMENT-v1',
        status='ACTIVE_USER_AUTHORIZED_RESOURCE_ONLY',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        original_plan=study.PLAN.relative_to(E).as_posix(),original_plan_sha256=study.sha(study.PLAN),
        payload_sha256=study.read(L/'payload_identity.json')['sha256'],
        authorization='User explicitly approved the registered 239-file package to existing5090 repeat01 and shared GPU when memory/disk suffice',
        overrides=dict(exclusive_gpu=False,allow_other_research_compute_residents=True,gpu_utilization_admission_limit=None,
            minimum_free_gpu_MiB=5120,xla_python_client_mem_fraction=.125,preallocate=False,
            memory_rationale='prior single-model observed own peak1566MiB; three inference weight states plus workspaces within approx4076MiB allocator cap on32607MiB device; >=1GiB free margin at admission',
            cpu_count=1,threads=1,cpu_utilization_below=10,minimum_available_ram_GB=8,minimum_disk_GB=15),
        unchanged=dict(training_jobs=12,solves=705,steps_each=1440,total_protection_s=84000,
            seeds=plan['training'],search_seeds=[3000,3001,3002],budget_registry_sha256=plan['registry_sha256'],
            main_retries=0,formal_test=False,monitor='PAUSED'),
        telemetry=dict(scope='finite job-local resource sampling only; no recurring automation',interval_s=5,
            shared_gpu_load='timestamp, UUID, used/free VRAM, GPU/memory utilization and board power',
            workload='shared load observed, no ownership/exclusive-GPU inference; board power is not own-process energy'),
        launcher_source_sha256=study.sha(Path(__file__))))
    print(json.dumps(dict(status='SHARED_RESOURCE_AMENDMENT_REGISTERED',path=str(AMENDMENT))))


def start():
    if (L/'started.json').exists():raise ValueError('already started; no retry')
    amendment=study.read(AMENDMENT)
    assert amendment['original_plan_sha256']==study.sha(study.PLAN)
    assert amendment['launcher_source_sha256']==study.sha(Path(__file__))
    assert study.read(L/'stage.json')['remote_preflight']['status']=='PASS'
    assert study.sha(L/'payload.zip')==amendment['payload_sha256']
    b=study.remote_base;c,settings=b.ssh.connect(study.ROOT/'.vscode/sftp.json')
    try:
        if b.ssh.execute(c,'tmux has-session -t '+SESSION+' 2>/dev/null; echo $?').strip()=='0':raise ValueError('owned tmux exists')
        guard="import pathlib; r=pathlib.Path(%r);print(int((r/'outputs/panel').exists() or (r/'started_utc.txt').exists()))"%REMOTE
        if b.ssh.execute(c,b.PYTHON+' -B -c '+shlex.quote(guard)).strip()!='0':raise ValueError('remote main already attempted')
        resources=study.snapshot(c,settings)
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        study.save(L/'resource_snapshots'/('shared_admission_'+stamp+'.json'),resources)
        selected=choose(resources)
        if selected is None:
            print(json.dumps(dict(status='WAITING_SUFFICIENT_SHARED_MEMORY_OR_CPU',gpu_summary=resources['gpu_summary'])));return
        gpu,cpu=selected
        ext=WORK+'/'+E.name
        command=[b.PYTHON,'-B',ext+'/scripts/static_profit/fixed_repeat.py','--phase','all',
            '--plan',ext+'/'+study.PLAN.relative_to(E).as_posix(),'--out',REMOTE+'/outputs/panel']
        manifest_code="import pathlib,json,hashlib;r=pathlib.Path(%r);m={};\nfor p in (r/'outputs').rglob('*'):\n if p.is_file():\n  h=hashlib.sha256();\n  with p.open('rb') as f:\n   for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)\n  m[p.relative_to(r).as_posix()]=h.hexdigest()\n(r/'output_manifest.json').write_text(json.dumps(m))"%REMOTE
        hardware=['name','uuid','driver_version','pci.bus_id','memory.total','memory.free','utilization.gpu']
        shared=['timestamp','index','uuid','memory.total','memory.used','memory.free','utilization.gpu','utilization.memory','power.draw']
        verify="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%WORK
        lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
            'export JAX_PLATFORMS=cuda CUDA_VISIBLE_DEVICES='+gpu[0]+' XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
            'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XLA_FLAGS=--xla_gpu_autotune_level=4',
            'export JAX_COMPILATION_CACHE_DIR='+shlex.quote(REMOTE+'/compile_cache'),'cd '+shlex.quote(WORK),
            b.PYTHON+' -B -c '+shlex.quote(verify)+' || exit 91',
            'mkdir -p '+shlex.quote(REMOTE+'/outputs'),
            'cp '+shlex.quote(REMOTE+'/'+AMENDMENT.name)+' '+shlex.quote(REMOTE+'/outputs/'+AMENDMENT.name),
            'nvidia-smi --query-gpu='+','.join(hardware)+' --format=csv > '+shlex.quote(REMOTE+'/outputs/hardware_start.csv'),
            'taskset -c '+str(cpu)+' nvidia-smi --query-gpu='+','.join(shared)+' --format=csv -l 5 > '+shlex.quote(REMOTE+'/outputs/shared_gpu_load.csv')+' 2>&1 &',
            'sampler=$!',
            'date -u +%FT%TZ > '+shlex.quote(REMOTE+'/started_utc.txt'),
            'timeout 84000s nice -n 10 taskset -c '+str(cpu)+' '+shlex.join(command)+' > '+shlex.quote(REMOTE+'/run.log')+' 2>&1',
            'code=$?',
            'printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/process.exit.original'),
            'kill "$sampler" 2>/dev/null || true','wait "$sampler" 2>/dev/null || true',
            'date -u +%FT%TZ > '+shlex.quote(REMOTE+'/finished_main_utc.txt'),
            'nvidia-smi --query-gpu='+','.join(hardware)+' --format=csv > '+shlex.quote(REMOTE+'/outputs/hardware_end.csv'),
            b.PYTHON+' -B -c '+shlex.quote(manifest_code),
            'printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/run.exit'),
            'date -u +%FT%TZ > '+shlex.quote(REMOTE+'/finished_utc.txt'),'exit "$code"','']
        script='\n'.join(lines)
        job=L/'job_shared_v1.sh'
        if job.exists():raise ValueError('shared job already staged; inspect before any later action')
        job.write_bytes(script.encode())
        s=c.open_sftp()
        try:s.put(str(AMENDMENT),REMOTE+'/'+AMENDMENT.name);s.put(str(job),REMOTE+'/job.sh')
        finally:s.close()
        latest=study.snapshot(c,settings);study.save(L/'resource_snapshots'/('shared_launch_'+stamp+'.json'),latest)
        observed=next(g.split(', ') for g in latest['gpu_summary'].splitlines() if g.split(', ')[2]==gpu[2])
        if float(observed[4])<5120 or latest['cpu_percent'][cpu]>=10 or latest['available_memory_GB']<8 or latest['disk_free_GB']<15:
            raise RuntimeError('resource changed; no main start')
        b.ssh.execute(c,'tmux new-session -d -s '+SESSION+' bash '+shlex.quote(REMOTE+'/job.sh'))
        study.save(L/'started.json',dict(remote=REMOTE,session=SESSION,gpu=gpu,cpu=cpu,threads=1,shared_gpu=True,
            allocator_fraction=.125,command=command,total_protection_s=84000,zero_retry=True,
            created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),plan_sha256=study.sha(study.PLAN),
            resource_amendment_sha256=study.sha(AMENDMENT),job_sha256=study.sha(job),
            shared_load_at_launch=latest['gpu_summary'],other_compute_apps=latest['compute_apps']))
        print(json.dumps(dict(status='STARTED_ONCE_SHARED_GPU',gpu=gpu,cpu=cpu,training=12,solves=705,total_cap_s=84000)))
    finally:c.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['register','start']);a=p.parse_args();globals()[a.action]()
