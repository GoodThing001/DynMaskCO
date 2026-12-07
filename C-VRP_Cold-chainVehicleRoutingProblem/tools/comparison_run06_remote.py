"""Manage only the two authorized run06 comparator branches."""
import argparse
import datetime
import json
from pathlib import Path
import shlex
import static_rrp_remote as ssh
from comparison_stage3_remote import RESOURCE_CODE

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run06_routefinder_cada'
BASE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022'
REMOTE=BASE+'/run06_routefinder_cada'
WORK=REMOTE+'/workspace'
OLD='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
CADA_DEADLINE=datetime.datetime.fromisoformat('2026-10-22T15:15:43+00:00')


def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)


def query(c,code,py=ssh.PYTHON):return json.loads(ssh.execute(c,py+' -B -c '+shlex.quote(code)))


def probe(c):
    data=query(c,RESOURCE_CODE)
    tag=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    write(LOCAL/('resources_'+tag+'.json'),data)
    return data


def stage(c):
    LOCAL.mkdir(parents=True,exist_ok=False)
    write(LOCAL/'authorization.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        RouteFinder=dict(parent_cursor=456,target=11400,seconds=28800,recipe='encoding_unit_rms',
            checkpoint='epoch50.pt',new_validation_configurations_at_most=1),
        CaDA=dict(seconds=7200,recipes_at_most=2,new_acceptance_tasks=456,validation_allowed=False),
        physical_cpus_at_most=2,other_methods_train=False,formal_test_enabled=False,repeat01=False))
    code='''import pathlib,json,shutil
r=pathlib.Path(REMOTE);r.mkdir();w=r/'workspace';shutil.copytree(pathlib.Path(PREVIOUS)/'workspace',w)
print(json.dumps(dict(remote=str(r),workspace=str(w),original_snapshot_copied=True)))'''.replace('REMOTE',repr(REMOTE)).replace('PREVIOUS',repr(BASE+'/run04_cpu_resume'))
    state=query(c,code)
    f=c.open_sftp()
    try:
        for name in ('comparison_run06_runtime.py','continue_routefinder_run06.py'):
            source=EXT/'tools'/name;f.put(str(source),WORK+'/'+EXT.name+'/tools/'+name)
            (LOCAL/name).write_bytes(source.read_bytes())
        f.put(str(EXT/'scripts/static_profit/experiment_scope.py'),WORK+'/'+EXT.name+'/tools/current_experiment_scope.py')
        f.put(str(EXT/'tools/review_train_acceptance_v2.py'),WORK+'/'+EXT.name+'/tools/review_train_acceptance_stage3.py')
        f.put('C:/Users/mmc/.agents/skills/get-available-resources/scripts/detect_resources.py',REMOTE+'/detect_resources.py')
    finally:f.close()
    write(LOCAL/'stage.json',state);print(json.dumps(state))


def start(c,method):
    marker=LOCAL/(method+'_started.json')
    if marker.exists():raise ValueError('branch already started; inspect existing identity')
    resources=probe(c);available=resources['idle_candidates']
    other='CaDA' if method=='RouteFinder' else 'RouteFinder'
    if (LOCAL/(other+'_started.json')).exists():
        used=json.loads((LOCAL/(other+'_started.json')).read_text())['cpu']
        available=[x for x in available if x!=used]
    if not available or resources['memory_available']<8*2**30:raise RuntimeError('No idle physical core or RAM')
    core=available[-1]
    parent=(BASE+'/run05_degeneration_repair/RouteFinder/repair_acceptance/epoch2.pt' if method=='RouteFinder' else
        BASE+'/run05_degeneration_repair/CaDA/source_recovered_r3/repair_acceptance/epoch2.pt')
    original=OLD+'/outputs/'+method+('/acceptance/epoch2.pt' if method=='RouteFinder' else '/acceptance_adamw_v2a/epoch2.pt')
    entry='continue_routefinder_run06.py' if method=='RouteFinder' else 'repair_cada_run06.py'
    py=OLD+'/envs/'+method+'/bin/python';out=REMOTE+'/outputs/'+method
    cmd=[py,'-B',WORK+'/'+EXT.name+'/tools/'+entry,'--parent',parent,'--original-parent',original,
        '--parent-history',parent.rsplit('/',1)[0]+'/training.jsonl','--out',out,'--cpu',str(core)]
    seconds=28800 if method=='RouteFinder' else min(7200,int((CADA_DEADLINE-datetime.datetime.now(datetime.timezone.utc)).total_seconds()))
    if seconds<300:raise RuntimeError('CaDA total deadline leaves insufficient time; no job launched')
    cmd+=['--seconds',str(seconds)]
    # Both independent processes receive their own external time bound.
    lines=['#!/bin/bash','set -u','ulimit -c 0','export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1',
        'cd '+shlex.quote(WORK),'mkdir -p '+shlex.quote(REMOTE+'/outputs'),
        'timeout --signal=INT --kill-after=30s '+str(seconds-30)+'s taskset -c '+str(core)+' '+shlex.join(cmd)+' > '+shlex.quote(REMOTE+'/'+method+'.log')+' 2>&1',
        'code=$?','printf "%s\\n" "$code" > '+shlex.quote(REMOTE+'/'+method+'.exit'),'exit "$code"','']
    job=LOCAL/(method+'_job.sh');job.write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    f=c.open_sftp()
    try:
        for name in [entry,'comparison_run06_runtime.py']:
            f.put(str(EXT/'tools'/name),WORK+'/'+EXT.name+'/tools/'+name)
            if not (LOCAL/name).exists():(LOCAL/name).write_bytes((EXT/'tools'/name).read_bytes())
        f.put(str(job),REMOTE+'/'+method+'_job.sh')
    finally:f.close()
    session='compare_run06_'+method.lower()
    ssh.execute(c,'tmux new-session -d -s '+session+' bash '+shlex.quote(REMOTE+'/'+method+'_job.sh'))
    record=dict(method=method,cpu=core,command=cmd,tmux=session,remote=REMOTE,
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),hard_limit_s=seconds,formal_test_enabled=False)
    write(marker,record);print(json.dumps(record))


def status(c,run_root=REMOTE):
    code='''import pathlib,json
r=pathlib.Path(REMOTE);out={}
q={}
for n in ['queue_identity.json','queue_complete.json','queue_resources_latest.json']:
 if (r/n).exists():
  v=json.loads((r/n).read_text())
  if n=='queue_resources_latest.json':v={k:v[k] for k in ['utc','idle_candidates','memory_available','narrow_affinity_processes']}
  q[n]=v
out['_queue']=q
for m in ['RouteFinder','CaDA']:
 p=r/'outputs'/m;d={}
 if r.name=='recovery_r2' and m=='CaDA':p=p/'acceptance'
 for n in ['progress.json','epoch_status.json','next_update_resume.json','failure.json','degeneration_stop.json','training50_review.json','resource_accounting.json','complete.json','chain_cause.json','selected_recipe.json']:
  if (p/n).exists():d[n]=json.loads((p/n).read_text())
 for suffix in ['_started.json','_not_started.json','_launch_failure.json']:
  if (r/(m+suffix)).exists():
   v=json.loads((r/(m+suffix)).read_text());v.pop('resources',None);d[suffix]=v
 if (r/(m+'.exit')).exists():d['exit']=(r/(m+'.exit')).read_text()
 if (r/(m+'.log')).exists():d['tail']=(r/(m+'.log')).read_text()[-1000:]
 out[m]=d
print(json.dumps(out))'''.replace('REMOTE',repr(REMOTE))
    print(json.dumps(query(c,code.replace(repr(REMOTE),repr(run_root)))))


def queue(c):
    branches={}
    for method in ('CaDA','RouteFinder'):
        parent=(BASE+'/run05_degeneration_repair/RouteFinder/repair_acceptance/epoch2.pt' if method=='RouteFinder' else
            BASE+'/run05_degeneration_repair/CaDA/source_recovered_r3/repair_acceptance/epoch2.pt')
        original=OLD+'/outputs/'+method+('/acceptance/epoch2.pt' if method=='RouteFinder' else '/acceptance_adamw_v2a/epoch2.pt')
        entry='continue_routefinder_run06.py' if method=='RouteFinder' else 'repair_cada_run06.py'
        branches[method]=dict(deadline=('2026-10-22T21:15:43+00:00' if method=='RouteFinder' else CADA_DEADLINE.isoformat()),
            maximum_seconds=28800 if method=='RouteFinder' else 7200,
            command=[OLD+'/envs/'+method+'/bin/python','-B',WORK+'/'+EXT.name+'/tools/'+entry,
                '--parent',parent,'--original-parent',original,'--parent-history',parent.rsplit('/',1)[0]+'/training.jsonl',
                '--out',REMOTE+'/outputs/'+method,'--cpu','{cpu}','--seconds','{seconds}'])
    plan=dict(workspace=WORK,probe_python=ssh.PYTHON,resource_code=RESOURCE_CODE,branches=branches,
        total_seconds_includes_preparation_and_wait=True,origin_utc='2026-10-22T13:15:43+00:00',maximum_physical_cores=2)
    if (LOCAL/'queue_plan.json').exists():
        if json.loads((LOCAL/'queue_plan.json').read_text())!=plan:raise ValueError('Existing queue plan differs')
    else:write(LOCAL/'queue_plan.json',plan)
    f=c.open_sftp()
    try:
        for name in ('comparison_run06_runtime.py','continue_routefinder_run06.py','repair_cada_run06.py','queue_comparison_run06.py'):
            f.put(str(EXT/'tools'/name),WORK+'/'+EXT.name+'/tools/'+name)
        f.put(str(LOCAL/'queue_plan.json'),REMOTE+'/queue_plan.json')
    finally:f.close()
    detected=query(c,'import pathlib,json;print(json.dumps(pathlib.Path('+repr(REMOTE+'/detected_resources.json')+').exists()))')
    if not detected:ssh.execute(c,ssh.PYTHON+' -B '+shlex.quote(REMOTE+'/detect_resources.py')+' --output '+shlex.quote(REMOTE+'/detected_resources.json'))
    session='compare_run06_admission'
    ssh.execute(c,'tmux new-session -d -s '+session+' '+shlex.join([ssh.PYTHON,'-B',WORK+'/'+EXT.name+'/tools/queue_comparison_run06.py','--plan',REMOTE+'/queue_plan.json']))
    write(LOCAL/'queue_started.json',dict(tmux=session,remote=REMOTE,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    print(json.dumps(dict(queue=session,deadlines={m:b['deadline'] for m,b in branches.items()})))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['stage','probe','start-rf','start-cada','status','status-r2','queue'])
    a=ap.parse_args();c,s=ssh.connect(ROOT/'.vscode/sftp.json')
    try:
        if a.action=='stage':stage(c)
        elif a.action=='probe':
            x=probe(c);print(json.dumps({k:x[k] for k in ('idle_candidates','memory_available','disk_free','gpu')}))
        elif a.action=='status':status(c)
        elif a.action=='status-r2':status(c,REMOTE+'/recovery_r2')
        elif a.action=='queue':queue(c)
        else:start(c,'RouteFinder' if a.action=='start-rf' else 'CaDA')
    finally:c.close()
