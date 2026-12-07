"""Queue bounded diagnosis only when a stage3-owned physical core is released."""
import json
from pathlib import Path
import shlex
import static_rrp_remote as ssh
from comparison_stage3_remote import LOCAL,remote,old,sha,write

def main():
    local=LOCAL.parent/'run05_degeneration_repair';local.mkdir(exist_ok=False)
    src=ssh.EXT/'tools/diagnose_repair_comparison_stage3.py'
    (local/src.name).write_bytes(src.read_bytes())
    launch=json.loads((LOCAL/'launch_plan.json').read_text())
    slots={x['method']:x['cpu'] for x in launch['commands']}
    plan=dict(source_sha256=sha(src),methods={'CaDA':dict(released_by='CaR',cpu=slots['CaR'],recipes=['encoding_unit_rms','author_coordinate_range']), 'RouteFinder':dict(released_by='DeepACO',cpu=slots['DeepACO'],recipes=['author_exponential_reward','encoding_unit_rms'])},diagnosis_seconds=3600,acceptance_seconds=3600,maximum_queue_wait_seconds=36000,additional_physical_cores=0,formal_test_enabled=False,validation_allowed=False)
    write(local/'queue_plan.json',plan)
    c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json');r=remote(s);r5=r.rsplit('/',1)[0]+'/run05_degeneration_repair'
    f=c.open_sftp()
    try:
        f.mkdir(r5)
        with f.file(r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'+src.name,'wx') as x:x.write(src.read_bytes())
        with f.file(r5+'/queue_plan.json','wx') as x:x.write((local/'queue_plan.json').read_bytes())
        for method,slot in plan['methods'].items():
            cmd=[old(s)+'/envs/'+method+'/bin/python','-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'+src.name,'--method',method,'--old-root',old(s),'--out',r5+'/'+method,'--cpu',str(slot['cpu'])]
            code='''import pathlib,subprocess,os,time,json,psutil,hashlib
r=pathlib.Path(REMOTE);r5=pathlib.Path(REPAIR);core=CORE;start=time.monotonic();until=start+36000
siblings=[int(x) for x in pathlib.Path('/sys/devices/system/cpu/cpu'+str(core)+'/topology/thread_siblings_list').read_text().strip().split(',')]
while time.monotonic()<until:
 if (r/'outputs'/(RELEASE+'.exit')).exists():
  u=psutil.cpu_percent(interval=3,percpu=True);blocked=False
  for p in psutil.process_iter():
   try:
    if p.pid==os.getpid() or not p.exe():continue
    af=p.cpu_affinity()
    if len(af)<=4 and set(af)&set(siblings):blocked=True
   except (psutil.AccessDenied,psutil.NoSuchProcess):pass
  if not blocked and all(u[x]<5 for x in siblings):break
 time.sleep(20)
else:
 (r5/(METHOD+'_queue_blocked.json')).write_text(json.dumps(dict(status='NO_IDLE_OWNED_CORE',wait_seconds=time.monotonic()-start)));raise SystemExit(75)
env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
(r5/(METHOD+'_resource.json')).write_text(json.dumps(dict(core=core,siblings=siblings,usage=u,queue_wait_s=time.monotonic()-start,diagnosis_budget_begins_now=True)))
command=['timeout','--signal=INT','--kill-after=60s','7140s','taskset','-c',str(core)]+COMMAND
with (r5/(METHOD+'.log')).open('x') as log:p=subprocess.run(command,cwd=r/'workspace',env=env,stdout=log,stderr=subprocess.STDOUT)
(r5/(METHOD+'.exit')).write_text(str(p.returncode))
'''.replace('REMOTE',repr(r)).replace('REPAIR',repr(r5)).replace('CORE',str(slot['cpu'])).replace('RELEASE',repr(slot['released_by'])).replace('METHOD',repr(method)).replace('COMMAND',repr(cmd))
            name=r5+'/queue_'+method+'.py'
            with f.file(name,'wx') as x:x.write(code)
            command=ssh.PYTHON+' -B '+shlex.quote(name)+' > '+shlex.quote(r5+'/queue_'+method+'.log')+' 2>&1'
            ssh.execute(c,'tmux new-session -d -s compare_stage3_repair_'+method+' '+shlex.quote(command))
        write(local/'deployment.json',dict(remote=r5,workspace=r+'/workspace',plan=plan))
    finally:f.close();c.close()
    print(json.dumps(dict(queued=plan['methods'],extra_cpu_cores=0,diagnosis_limit_per_method_s=3600,acceptance_limit_per_method_s=3600,formal_test_enabled=False)))
if __name__=='__main__':main()
