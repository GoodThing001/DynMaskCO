"""Reserve at the canonical local ledger BEFORE launching any epoch50 validation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import sys
import static_rrp_remote as ssh
ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run02'
sys.path.insert(0,str(EXT/'scripts/comparison_methods_v2'))
from budget_ledger import reserve,bootstrap,DEFAULT_LEDGER

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)

def main():
    c,settings=ssh.connect(ROOT/'.vscode/sftp.json')
    remote=settings['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    try:
        code='''import pathlib,json,hashlib
r=pathlib.Path(REMOTE);eligible=[]
for m in ['AttentionModel','POMO','DeepACO','CaR']:
 p=r/'outputs'/m/'train50';review=p/'training50_review.json'
 if not review.exists():continue
 d=json.loads(review.read_text())
 if not d['passed']:continue
 cp=p/'epoch50.pt';digest=hashlib.sha256(cp.read_bytes()).hexdigest()
 assert d['checkpoint_sha256']==digest
 eligible.append(dict(method=m,checkpoint_sha256=digest,identity=json.loads((p/'identity.json').read_text())))
print(json.dumps(eligible))'''.replace('REMOTE',repr(remote))
        eligible=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
        write(LOCAL/'validation_eligibility.json',dict(methods=[x['method'] for x in eligible],
            earlier_checkpoint_substitution=False,formal_test_enabled=False))
        if not eligible:
            print('No completed/passed epoch50 checkpoint. Zero new validation reservations or processes.');return
        source=EXT/'tools/comparison_v2_validate.py';entry=remote+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/comparison_v2_validate_r1.py'
        s=c.open_sftp()
        try:
            with s.file(entry,'wx') as f:f.write(source.read_bytes())
        finally:s.close()
        spec=importlib.util.spec_from_file_location('local_validation_binding',source)
        binding=importlib.util.module_from_spec(spec);spec.loader.exec_module(binding)
        for row in eligible:
            method=row['method'];folder=LOCAL/'validation_inputs'/method;folder.mkdir(parents=True,exist_ok=False)
            cp=folder/'epoch50.pt';s=c.open_sftp()
            try:s.get(remote+'/outputs/'+method+'/train50/epoch50.pt',str(cp))
            finally:s.close()
            if sha(cp)!=row['checkpoint_sha256']:raise ValueError('Transferred checkpoint SHA differs')
            query='''import sys,json,pathlib,psutil,os
sys.path.insert(0,WORK+'/C-VRP_Cold-chainVehicleRoutingProblem/tools')
import comparison_v2_validate_r1 as v
u=psutil.cpu_percent(interval=3,percpu=True);groups={}
for i in sorted(os.sched_getaffinity(0)):
 t=pathlib.Path('/sys/devices/system/cpu/cpu'+str(i)+'/topology')
 groups.setdefault(((t/'physical_package_id').read_text(),(t/'core_id').read_text()),[]).append(i)
idle=[max(x) for x in groups.values() if all(u[i]<5 for i in x)]
assert idle,'No idle CPU core; do not preempt'
print(json.dumps(dict(source=v.validation_sources(METHOD),cpu=idle[-1],cpu_usage=u)))'''.replace('WORK',repr(remote+'/workspace')).replace('METHOD',repr(method))
            inspected=json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(query)))
            bound=binding.bound_settings(method,cp,'cpu',inspected['source'],row['identity'])
            receipt=LOCAL/'budget'/(method+'_epoch50_receipt.json')
            bootstrap();reserved=reserve(bound,receipt)
            snapshot=LOCAL/'budget'/(method+'_global_ledger_snapshot.json')
            with snapshot.open('xb') as f:f.write(DEFAULT_LEDGER.read_bytes())
            write(folder/'configuration.json',bound);write(folder/'resource_at_launch.json',inspected)
            remote_receipt=remote+'/outputs/'+method+'/epoch50_receipt.json'
            remote_ledger=remote+'/outputs/'+method+'/global_ledger_snapshot.json'
            s=c.open_sftp()
            try:
                for local,target in [(receipt,remote_receipt),(snapshot,remote_ledger)]:
                    with s.file(target,'wx') as f:f.write(local.read_bytes())
            finally:s.close()
            command=[remote+'/envs/'+method+'/bin/python','-B',entry,'--method',method,
                '--checkpoint',remote+'/outputs/'+method+'/train50/epoch50.pt','--out',remote+'/outputs/'+method+'/validation50',
                '--receipt',remote_receipt,'--ledger-snapshot',remote_ledger,'--cpu',str(inspected['cpu'])]
            write(folder/'launch.json',dict(command=command,configuration_id=reserved['configuration_id'],
                receipt_created_before_launch=True,validation_limit_per_case_s=60,outer_process_limit_s=360))
            script='\n'.join(['#!/bin/bash','set -u','umask 077',
                'export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1',
                'cd '+shlex.quote(remote+'/workspace'),
                'timeout 360s taskset -c '+str(inspected['cpu'])+' '+' '.join(shlex.quote(x) for x in command)+' > '+shlex.quote(remote+'/outputs/'+method+'/validation50.log')+' 2>&1',
                'echo $? > '+shlex.quote(remote+'/outputs/'+method+'/validation50.exit'),''])
            s=c.open_sftp()
            try:
                with s.file(remote+'/validation_'+method+'.sh','wx') as f:f.write(script)
            finally:s.close()
            ssh.execute(c,'tmux new-session -d -s '+shlex.quote('compare_v2_run02_val_'+method)+' bash '+shlex.quote(remote+'/validation_'+method+'.sh'))
            print(json.dumps(dict(method=method,configuration_id=reserved['configuration_id'],budget_used=reserved['total'])),flush=True)
    finally:c.close()
if __name__=='__main__':main()
