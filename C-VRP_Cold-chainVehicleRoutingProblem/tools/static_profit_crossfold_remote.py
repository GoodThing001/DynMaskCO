"""Fresh namespaces, explicit resource gates and immutable prospective crossfold runs."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import static_profit_remote as base


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['start','status','pull'])
    p.add_argument('--label',required=True)
    p.add_argument('--fold',type=int,choices=range(4))
    p.add_argument('--phase',choices=['classical','pipeline'])
    p.add_argument('--gpu-index',type=int,choices=[0,1])
    args=p.parse_args()
    client,settings=base.ssh.connect(base.ROOT/'.vscode/sftp.json')
    try:
        remote,local=base.paths(settings,args.label)
        if args.action!='start':base.status(client,remote,local,pull=args.action=='pull');return
        if (local/'started.json').exists():raise ValueError('already started; never restart')
        prereg=base.EXT/'configs/static_delivery/crossfold_prereg_v1.json'
        registry=base.EXT/'results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v3.json'
        plan=json.loads(prereg.read_text(encoding='utf-8'))
        runtime=registry.with_name('corrective_runtime_v2.json')
        if runtime.exists():
            assert hashlib.sha256(runtime.read_bytes()).hexdigest()==runtime.with_suffix('.sha256').read_text().split()[0]
            plan=json.loads(runtime.read_text(encoding='utf-8'))
            assert plan['original_prereg_sha256']==hashlib.sha256(prereg.read_bytes()).hexdigest()
            assert plan['crossfold_source_sha256']==hashlib.sha256((base.EXT/'scripts/static_profit/crossfold.py').read_bytes()).hexdigest()
            registry=registry.with_name(plan['registry'])
            assert plan['registry_sha256']==hashlib.sha256(registry.read_bytes()).hexdigest()
        spec=next((r for r in plan['jobs'] if r['label']==args.label),None)
        if spec is None or spec['fold']!=args.fold or spec['phase']!=args.phase:raise ValueError('unregistered job')
        probe=base.resource_probe(client)
        reserved=set()
        reserved_gpus=set()
        # Account for our own sleeping/low-CPU jobs, not just an instantaneous utilization sample.
        sftp=client.open_sftp()
        for previous in local.parent.glob('dev*/started.json'):
            record=json.loads(previous.read_text(encoding='utf-8'))
            oldremote=base.paths(settings,previous.parent.name)[0]
            try:sftp.stat(oldremote+'/run.exit')
            except FileNotFoundError:
                reserved.update(record['cores'])
                if record.get('gpu_index') is not None:reserved_gpus.add(record['gpu_index'])
        sftp.close()
        idle=[i for i in probe['affinity'] if i<92 and i not in reserved and probe['cpu_percent'][i]<10]
        count=4 if args.phase=='pipeline' else 1
        if len(idle)<count or probe['available_memory_GB']<16:raise RuntimeError('insufficient unreserved CPU/RAM')
        cores=idle[-count:]
        gpu=None
        if args.phase=='pipeline':
            if args.gpu_index is None:raise ValueError('explicit GPU required')
            if args.gpu_index in reserved_gpus:raise RuntimeError('GPU reserved by another active owned job')
            gpu=next(r.split(', ') for r in probe['gpu_summary'].strip().splitlines() if int(r.split(',')[0])==args.gpu_index)
            if '5090' not in gpu[1] or float(gpu[4])<16000 or float(gpu[5])>30:raise RuntimeError('GPU busy: wait, do not launch')
        files=[prereg,prereg.with_suffix('.sha256'),registry]
        if runtime.exists():files += [runtime,runtime.with_suffix('.sha256'),registry.with_name('validation_configuration_registry_v3.json')]
        amendment=registry.with_name('resource_amendment_v1.json')
        if amendment.exists():files.append(amendment)
        teacher_file=None
        if args.phase=='pipeline':
            candidate=registry.parent/'teachers_3080_attempt03/outputs'/('fold'+str(args.fold))/'teachers.json'
            if candidate.exists():teacher_file=candidate;files.append(candidate)
            elif (registry.parent/'teachers_3080_attempt03/started.json').exists():
                raise RuntimeError('wait for already-started 3080 teachers; do not generate duplicate labels')
        base.stage(client,remote,local,extra_files=files)
        workspace=remote+'/workspace'
        entry=workspace+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/crossfold.py'
        command=[base.PYTHON,'-B',entry,'--phase',args.phase,'--fold',str(args.fold),'--out',remote+'/outputs/crossfold']
        if teacher_file is not None:command+=['--teacher-file',workspace+'/'+teacher_file.relative_to(base.ROOT).as_posix()]
        backend='cuda' if gpu else 'cpu'
        threads=4 if gpu else 1
        cap=spec['timeout_s']
        env=['export JAX_PLATFORMS='+backend+' XLA_PYTHON_CLIENT_PREALLOCATE=false',
             'export OMP_NUM_THREADS='+str(threads)+' OPENBLAS_NUM_THREADS='+str(threads)+' MKL_NUM_THREADS='+str(threads)]
        if gpu:env+=['export CUDA_VISIBLE_DEVICES='+str(args.gpu_index)+' XLA_PYTHON_CLIENT_MEM_FRACTION=0.35',
            'export XLA_FLAGS=--xla_gpu_autotune_level=4','export JAX_COMPILATION_CACHE_DIR='+shlex.quote(remote+'/compile_cache')]
        check="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%workspace
        outputs="""import pathlib,json,hashlib
r=pathlib.Path(%r);m={}
for p in (r/'outputs').rglob('*'):
 if p.is_file():
  h=hashlib.sha256()
  with p.open('rb') as f:
   for block in iter(lambda:f.read(1048576),b''):h.update(block)
  m[str(p.relative_to(r))]=h.hexdigest()
(r/'output_manifest.json').write_text(json.dumps(m,indent=2))"""%remote
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0']+env+[
            'cd '+shlex.quote(workspace),base.PYTHON+' -B -c '+shlex.quote(check)+' || exit 91',
            'timeout '+str(cap)+'s nice -n 10 taskset -c '+','.join(map(str,cores))+' '+shlex.join(command)+' > '+shlex.quote(remote+'/run.log')+' 2>&1',
            'result=$?',base.PYTHON+' -B -c '+shlex.quote(check)+' || result=92',
            base.PYTHON+' -B -c '+shlex.quote(outputs)+' || result=93',
            'printf "%s\\n" "$result" > '+shlex.quote(remote+'/run.exit'),'exit "$result"',''])
        (local/'job.sh').write_text(script,encoding='utf-8',newline='\n')
        sftp=client.open_sftp()
        with sftp.file(remote+'/job.sh','wx') as handle:handle.write(script)
        sftp.close()
        session='profit_20261021_'+args.label
        base.ssh.execute(client,'tmux new-session -d -s '+shlex.quote(session)+' bash '+shlex.quote(remote+'/job.sh'))
        record=dict(session=session,cores=cores,gpu_identity=gpu,gpu_index=args.gpu_index if gpu else None,
            backend=backend,fold=args.fold,phase=args.phase,total_timeout_s=cap,commands=[command],
            resource_probe=probe,preregistered_job=spec,formal_experiment=False)
        base.save(local/'started.json',record)
        print(json.dumps({k:v for k,v in record.items() if k not in ('resource_probe','commands')}))
    finally:client.close()


if __name__=='__main__':main()
