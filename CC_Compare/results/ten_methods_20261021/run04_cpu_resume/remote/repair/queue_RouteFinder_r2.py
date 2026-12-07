import pathlib,subprocess,os,time,json,psutil,hashlib
r=pathlib.Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume');r5=pathlib.Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run05_degeneration_repair');core=93;start=time.monotonic();until=start+36000
siblings=[int(x) for x in pathlib.Path('/sys/devices/system/cpu/cpu'+str(core)+'/topology/thread_siblings_list').read_text().strip().split(',')]
while time.monotonic()<until:
 if (r/'outputs'/('DeepACO'+'.exit')).exists():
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
 (r5/('RouteFinder'+'_queue_blocked.json')).write_text(json.dumps(dict(status='NO_IDLE_OWNED_93',wait_seconds=time.monotonic()-start)));raise SystemExit(75)
env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='',JAX_PLATFORMS='cpu',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
(r5/('RouteFinder'+'_resource.json')).write_text(json.dumps(dict(core=core,siblings=siblings,usage=u,queue_wait_s=time.monotonic()-start,diagnosis_budget_begins_now=True)))
command=['timeout','--signal=INT','--kill-after=60s','7140s','taskset','-c',str(core)]+['/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/RouteFinder/bin/python', '-B', '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/diagnose_repair_comparison_stage3_r2.py', '--method', 'RouteFinder', '--old-root', '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02', '--out', '/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run05_degeneration_repair/RouteFinder', '--cpu', '93']
with (r5/('RouteFinder'+'.log')).open('x') as log:p=subprocess.run(command,cwd=r/'workspace',env=env,stdout=log,stderr=subprocess.STDOUT)
(r5/('RouteFinder'+'.exit')).write_text(str(p.returncode))
