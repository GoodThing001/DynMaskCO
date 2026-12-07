"""After owned jobs exit: inventory, train diagnostics, strict replay and SHA pull."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import shlex
import stat
import static_rrp_remote as ssh
ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run02'

def write(path,d):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)

def start(client,remote):
    check='''import pathlib,json
r=pathlib.Path(REMOTE)
for m in ['AttentionModel','POMO','DeepACO','CaR']:
 assert (r/'outputs'/m/'train50.exit').exists(), 'Wait for all owned training jobs'
for m in ['AttentionModel','POMO','DeepACO','CaR']:
 if (r/'outputs'/m/'epoch50_receipt.json').exists():assert (r/'outputs'/m/'validation50.exit').exists(),'Wait for reserved validation'
print('all owned jobs exited')'''.replace('REMOTE',repr(remote))
    ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(check))
    files=[(EXT/'tools/audit_comparison_v2.py','C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_comparison_v2_delivery.py'),
        (EXT/'tools/diagnose_comparison_v2.py','C-VRP_Cold-chainVehicleRoutingProblem/tools/diagnose_comparison_v2.py'),
        (EXT/'tools/plot_comparison_v2.py','C-VRP_Cold-chainVehicleRoutingProblem/tools/plot_comparison_v2.py'),
        (LOCAL/'execution_failures.json','CC_Compare/results/ten_methods_20261021/run02/execution_failures.json')]
    s=client.open_sftp();manifest={}
    try:
        for local,relative in files:
            dest=remote+'/workspace/'+relative;ssh.parents(s,posixpath.dirname(dest))
            with s.file(dest,'wx') as f:f.write(local.read_bytes())
            manifest[relative]=hashlib.sha256(local.read_bytes()).hexdigest()
        ledger=ROOT/'CC_Compare/configs/validation_budget_global_v2.json'
        with s.file(remote+'/outputs/global_budget_at_delivery.json','wx') as f:f.write(ledger.read_bytes())
        with s.file(remote+'/delivery_audit_source_manifest.json','wx') as f:f.write(json.dumps(manifest,indent=2))
    finally:s.close()
    resource_code='''import pathlib,psutil,os,json
u=psutil.cpu_percent(interval=3,percpu=True);groups={}
for i in sorted(os.sched_getaffinity(0)):
 t=pathlib.Path('/sys/devices/system/cpu/cpu'+str(i)+'/topology')
 groups.setdefault(((t/'physical_package_id').read_text(),(t/'core_id').read_text()),[]).append(i)
idle=[max(x) for x in groups.values() if all(u[i]<5 for i in x)]
assert idle,'No idle physical CPU core for the independent audit; do not preempt'
print(json.dumps(dict(cpu=idle[-1],usage=u)))'''
    resource=json.loads(ssh.execute(client,ssh.PYTHON+' -B -c '+shlex.quote(resource_code)))
    core=resource['cpu'];write(LOCAL/'delivery_audit_resource.json',resource)
    work=remote+'/workspace';output=remote+'/outputs'
    script=['#!/bin/bash','set -u','umask 077',
        'export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1',
        'cd '+shlex.quote(work),'mkdir -p '+shlex.quote(output+'/dependencies')]
    for method in ['AttentionModel','POMO','CaDA','DeepACO','RouteFinder','CaR']:
        script.append('taskset -c '+str(core)+' '+shlex.quote(remote+'/envs/'+method+'/bin/python')+' -B -m pip freeze --all > '+shlex.quote(output+'/dependencies/'+method+'_freeze.txt'))
    for method in ['AttentionModel','CaDA','RouteFinder']:
        accepted='acceptance_adamw_v2a' if method=='CaDA' else 'acceptance'
        command=[remote+'/envs/'+method+'/bin/python','-B',work+'/C-VRP_Cold-chainVehicleRoutingProblem/tools/diagnose_comparison_v2.py',
            '--method',method,'--checkpoint',output+'/'+method+'/'+accepted+'/epoch2.pt','--out',output+'/'+method+'/two_epoch_final_train_diagnostic.json','--cpu',str(core)]
        script+=['timeout 240s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(output+'/'+method+'/two_epoch_final_train_diagnostic.log')+' 2>&1',
            'echo $? > '+shlex.quote(output+'/'+method+'/two_epoch_final_train_diagnostic.exit')]
    audit=[ssh.PYTHON,'-B',work+'/C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_comparison_v2_delivery.py',
        '--outputs',output,'--out',output+'/diagnostics','--ledger',output+'/global_budget_at_delivery.json']
    script+=['timeout 3600s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in audit)+' > '+shlex.quote(output+'/strict_delivery_audit.log')+' 2>&1',
        'result=$?','echo "$result" > '+shlex.quote(output+'/strict_delivery_audit.exit'),
        'if [ "$result" -eq 0 ]; then',
        '  taskset -c '+str(core)+' '+ssh.PYTHON+' -B '+shlex.quote(work+'/C-VRP_Cold-chainVehicleRoutingProblem/tools/plot_comparison_v2.py')+
          ' --curves '+shlex.quote(output+'/diagnostics/curves.json')+' --out '+shlex.quote(output+'/figures')+' > '+shlex.quote(output+'/plot.log')+' 2>&1',
        '  echo $? > '+shlex.quote(output+'/plot.exit'),'fi']
    generate='''import pathlib,json,hashlib,datetime
r=pathlib.Path(REMOTE);m={str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/'outputs').rglob('*') if p.is_file() and not p.is_symlink()}
(r/'output_manifest.json').write_text(json.dumps(dict(files=m,created_at=datetime.datetime.now(datetime.timezone.utc).isoformat()),indent=2))
(r/'delivery_audit.done').write_text('done')'''.replace('REMOTE',repr(remote))
    script += [ssh.PYTHON+' -B -c '+shlex.quote(generate),'']
    s=client.open_sftp()
    try:
        with s.file(remote+'/delivery_audit.sh','wx') as f:f.write('\n'.join(script))
    finally:s.close()
    ssh.execute(client,'tmux new-session -d -s compare_v2_run02_audit bash '+shlex.quote(remote+'/delivery_audit.sh'))
    write(LOCAL/'delivery_audit_start.json',dict(source=manifest,cpu=core,remote=remote,
        formal_tests=False,independent_replay=True,training_jobs_must_have_exited=True))
    print('Owned single-core delivery audit started')

def pull(client,remote):
    s=client.open_sftp();selected={}
    try:
        with s.file(remote+'/output_manifest.json') as f:manifest=json.loads(f.read())
        write(LOCAL/'remote_output_manifest.json',manifest)
        for relative,expected in manifest['files'].items():
            rel=Path(relative)
            if rel.is_absolute() or '..' in rel.parts or not relative.startswith('outputs/'):raise ValueError('Unsafe output path')
            if rel.suffix=='.pt' and rel.name not in ['epoch1.pt','epoch2.pt','epoch20.pt','epoch50.pt','recovery.pt','timeout.pt','degenerate.pt','gpu_pilot_budget_checkpoint.pt','interrupt_step1.pt']:continue
            if 'matplotlib_cache' in rel.parts:continue
            target=LOCAL/'remote'/rel;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if hashlib.sha256(target.read_bytes()).hexdigest()!=expected:raise ValueError('Never overwrite differing existing evidence: '+str(target))
            else:s.get(remote+'/'+relative,str(target))
            if hashlib.sha256(target.read_bytes()).hexdigest()!=expected:raise ValueError('Output SHA mismatch: '+relative)
            selected[relative]=expected
    finally:s.close()
    write(LOCAL/'verified_download_manifest.json',dict(files=selected,total_remote_files=len(manifest['files']),
        downloaded_files=len(selected),intermediate_epoch_checkpoints_retained_on_server=True))
    print(json.dumps(dict(verified_downloads=len(selected),total_remote_files=len(manifest['files']))))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','pull']);a=p.parse_args()
    c,settings=ssh.connect(ROOT/'.vscode/sftp.json');remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    try:
        if a.action=='start':start(c,remote)
        elif a.action=='pull':pull(c,remote)
        else:
            code='''import pathlib,json
r=pathlib.Path(REMOTE);out={}
for p in (r/'outputs').rglob('*.exit'):out[str(p.relative_to(r))]=p.read_text()
out['audit_done']=(r/'delivery_audit.done').exists()
p=r/'outputs/strict_delivery_audit.log'
if p.exists():out['audit_log_tail']=p.read_text()[-2000:]
print(json.dumps(out))'''.replace('REMOTE',repr(remote))
            print(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    finally:c.close()
if __name__=='__main__':main()
