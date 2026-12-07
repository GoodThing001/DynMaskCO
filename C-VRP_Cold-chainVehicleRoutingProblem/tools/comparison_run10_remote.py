"""Prepare, register and run the single authorized six-method72-unit batch."""
import argparse
import datetime as dt
import importlib.util
import json
from pathlib import Path
import random
import shlex
import sys
import comparison_run06_remote as m

ROOT,EXT=m.ROOT,m.EXT
LOCAL=m.LOCAL.parent/'run10_six_methods_dev72'
REMOTE=m.BASE+'/run10_six_methods_dev72'
WORK=REMOTE+'/workspace'
METHODS=['ALNS','VNS','AttentionModel','POMO','DeepACO','CaR']


def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')


def upload(c,path,target):
    s=c.open_sftp()
    try:
        m.ssh.parents(s,str(Path(target).parent).replace('\\','/'))
        try:
            with s.file(target,'wx') as f:f.write(Path(path).read_bytes())
        except OSError:
            with s.file(target,'rb') as f:existing=f.read()
            if existing!=Path(path).read_bytes():raise ValueError('Existing staged content differs: '+target)
    finally:s.close()


def ledger_module():
    p=EXT/'scripts/comparison_methods_v2/budget_ledger.py'
    spec=importlib.util.spec_from_file_location('run10_current_budget',p);v=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=v;spec.loader.exec_module(v);return v


def prepare(c):
    if (LOCAL/'plan.json').exists():raise ValueError('Run10 plan already fixed')
    sources={n:EXT/'tools'/n for n in ['run_dev72_clock.py','run_dev72_unit.py','run_dev72_batch.py']}
    sources.update(run10_scope=EXT/'scripts/static_profit/experiment_scope.py')
    sources['run10_scope.py']=sources.pop('run10_scope')
    sources['run10_ledger.py']=EXT/'scripts/comparison_methods_v2/budget_ledger.py'
    for name,path in sources.items():
        upload(c,path,WORK+'/'+EXT.name+'/tools/'+name)
        (LOCAL/'source'/name).write_bytes(path.read_bytes())
    code='''import pathlib,json,hashlib,importlib.metadata as md,torch
w=pathlib.Path(WORK);base=pathlib.Path(BASE);out={}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for method in METHODS:
 source={};identity=None;cp=None;digest=None
 if method not in ['ALNS','VNS']:
  cp=base/'run04_cpu_resume/outputs'/method/'epoch50.pt';data=torch.load(cp,map_location='cpu',weights_only=False)
  assert data['cursor']==11400 and data['method']==method;identity=data['identity'];digest=sha(cp)
  source.update(identity['source'])
  for n,h in source.items():assert sha(w/n)==h,n
  files=list((w/'CC_Compare/models'/method).rglob('*.py'))
 else:
  files=list((w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit').glob('*.py'))
  if method=='ALNS':files+=list((w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/ALNS/alns').rglob('*.py'))
 files += [w/'C-VRP_Cold-chainVehicleRoutingProblem/tools'/n for n in ['run_dev72_clock.py','run_dev72_unit.py','run_dev72_batch.py','run10_scope.py','run10_ledger.py']]
 files += [w/'C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json',w/'C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/adapters/publication_model_v1_strict.py',w/'C-VRP_Cold-chainVehicleRoutingProblem/tools/preflight_publication_model_v1.py',w/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json']
 for p in files:source[str(p.relative_to(w))]=sha(p)
 out[method]=dict(checkpoint=str(cp) if cp else None,checkpoint_sha256=digest,identity=identity,source=source)
print(json.dumps(out))'''.replace('WORK',repr(WORK)).replace('BASE',repr(m.BASE)).replace('METHODS',repr(METHODS))
    py=m.OLD+'/envs/AttentionModel/bin/python'
    info=json.loads(m.ssh.execute(c,'CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 '+shlex.quote(py)+' -B -c '+shlex.quote(code)))
    write(LOCAL/'source_and_checkpoint_identity.json',info)
    ledger=ledger_module();configs={}
    for method in METHODS:
        row=info[method]
        for seed in [1000,1001,1002]:
            key=method+'_'+str(seed);identity=row['identity']
            cfg=dict(method=method,fold=0,seed=seed,checkpoint_sha256=row['checkpoint_sha256'],backend='cpu',cpu_threads=1,
                starts=1 if method in ['ALNS','VNS'] else 4,seconds=60.,source=row['source'],
                training_conditions=identity['conditions'] if identity else [],training_identity_sha256=ledger.key(identity) if identity else None,
                evaluation_condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),
                checkpoint_rule='run04 fixed epoch50 cursor11400; no checkpoint selection' if identity else 'NOT_APPLICABLE_CLASSICAL',
                timing_rule='includes fresh case/features, initializer, candidate scheduling, strict score/audit and acceptance; exclude model loading and train-only warmup',
                runtime_contract='fresh process and route cache per unit; seed after train-only warmup; GPU disabled',
                numerical_recipe='original full-profit '+method+' search; unchanged operators/starts')
            write(LOCAL/'budget'/key/'configuration.json',cfg);configs[key]=cfg
    rng=random.Random(20261023);blocks=[(case,seed) for case in ['c205','c206','c207','c208'] for seed in [1000,1001,1002]]
    rng.shuffle(blocks);tasks=[]
    for block,(case,seed) in enumerate(blocks,1):
        methods=METHODS.copy();rng.shuffle(methods)
        for method in methods:
            index=len(tasks)+1
            tasks.append(dict(index=index,block=block,case=case,seed=seed,method=method,
                unit_id=f'{index:02d}_{case}_{seed}_{method}',configuration_key=method+'_'+str(seed),
                python=m.OLD+'/envs/'+('AttentionModel' if method in ['ALNS','VNS'] else method)+'/bin/python',
                checkpoint=info[method]['checkpoint']))
    stage=json.loads((LOCAL/'stage.json').read_text());plan=dict(schema='fixed-six-method-dev72',methods=METHODS,
        tasks=tasks,run_order_seed=20261023,cpu=stage['cpu'],cpu_model=stage['cpu_model'],shared_cpu=True,GPU_enabled=False,
        workspace=WORK,entry=WORK+'/'+EXT.name+'/tools/run_dev72_unit.py',batch_seconds=7200,
        replay_and_report_seconds=1800,maximum_admission_seconds=1800,source_bindings=18,formal_test_enabled=False,
        seconds_per_unit=60,new_training=False,automatic_retries=0)
    write(LOCAL/'plan.json',plan)
    with (LOCAL/'task_order.csv').open('x',encoding='utf-8-sig',newline='') as f:
        import csv
        writer=csv.DictWriter(f,fieldnames=['index','block','case','seed','method','unit_id']);writer.writeheader()
        writer.writerows({k:t[k] for k in writer.fieldnames} for t in tasks)
    print(json.dumps(dict(prepared_units=len(tasks),configurations=len(configs),cpu=stage['cpu'])))


def reserve(c):
    if (LOCAL/'reservations_complete.json').exists():raise ValueError('Already registered; do not reserve a second batch')
    ledger=ledger_module();paths=ledger.discover();ledger.bootstrap(paths=paths)
    state=ledger.read(ledger.DEFAULT_LEDGER);needed={}
    for method in METHODS:
        b=state['buckets'].get(method+'|0',dict(legacy_floor=0,legacy={},reservations={}))
        new=0
        for seed in [1000,1001,1002]:
            cfg=ledger.read(LOCAL/'budget'/(method+'_'+str(seed))/'configuration.json');fingerprint=ledger.key(ledger.normalized(cfg))
            if not any(ledger.key(ledger.normalized(r['settings']))==fingerprint for group in [b['legacy'],b['reservations']] for r in group.values()):new+=1
        needed[method]=dict(used_before=ledger.used(b),new_configurations=new,after=ledger.used(b)+new,cap=12)
    write(LOCAL/'budget_preflight.json',needed)
    if any(x['after']>12 for x in needed.values()):raise ValueError('Insufficient validation budget; see budget_preflight.json')
    receipts=[]
    for method in METHODS:
        for seed in [1000,1001,1002]:
            folder=LOCAL/'budget'/(method+'_'+str(seed));cfg=ledger.read(folder/'configuration.json')
            receipt=ledger.reserve(cfg,folder/'receipt.json',paths=paths)
            receipts.append(dict(method=method,seed=seed,configuration_id=receipt['configuration_id'],total=receipt['total'],duplicate=receipt['duplicate_configuration']))
    (LOCAL/'ledger_snapshot.json').write_bytes(ledger.DEFAULT_LEDGER.read_bytes())
    for method in METHODS:
        for seed in [1000,1001,1002]:
            key=method+'_'+str(seed)
            for name in ['configuration.json','receipt.json']:upload(c,LOCAL/'budget'/key/name,REMOTE+'/budget/'+key+'/'+name)
    upload(c,LOCAL/'ledger_snapshot.json',REMOTE+'/ledger_snapshot.json')
    upload(c,LOCAL/'plan.json',REMOTE+'/plan.json');upload(c,LOCAL/'task_order.csv',REMOTE+'/task_order.csv')
    write(LOCAL/'reservations_complete.json',dict(receipts=receipts,count=len(receipts),before_launch=True,
        no_refunds=True,MASKCO_exception_budget_modified=False,formal_test_enabled=False))
    print(json.dumps(dict(reserved=len(receipts),budget=needed)))


def start(c):
    if (LOCAL/'started.json').exists():raise ValueError('Single batch already started')
    if not (LOCAL/'reservations_complete.json').exists():raise ValueError('Reserve before launch')
    plan=json.loads((LOCAL/'plan.json').read_text());cpu=plan['cpu']
    resource=m.query(c,"import json,os,psutil,shutil;print(json.dumps({'affinity':sorted(os.sched_getaffinity(0)),'memory_available':psutil.virtual_memory().available,'disk_free':shutil.disk_usage("+repr(REMOTE)+").free,'cpu_usage_percent':psutil.cpu_percent(interval=2,percpu=True)["+str(cpu)+"]}))")
    write(LOCAL/'launch_resources.json',resource)
    if cpu not in resource['affinity'] or resource['memory_available']<2*2**30 or resource['disk_free']<2**30:
        raise RuntimeError('Shared CPU/memory/disk admission unavailable; no job launched')
    py=m.OLD+'/envs/AttentionModel/bin/python'
    cmd=[py,'-B',WORK+'/'+EXT.name+'/tools/run_dev72_batch.py','--plan',REMOTE+'/plan.json']
    shell='\n'.join(['#!/bin/bash','ulimit -c 0',
        'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        'cd '+shlex.quote(WORK),
        'timeout --signal=INT --kill-after=30s 7170s taskset -c '+str(cpu)+' '+shlex.join(cmd)+' > '+shlex.quote(REMOTE+'/batch.log')+' 2>&1',
        'code=$?','printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/batch.exit'),'exit "$code"'])
    (LOCAL/'batch_job.sh').write_text(shell+'\n',encoding='utf-8',newline='\n')
    upload(c,LOCAL/'batch_job.sh',REMOTE+'/batch_job.sh')
    write(LOCAL/'started.json',dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),command=cmd,cpu=cpu,
        tmux='compare_run10_dev72',single_attempt=True,batch_seconds=7200,formal_test_enabled=False))
    m.ssh.execute(c,'tmux new-session -d -s compare_run10_dev72 bash '+shlex.quote(REMOTE+'/batch_job.sh'))
    print(json.dumps(dict(started=True,cpu=cpu,units=72,tmux='compare_run10_dev72')))


def status(c,root=REMOTE):
    code='''import pathlib,json;r=pathlib.Path(REMOTE);out={}
for name in ['batch_started.json','progress.json','current_unit.json','batch_complete.json','audit_complete.json']:
 if (r/name).exists():out[name]=json.loads((r/name).read_text())
for name in ['batch.exit','audit.exit']:
 if (r/name).exists():out[name]=int((r/name).read_text())
print(json.dumps(out))'''.replace('REMOTE',repr(root))
    return m.query(c,code)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','reserve','start','status']);ap.add_argument('--phase',choices=['recovery_r1']);a=ap.parse_args()
    c,_=m.ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if a.action=='status':print(json.dumps(status(c,REMOTE+'/'+a.phase if a.phase else REMOTE)))
        else:globals()[a.action](c)
    finally:c.close()
