"""Local packaging and a separately authorized one-shot execution chain."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
import traceback
import zipfile
from canonical_split_runtime import read,write
from canonical_split_plan import TOKEN,validate,activate,build
from canonical_split_report import report,exit_code

SERVER_PY='/home/hzeng/envs/MASKCO_env/bin/python'

def package_payload(plan,scope,project,runtime,destination):
    project,runtime,destination=map(Path,(project,runtime,destination));manifest={}
    with zipfile.ZipFile(project/plan['dependency_payload']) as original,zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as package:
        def add(name,raw):
            if name in manifest:
                if package.read(name)!=raw:raise ValueError('different bytes for duplicate member '+name)
                return
            package.writestr(name,raw);manifest[name]=hashlib.sha256(raw).hexdigest()
        for name in original.namelist():
            if name.startswith(('C-VRP_Cold-chainVehicleRoutingProblem/','MASKCO_code/')) and not name.endswith('/'):add(name,original.read(name))
        for file in sorted(runtime.glob('*.py')):
            if file.name.startswith('test_'):continue
            add('C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/'+file.name,file.read_bytes())
        for name in plan['source_instances']:add(name,(project/name).read_bytes())
        add('checkpoint_catalog.json',Path(plan['checkpoint_catalog_source']).read_bytes())
        add('execution.json',json.dumps(plan,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8'))
        add('scope.json',json.dumps(scope,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8'))
        package.writestr('payload_manifest.json',json.dumps(manifest))
    return manifest

def make_job(plan,python=SERVER_PY,*,template=False):
    p=plan['paths'];q=shlex.quote
    if not template:validate(plan,authorized=True)
    runtime=plan['runtime'] if not template else dict(cpu='${RBS_CPU}',gpu_index='${RBS_GPU}')
    if not template and plan['worker_remaining_s']<=0:raise TimeoutError('worker deadline exhausted')
    remaining='${RBS_ALLOCATED_SECONDS:?remaining duration required}'
    command=[python,'-B','-X','utf8',plan['worker_entry'],'--plan',p['workspace']+'/execution.json','--out',p['outputs']]
    lines=['#!/bin/bash','set -u','ulimit -c 0','unset STATIC_PROFIT_SCOPE_FILE',
        'export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        f'export CUDA_VISIBLE_DEVICES={runtime["gpu_index"]} JAX_PLATFORMS=cuda',
        'export XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_MEM_FRACTION=0.125',
        'export XLA_FLAGS="--xla_gpu_autotune_level=4"',
        'export STATIC_PROFIT_SCOPE_FILE='+q(p['workspace']+'/scope.json'),
        'cd '+q(p['workspace']),
        'date -u +%Y-%m-%dT%H:%M:%SZ > '+q(p['root']+'/started_utc.txt'),
        f'setsid timeout --signal=TERM --kill-after=3s {remaining}s taskset -c {runtime["cpu"]} '+' '.join(map(q,command))+' > '+q(p['root']+'/run.log')+' 2>&1 &',
        'owned=$!','echo "$owned" > '+q(p['root']+'/owned.pid'),
        'wait "$owned"','rc=$?','echo "$rc" > '+q(p['root']+'/run.exit'),
        'date -u +%Y-%m-%dT%H:%M:%SZ > '+q(p['root']+'/finished_utc.txt'),'exit "$rc"','']
    if template:lines[2:2]=['# Disabled template: resource values and deadlines require future authorization.',
        'if [ "${RBS_AUTHORIZATION:-NOT_AUTHORIZED}" != "'+TOKEN+'" ]; then exit 2; fi']
    return '\n'.join(lines)

def collector(plan):
    return '''from pathlib import Path
import json,hashlib,zipfile
p=json.loads(%r)
def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as stream:
  for block in iter(lambda:stream.read(1048576),b''):h.update(block)
 return h.hexdigest()
w=Path(p['workspace']);o=Path(p['outputs']);root=Path(p['root']);d=Path(p['recovery'])
mp=Path(p['manifest']);m=json.loads(mp.read_text()) if mp.exists() else None
identity={n:(digest(w/n)==expected if (w/n).is_file() else None) for n,expected in m.items()} if m is not None else None
identity_pass=m is not None and all(v is True for v in identity.values())
d.mkdir(parents=True,exist_ok=False);files={};archive=d/'evidence.zip'
with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
 groups=[('outputs',o,[f.relative_to(o).as_posix() for f in o.rglob('*') if f.is_file()] if o.exists() else []),('source',w,[n for n in m if (w/n).is_file()] if m is not None else [])]
 for prefix,base,names in groups:
  for n in names:
   f=base/n;name=prefix+'/'+n;z.write(f,name);files[name]=digest(f)
   if archive.stat().st_size>1024*2**20:raise RuntimeError('1GiB recovery temporary protection')
 for f in root.iterdir():
  if f.is_file() and f.name!='payload.zip':
   name='root/'+f.name;z.write(f,name);files[name]=digest(f)
 z.writestr('output_manifest.json',json.dumps(files))
 if archive.stat().st_size>1024*2**20 or sum(f.stat().st_size for f in root.rglob('*') if f.is_file())>10*2**30:raise RuntimeError('recovery output protection')
(d/'postrun_identity.json').write_text(json.dumps(dict(status='PASS' if identity_pass else 'UNKNOWN_OR_MISMATCH',files=identity,outputs_present=o.exists())))
print(json.dumps(dict(identity_passed=identity_pass,archive_sha256=digest(archive),files=len(files),outputs_present=o.exists())))
'''%json.dumps(plan['paths'])

def prepare(project,preflight,prepared,runtime):
    prepared=Path(prepared);plan,scope=build(project,preflight,prepared)
    (prepared/'job_DISABLED.sh').write_bytes(make_job(plan,template=True).encode('utf-8'))
    return plan

def shared_transport(project,attempt):
    sys.path.insert(0,str(Path(project)/'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
    import contextual_removal_transport as shared
    shared.LOCAL=attempt;shared.transport.LOCAL=attempt
    return shared

def admission(shared,connection):
    code="import os;a=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{a[0]});import psutil,subprocess,json,shutil;print(json.dumps(dict(cpus=a,cpu_percent=psutil.cpu_percent(interval=1,percpu=True),ram_gib=psutil.virtual_memory().available/2**30,disk_gib=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free/2**30,gpus=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True))))"
    inventory=json.loads(shared.execute(connection,code))
    candidates=[line.split(',') for line in inventory['gpus'].splitlines() if '5090' in line and float(line.split(',')[3])>=5120]
    if not candidates or inventory['ram_gib']<4 or inventory['disk_gib']<10:raise RuntimeError('unique resource admission failed')
    g=max(candidates,key=lambda x:float(x[3]));cpu=min(inventory['cpus'],key=lambda x:(inventory['cpu_percent'][x],x))
    return inventory,dict(cpu=cpu,gpu_index=int(g[0]),gpu_uuid=g[1].strip(),threads=1,shared=True)

def preflight_command(plan,python=SERVER_PY):
    p=plan['paths'];q=shlex.quote
    code='''from pathlib import Path
import zipfile,json,hashlib,sys,signal
w=Path(%r)
with zipfile.ZipFile(%r) as z:z.extractall(w)
m=json.loads((w/'payload_manifest.json').read_text())
assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())
scripts=w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts'
sys.path.insert(0,str(scripts));sys.path.insert(0,str(scripts/'static_profit'))
import project_paths
project_paths.validate_layout()
import resume_worker,canonical_split_entry,canonical_split_runtime,canonical_split_bindings,block_core,block_search,rbs_accounting,swap_split_core,profit_core,profit_search,timed_search,profit_neural,psutil,shutil
assert all(shutil.which(c) for c in ('bash','tmux','setsid','timeout','taskset'))
assert Path(canonical_split_entry.__file__)==scripts/'static_profit/canonical_split_entry.py'
sys.path.insert(0,str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
import alns
from alns.accept import SimulatedAnnealing
from alns.select import RouletteWheel
assert str(alns.__file__).startswith(str(w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS'))
assert signal.SIGALRM and signal.SIGUSR1 and signal.setitimer
sys.argv=[str(canonical_split_entry.__file__),'--plan',str(w/'execution.json'),'--out',%r,'--check-only']
canonical_split_entry.main()
from canonical_split_runtime import read,write
plan=read(w/'execution.json')
write(w.parent/'qualification_receipt.json',dict(job=plan['session'],status='PASS_RBS_ENTRY'),new=True)
'''%(p['workspace'],p['root']+'/payload.zip',p['outputs'])
    return f'taskset -c {plan["runtime"]["cpu"]} env -u STATIC_PROFIT_SCOPE_FILE OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 JAX_PLATFORMS=cpu CUDA_VISIBLE_DEVICES= '+q(python)+' -B -X utf8 -c '+q(code)

