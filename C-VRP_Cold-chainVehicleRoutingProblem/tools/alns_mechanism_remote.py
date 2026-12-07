"""Own bounded TRAIN-only mechanism jobs, no scheduling automation or retraining."""
import argparse
import json
import shlex
import static_profit_remote as b


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','pull'])
    p.add_argument('--version',type=int,choices=[1,2])
    p.add_argument('--group',choices=['cpu','r','rc','probes'],required=True);p.add_argument('--gpu-index',type=int,choices=[0,1]);args=p.parse_args()
    out=b.EXT/'results/static_delivery/alns_mechanism_20261021'
    planpath=b.EXT/'configs/static_delivery/alns_mechanism_prereg_v1.json'
    if args.version!=1 and planpath.with_name('alns_mechanism_prereg_v2.json').exists():planpath=planpath.with_name('alns_mechanism_prereg_v2.json')
    plan=json.loads(planpath.read_text(encoding='utf-8'))
    client,settings=b.ssh.connect(b.ROOT/'.vscode/sftp.json')
    version=2 if planpath.stem.endswith('v2') else 1
    if version==2 and args.group=='cpu' and args.action=='start':raise ValueError('reuse CPU controls; no rerun')
    remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/alns_mechanism_20261021/m'+str(version)+'_'+args.group
    local=out/'remote'/(args.group+('2' if version==2 else ''));local.mkdir(parents=True,exist_ok=True)
    try:
        if args.action!='start':b.status(client,remote,local,pull=args.action=='pull');return
        if (local/'started.json').exists() or (local/'stage.json').exists():raise ValueError('already staged/started; no automatic retry')
        probe=b.resource_probe(client);reserved=set();used_gpu=set()
        sftp=client.open_sftp()
        for path in (out/'remote').glob('*/started.json'):
            record=json.loads(path.read_text(encoding='utf-8'))
            try:sftp.stat(record['remote']+'/run.exit')
            except FileNotFoundError:
                reserved.update(record['cores'])
                if record['gpu_index'] is not None:used_gpu.add(record['gpu_index'])
        sftp.close()
        idle=[i for i in probe['affinity'] if i<92 and i not in reserved and probe['cpu_percent'][i]<10]
        if not idle or probe['available_memory_GB']<8:raise RuntimeError('wait for free CPU/memory')
        cores=idle[-1:];gpu=None
        if args.group!='cpu':
            if args.gpu_index is None or args.gpu_index in used_gpu:raise RuntimeError('need explicit unreserved GPU')
            gpu=next(r.split(', ') for r in probe['gpu_summary'].strip().splitlines() if int(r.split(',')[0])==args.gpu_index)
            if '5090' not in gpu[1] or float(gpu[4])<16000 or float(gpu[5])>30:raise RuntimeError('GPU busy: no launch')
        extra=[planpath,planpath.with_suffix('.sha256'),out/'budget_admission.json']
        if args.group=='probes':
            registration=out/'probe_recovery_registration.json'
            receipt=out/'probe_recovery_inputs.json';recovery=json.loads(receipt.read_text(encoding='utf-8'))
            extra += [registration,registration.with_suffix('.sha256'),receipt,b.EXT/'tools/replay_alns_mechanism_probes.py']
            extra += [b.EXT/r['path'] for r in recovery['inputs']]
        b.stage(client,remote,local,extra_files=extra)
        spec=dict(timeout_s=300) if args.group=='probes' else next(j for j in plan['jobs'] if j['group']==args.group)
        w=remote+'/workspace';entry=w+'/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run_alns_mechanism.py'
        command=[b.PYTHON,'-B',entry,'--group',args.group,'--out',remote+'/outputs/mechanism']
        if args.group=='probes':command=[b.PYTHON,'-B',w+'/C-VRP_Cold-chainVehicleRoutingProblem/tools/replay_alns_mechanism_probes.py','--out',remote+'/outputs/mechanism']
        backend='cuda' if gpu else 'cpu'
        env=['export JAX_PLATFORMS='+backend+' XLA_PYTHON_CLIENT_PREALLOCATE=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1']
        if gpu:env += ['export CUDA_VISIBLE_DEVICES='+str(args.gpu_index)+' XLA_PYTHON_CLIENT_MEM_FRACTION=0.35',
            'export XLA_FLAGS=--xla_gpu_autotune_level=4','export JAX_COMPILATION_CACHE_DIR='+shlex.quote(remote+'/compile_cache')]
        check="import pathlib,json,hashlib;w=pathlib.Path(%r);m=json.loads((w/'payload_manifest.json').read_text());assert all(hashlib.sha256((w/n).read_bytes()).hexdigest()==h for n,h in m.items())"%w
        collect="""import pathlib,json,hashlib
r=pathlib.Path(%r);m={}
for p in (r/'outputs').rglob('*'):
 if p.is_file():m[p.relative_to(r).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
(r/'output_manifest.json').write_text(json.dumps(m))"""%remote
        script='\n'.join(['#!/bin/bash','set -u','umask 077','ulimit -c 0']+env+['cd '+shlex.quote(w),
            b.PYTHON+' -B -c '+shlex.quote(check)+' || exit 91',
            'timeout '+str(spec['timeout_s'])+'s nice -n 10 taskset -c '+str(cores[0])+' '+shlex.join(command)+' > '+shlex.quote(remote+'/run.log')+' 2>&1',
            'code=$?',b.PYTHON+' -B -c '+shlex.quote(check)+' || code=92',b.PYTHON+' -B -c '+shlex.quote(collect)+' || code=93',
            'printf "%s\\n" "$code" > '+shlex.quote(remote+'/run.exit'),'exit "$code"',''])
        (local/'job.sh').write_text(script,encoding='utf-8',newline='\n')
        sftp=client.open_sftp()
        with sftp.file(remote+'/job.sh','wx') as f:f.write(script)
        sftp.close();session='alns_mechanism_20261021_m'+str(version)+'_'+args.group
        b.ssh.execute(client,'tmux new-session -d -s '+session+' bash '+shlex.quote(remote+'/job.sh'))
        record=dict(remote=remote,cores=cores,gpu_index=args.gpu_index if gpu else None,gpu_identity=gpu,
            session=session,timeout_s=spec['timeout_s'],commands=[command],resource_probe=probe,
            plan_sha256=planpath.with_suffix('.sha256').read_text().split()[0],role='train',fold=0,formal_experiment=False)
        b.save(local/'started.json',record);print(json.dumps({k:v for k,v in record.items() if k not in ('resource_probe','commands')}))
    finally:client.close()


if __name__=='__main__':main()
