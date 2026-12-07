"""Stage, start once, and inspect the authorized run08 paired RF diagnostic."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shlex
import comparison_run06_remote as m

LOCAL=m.LOCAL.parent/'run08_rf_paired_diagnostic'
REMOTE=m.BASE+'/run08_rf_paired_diagnostic'
WORK=REMOTE+'/workspace'
PARENT=m.REMOTE+'/recovery_r2/outputs/RouteFinder/timeout.pt'
PY=m.OLD+'/envs/RouteFinder/bin/python'


def save(name,value):
    with (LOCAL/name).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def stage(c):
    LOCAL.mkdir(exist_ok=False)
    plan=dict(schema='run08-preregistered-paired-rf-v1',utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        parent_cursor=4685,target_cursor=5244,new_updates_per_branch=559,complete_epochs=[22,23],
        recipes=dict(A='encoding_unit_rms',B='encoding_unit_rms_plus_legal_logit_rms'),
        B_identity='new recipe warm-start; parent model/Adam/RNG retained; parent updates not B updates',
        cases=['r101','r201','rc101','rc201'],seeds=[73001,73002,73003],conditions=6,starts=4,
        weighting='within case-condition: four-start then three-seed mean; 24 equal cells',
        gate=['B epoch22 six-condition learning gate','B epoch23 six-condition learning gate',
            'B endpoint panel mean > A endpoint','B endpoint panel mean > B start'],
        branch_seconds=7200,total_cpu_seconds=14400,maximum_physical_cores=2,admission_seconds=1800,
        single_attempt_per_branch=True,automatic_retry=False,validation_allowed=False,formal_test_enabled=False,
        subsequent_training_or_validation_authorized=False,CaDA_additions=False,other_methods_rerun=False)
    save('preregistration.json',plan)
    state=m.query(c,"import pathlib,json,shutil;r=pathlib.Path("+repr(REMOTE)+");r.mkdir();shutil.copytree(pathlib.Path("+repr(m.BASE+'/run07_cada_acceptance_rf_analysis/workspace')+"),r/'workspace');print(json.dumps(dict(remote=str(r),workspace=str(r/'workspace'))))")
    s=c.open_sftp()
    try:
        for name in ['paired_routefinder_run08.py','queue_comparison_run08.py']:
            source=m.EXT/'tools'/name
            with s.file(WORK+'/'+m.EXT.name+'/tools/'+name,'wx') as f:f.write(source.read_bytes())
            (LOCAL/name).write_bytes(source.read_bytes())
        with s.file(REMOTE+'/preregistration.json','wx') as f:f.write((LOCAL/'preregistration.json').read_bytes())
        with s.file(REMOTE+'/detect_resources.py','wx') as f:f.write(Path('C:/Users/mmc/.agents/skills/get-available-resources/scripts/detect_resources.py').read_bytes())
        for name in ['执行端Codex_run08_RF配对诊断与方法收口.txt','对比方法_收口总规划_20261023.txt']:
            (LOCAL/name).write_bytes((m.ROOT/'CC_Compare/docs'/name).read_bytes())
    finally:s.close()
    m.ssh.execute(c,m.ssh.PYTHON+' -B '+shlex.quote(REMOTE+'/detect_resources.py')+' -o '+shlex.quote(REMOTE+'/detected_resources.json'))
    save('stage.json',state)
    print(json.dumps(state))


def queue(c):
    deadline=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=1800)
    commands={b:[PY,'-B',WORK+'/'+m.EXT.name+'/tools/paired_routefinder_run08.py',
        '--parent',PARENT,'--out',REMOTE+'/outputs/'+b,'--branch',b,'--cpu','{cpu}','--absolute-deadline','{deadline}'] for b in ['A','B']}
    p=dict(workspace=WORK,probe_python=m.ssh.PYTHON,resource_code=m.RESOURCE_CODE,
        admission_deadline=deadline.isoformat(),commands=commands,maximum_physical_cores=2,total_cpu_seconds_at_most=14400)
    save('queue_plan.json',p)
    s=c.open_sftp()
    try:
        with s.file(REMOTE+'/queue_plan.json','wx') as f:f.write((LOCAL/'queue_plan.json').read_bytes())
    finally:s.close()
    m.ssh.execute(c,'tmux new-session -d -s compare_run08_admission '+shlex.join([m.ssh.PYTHON,'-B',WORK+'/'+m.EXT.name+'/tools/queue_comparison_run08.py','--plan',REMOTE+'/queue_plan.json']))
    save('queue_started.json',dict(tmux='compare_run08_admission',utc=dt.datetime.now(dt.timezone.utc).isoformat(),admission_deadline=deadline.isoformat(),remote=REMOTE))
    print(json.dumps(dict(queue_started=True,admission_deadline=deadline.isoformat())))


def status(c):
    code='''import pathlib,json
r=pathlib.Path(REMOTE);d={}
for name in ['queue_identity.json','queue_complete.json','resources_latest.json','A_started.json','B_started.json','A_not_started.json','B_not_started.json','A_launch_failure.json','B_launch_failure.json']:
 if (r/name).exists():
  v=json.loads((r/name).read_text())
  if name=='resources_latest.json':v={k:v[k] for k in ['utc','idle_candidates','memory_available']}
  v.pop('resources',None);d[name]=v
for b in ['A','B']:
 for name in ['identity.json','output_semantics.json','next_update_resume.json','progress.json','panel_before_progress.json','panel_after_progress.json','complete.json','failure.json','timeout.json','resource_accounting.json']:
  p=r/'outputs'/b/name
  if p.exists():
   v=json.loads(p.read_text())
   if name=='identity.json':v={k:v[k] for k in ['branch','branch_recipe','parent_cursor','target_cursor']}
   d[b+'/'+name]=v
 if (r/(b+'.exit')).exists():d[b+'/exit']=int((r/(b+'.exit')).read_text())
 if (r/(b+'.log')).exists():d[b+'/log_tail']=(r/(b+'.log')).read_text()[-1200:]
print(json.dumps(d))'''.replace('REMOTE',repr(REMOTE))
    d=m.query(c,code)
    (LOCAL/'live_status.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(d))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['stage','queue','status']);a=ap.parse_args()
    c,_=m.ssh.connect(m.ROOT/'.vscode/sftp.json')
    try:globals()[a.action](c)
    finally:c.close()
