"""Switch only owned GPU pilots to the verified batched-mask revision."""
import hashlib
import json
import shlex
import static_rrp_remote as ssh

LOCAL=ssh.ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel'

def main():
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
    r=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_gpu_v3_20261021/run01'
    proof=json.loads((LOCAL/'gpu_mask_semantics_r2.json').read_text(encoding='utf-8'))
    if not proof['passed'] or proof['compared_action_bits']!=1473792:raise ValueError('All train mask comparisons must pass')
    deterministic=json.loads((LOCAL/'mask_deterministic_operators.json').read_text(encoding='utf-8'))
    if deterministic!={'cumsum':'passed','cummax':'passed'}:raise ValueError('Deterministic CUDA operators must be supported')
    plan=json.loads((LOCAL/'sealed_launch_plan.json').read_text(encoding='utf-8'))
    rows=[]
    for a in plan['allocations']:
        cmd=list(a['command']);cmd[2]=cmd[2].replace('train_gpu.py','train_gpu_r2.py')
        cmd[cmd.index('--out')+1]=r+'/outputs_r2/'+a['method'];cmd[cmd.index('--starts')+1]='32'
        rows.append(dict(**{k:v for k,v in a.items() if k!='command'},command=cmd))
    revision=dict(source_revision='gpu-v3-r2-exact-analytic-masks',starts=32,fresh_seeded_training=True,old_r1_results_preserved=True,
        no_cpu_training_stopped=True,old_cpu_checkpoints_unchanged=True,allocations=rows,mask_test=proof,
        mask_deterministic_operators=deterministic,validation_allowed=False,formal_test_enabled=False,
        prior_mask_test_driver_failure_preserved=True,original_deadlines_not_extended=True)
    with (LOCAL/'r2_launch_plan.json').open('x',encoding='utf-8') as f:json.dump(revision,f,indent=2)
    code='''import pathlib,json,psutil,signal,time,subprocess,os,datetime
r=pathlib.Path(REMOTE);plan=json.loads((r/'r2_launch_plan.json').read_text());old=json.loads((r/'launch_plan.json').read_text())
proof=json.loads((r/'outputs/gpu_mask_semantics_r2.json').read_text());assert proof['passed'] and proof['compared_action_bits']==1473792
owned=[]
for a in old['allocations']:
 found=[]
 for p in psutil.process_iter(['pid','cmdline','create_time']):
  try:
   if p.info['cmdline']==a['command']:found.append(p)
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 assert len(found)==1,'Only exact owned r1 GPU workers may be stopped'
 owned.append(found[0])
with (r/'r1_superseded_after_mask_verification.json').open('x') as f:json.dump(dict(reason='Verified float64 GPU action masks and 32-trajectory batches replace CPU candidate loops',
 pids=[p.pid for p in owned],original_evidence_preserved=True,CPU_trainers_stopped=False),f,indent=2)
for p in owned:p.send_signal(signal.SIGTERM)
gone,alive=psutil.wait_procs(owned,timeout=120);assert not alive,'Do not overlap the old and new allocator limits'
o=r/'outputs_r2';o.mkdir();env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='1',PYTHONDONTWRITEBYTECODE='1',CUBLAS_WORKSPACE_CONFIG=':4096:8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
jobs=[]
for a in plan['allocations']:
 remaining=int(a['deadline']-time.time());assert remaining>120
 log=(o/(a['method']+'.log')).open('x')
 cmd=['timeout','-k','60s',str(remaining)+'s','taskset','-c',str(a['cpu']),*a['command']]
 p=subprocess.Popen(cmd,cwd=r/'workspace',env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((a,p,log))
with (r/'r2_started.json').open('x') as f:json.dump([dict(method=a['method'],pid=p.pid,command=a['command']) for a,p,_ in jobs],f,indent=2)
with (o/'resource_monitor.jsonl').open('x',buffering=1) as monitor:
 while jobs:
  raw=subprocess.check_output(['nvidia-smi','--id=1','--query-gpu=index,utilization.gpu,memory.used,memory.free,power.draw','--format=csv,noheader,nounits'],text=True).strip()
  row=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),gpu=raw,methods=[])
  for a,p,log in jobs[:]:
   q=o/a['method']/'progress.json';state=json.loads(q.read_text()) if q.exists() else dict(method=a['method'],initializing=True)
   row['methods'].append(state)
   if p.poll() is not None:
    (o/(a['method']+'.exit')).write_text(str(p.returncode));log.close();jobs.remove((a,p,log))
  monitor.write(json.dumps(row)+chr(10))
  if jobs:time.sleep(10)
(r/'r2_all.done').write_text('done')
'''.replace('REMOTE',repr(r))
    f=c.open_sftp()
    try:
        with f.file(r+'/r2_launch_plan.json','wx') as x:x.write(json.dumps(revision))
        with f.file(r+'/r2_bootstrap.py','wx') as x:x.write(code)
    finally:f.close()
    shell='PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 92 '+ssh.PYTHON+' -B '+shlex.quote(r+'/r2_bootstrap.py')+' > '+shlex.quote(r+'/r2_bootstrap.log')+' 2>&1'
    try:
        ssh.execute(c,'tmux new-session -d -s compare_gpu_v3_r2_parallel '+shlex.quote(shell))
        with (LOCAL/'r2_remote_start.json').open('x',encoding='utf-8') as f:json.dump(dict(command=shell,bootstrap_sha256=hashlib.sha256(code.encode()).hexdigest(),remote=r),f,indent=2)
        print('Verified GPU-mask revision dispatched: AM, POMO, DeepACO concurrently, 32 trajectories each')
    finally:c.close()
if __name__=='__main__':main()
