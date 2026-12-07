"""Charge urgent CUDA hardware pilots against the existing four-hour limits.

Only exact owned run02 trainer PIDs can be interrupted. Their last atomic
recovery checkpoint and all evidence remain intact. No training is restarted.
"""
import hashlib
import json
from pathlib import Path
import shlex
import static_rrp_remote as ssh

def main():
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
    r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    plan=json.loads((ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run02/extended_resource_plan.json').read_text(encoding='utf-8'))
    code='''import pathlib,psutil,json,time,os,signal,hashlib
r=pathlib.Path(REMOTE);plan=PLAN;entries=[]
for allocation in plan['allocations']:
 method=allocation['method'];expected=allocation['command'];found=[]
 for proc in psutil.process_iter(['pid','cmdline','create_time']):
  try:
   if proc.info['cmdline']==expected:found.append(proc)
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 if (r/'outputs'/method/'train50.exit').exists():continue
 assert len(found)==1,'Need exactly the registered owned trainer, never another task'
 proc=found[0];deadline=proc.create_time()+allocation['seconds']-180
 entries.append(dict(method=method,pid=proc.pid,created=proc.create_time(),deadline=deadline,command=expected))
record=dict(entries=entries,additional_pilot_training_reserve_s=120,extra_shutdown_reserve_s=60,
 original_closing_reserve_s=60,original_plan_unmodified=True,original_training_not_restarted=True)
with (r/'gpu_pilot_budget_guard_plan.json').open('x') as f:json.dump(record,f,indent=2)
while entries:
 for e in entries[:]:
  p=r/'outputs'/e['method'];dest=p/'train50'
  if (p/'train50.exit').exists():entries.remove(e);continue
  if time.time()<e['deadline']:continue
  proc=psutil.Process(e['pid'])
  assert proc.create_time()==e['created'] and proc.cmdline()==e['command'],'PID identity changed; do not signal'
  original=dest/'recovery.pt';blob=original.read_bytes();cp=dest/'gpu_pilot_budget_checkpoint.pt'
  with cp.open('xb') as f:f.write(blob)
  row=dict(reason='Urgent CUDA speed pilots charged conservatively within original four-hour training budget',
    pid=proc.pid,checkpoint=str(cp),checkpoint_sha256=hashlib.sha256(blob).hexdigest(),
    original_training_limit_s=plan['hard_limit_per_method_including_acceptance_s'],
    additional_pilot_training_reserve_s=120,extra_shutdown_reserve_s=60,
    trainer_process_elapsed_s=time.time()-proc.create_time(),exact_cpu_continuation_preserved_in_checkpoint=True,
    no_early_checkpoint_validation=True,formal_test_enabled=False)
  with (dest/'gpu_pilot_budget_stop.json').open('x') as f:json.dump(row,f,indent=2)
  proc.send_signal(signal.SIGINT);entries.remove(e)
  print(json.dumps(row),flush=True)
 if entries:time.sleep(10)
'''.replace('REMOTE',repr(r)).replace('PLAN',repr(plan))
    f=c.open_sftp()
    try:
        with f.file(r+'/gpu_pilot_budget_guard.py','wx') as x:x.write(code)
    finally:f.close()
    cmd='timeout 18000s taskset -c 92 '+ssh.PYTHON+' -B '+shlex.quote(r+'/gpu_pilot_budget_guard.py')+' > '+shlex.quote(r+'/gpu_pilot_budget_guard.log')+' 2>&1'
    try:
        ssh.execute(c,'tmux new-session -d -s compare_v2_run02_gpu_budget '+shlex.quote(cmd))
        output=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run02/cuda_budget_guard_start.json'
        with output.open('x',encoding='utf-8') as f:json.dump(dict(remote=r,source_sha256=hashlib.sha256(code.encode()).hexdigest(),
            command=cmd,additional_training_reserve_s=120,extra_closing_reserve_s=60,only_owned_registered_trainers=True),f,indent=2)
        print('Conservative budget guard started for the four exact owned trainer PIDs')
    finally:c.close()
if __name__=='__main__':main()
