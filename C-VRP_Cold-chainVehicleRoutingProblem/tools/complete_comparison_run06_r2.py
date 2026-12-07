"""Finite run06 completion: qualified RF validation, new-route replay, and v5 export."""
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import traceback
import static_rrp_remote as ssh
from comparison_run06_remote import LOCAL,REMOTE,WORK,OLD,RESOURCE_CODE,query,write
PARENT_LOCAL,PARENT_REMOTE=LOCAL,REMOTE
LOCAL=LOCAL/'recovery_r2'
REMOTE=REMOTE+'/recovery_r2'


def event(kind,**kw):
    d=dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),event=kind,**kw)
    with (LOCAL/'completion_events.jsonl').open('a',encoding='utf-8',buffering=1) as f:f.write(json.dumps(d,ensure_ascii=True)+'\n')
    print(json.dumps(d,ensure_ascii=True),flush=True)


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m


def snapshot(c):
    return query(c,"""import pathlib,json
r=pathlib.Path(REMOTE);d={}
for m in ['RouteFinder','CaDA']:
 p=r/'outputs'/m
 if m=='CaDA':p=p/'acceptance'
 d[m]=dict(started=(r/(m+'_started.json')).exists(),exited=(r/(m+'.exit')).exists(),not_started=(r/(m+'_not_started.json')).exists(),launch_failed=(r/(m+'_launch_failure.json')).exists())
 for n in ['progress.json','epoch_status.json','complete.json','failure.json','training50_review.json']:
  if (p/n).exists():d[m][n]=json.loads((p/n).read_text())
print(json.dumps(d))""".replace('REMOTE',repr(REMOTE)))


def wait_jobs():
    stop=dt.datetime.fromisoformat('2026-10-22T21:20:43+00:00').timestamp();last=None
    while time.time()<stop:
        c,_=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
        try:d=snapshot(c)
        finally:c.close()
        compact={m:dict(started=x['started'],exited=x['exited'],not_started=x['not_started'],cursor=x.get('progress.json',{}).get('cursor'),failed=x.get('failure.json')) for m,x in d.items()}
        if compact!=last:event('WAITING_OWNED_BRANCHES',branches=compact);last=compact
        if all(x['exited'] or x['not_started'] or x['launch_failed'] for x in d.values()):return d
        time.sleep(60)
    raise TimeoutError('Owned run06 wrappers did not finish by finite completion deadline')


def upload(c,path,target):
    f=c.open_sftp()
    try:
        ssh.parents(f,target.rsplit('/',1)[0])
        try:
            with f.file(target,'rb') as existing:data=existing.read()
        except FileNotFoundError:data=None
        if data is not None:
            if data!=Path(path).read_bytes():raise ValueError('Existing delivery source differs: '+target)
            return
        with f.file(target,'wx') as out:out.write(Path(path).read_bytes())
    finally:f.close()


def wait_idle(c,seconds=1800):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        r=query(c,RESOURCE_CODE)
        if r['idle_candidates'] and r['memory_available']>8*2**30:return r
        time.sleep(60)
    raise RuntimeError('No idle physical core for finite validation/replay; no preemption or reservation')


def prepare(c):
    files={
        'validate_routefinder_run06_r2.py':ssh.EXT/'tools/validate_routefinder_run06_r2.py',
        'audit_comparison_run06_r2.py':ssh.EXT/'tools/audit_comparison_run06_r2.py',
        'current_validation_scope.py':ssh.EXT/'scripts/static_profit/experiment_scope.py',
        'current_validation_ledger.py':ssh.EXT/'scripts/comparison_methods_v2/budget_ledger.py'}
    for name,path in files.items():upload(c,path,WORK+'/'+ssh.EXT.name+'/tools/'+name)


def validate(c,status):
    if not status['RouteFinder'].get('training50_review.json',{}).get('passed'):
        event('NO_NEW_VALIDATION',reason='RouteFinder epoch50 six-condition gate not passed');return
    resources=wait_idle(c);core=resources['idle_candidates'][-1]
    info=query(c,"""import pathlib,json,hashlib
r=pathlib.Path(REMOTE);w=r/'workspace';p=r/'outputs/RouteFinder';identity=json.loads((p/'identity.json').read_text());source=dict(identity['source'])
for name in ['validate_routefinder_run06_r2.py','comparison_run06_runtime_r2.py','current_validation_scope.py','current_validation_ledger.py']:
 f=w/'C-VRP_Cold-chainVehicleRoutingProblem/tools'/name;source[str(f.relative_to(w))]=hashlib.sha256(f.read_bytes()).hexdigest()
for f in (w/'CC_Compare/models/RouteFinder').rglob('*.py'):source[str(f.relative_to(w))]=hashlib.sha256(f.read_bytes()).hexdigest()
print(json.dumps(dict(identity=identity,sha256=hashlib.sha256((p/'epoch50.pt').read_bytes()).hexdigest(),source=source)))""".replace('REMOTE',repr(REMOTE)))
    binding=module('run06_validation_binding',ssh.EXT/'tools/validate_routefinder_run06_r2.py')
    settings=binding.configuration('RouteFinder',info['sha256'],info['source'],info['identity'])
    folder=LOCAL/'validation_inputs/RouteFinder';folder.mkdir(parents=True,exist_ok=False)
    write(folder/'configuration.json',settings);write(folder/'resource.json',resources)
    ledger=module('run06_active_atomic_ledger',ssh.EXT/'scripts/comparison_methods_v2/budget_ledger.py')
    receipt=ledger.reserve(settings,folder/'receipt.json')
    (folder/'ledger_snapshot.json').write_bytes(ledger.DEFAULT_LEDGER.read_bytes())
    destination=REMOTE+'/validation_inputs/RouteFinder'
    for name in ['configuration.json','receipt.json','ledger_snapshot.json']:upload(c,folder/name,destination+'/'+name)
    command=[OLD+'/envs/RouteFinder/bin/python','-B',WORK+'/'+ssh.EXT.name+'/tools/validate_routefinder_run06_r2.py',
        '--method','RouteFinder','--checkpoint',REMOTE+'/outputs/RouteFinder/epoch50.pt','--out',REMOTE+'/validations/RouteFinder',
        '--cpu',str(core),'--receipt',destination+'/receipt.json','--ledger-snapshot',destination+'/ledger_snapshot.json',
        '--configuration',destination+'/configuration.json']
    shell='export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1; mkdir -p '+shlex.quote(REMOTE+'/validations')+'; cd '+shlex.quote(WORK)+'; timeout 360s taskset -c '+str(core)+' '+shlex.join(command)+' > '+shlex.quote(REMOTE+'/validation.log')+' 2>&1; echo $? > '+shlex.quote(REMOTE+'/validation.exit')
    write(folder/'launch.json',dict(command=command,cpu=core,configuration_id=receipt['configuration_id'],receipt_precedes_launch=True))
    ssh.execute(c,'tmux new-session -d -s compare_run06_r2_rf_validation '+shlex.quote(shell));event('RF_VALIDATION_STARTED',cpu=core,configuration_id=receipt['configuration_id'])
    wait_exit(c,'validation',420)


def wait_exit(c,name,seconds):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        d=query(c,'import pathlib,json;p=pathlib.Path('+repr(REMOTE+'/'+name+'.exit')+');print(json.dumps(p.read_text() if p.exists() else None))')
        if d is not None:
            event(name.upper()+'_EXIT',code=int(d))
            if int(d):raise RuntimeError(name+' failed; original outputs preserved')
            return
        time.sleep(15)
    raise TimeoutError(name+' wrapper did not finish within bound')


def audit(c,status):
    if not any(x['started'] for x in status.values()):
        query(c,"""import pathlib,json
r=pathlib.Path(REMOTE);p=r/'delivery';p.mkdir();methods=[]
for m in ['RouteFinder','CaDA']:methods.append(dict(method=m,records={},checkpoints=[],launch=None,not_started=json.loads((r/(m+'_not_started.json')).read_text()),exit=None))
(p/'summary.json').write_text(json.dumps(dict(methods=methods,validation=[],condition_rows=[],train_panels=[],new_route_replays=0,replay_counts={},formal_test_enabled=False,convergence_claim=False)))
print(json.dumps(dict(no_new_numeric_outputs=True)))""".replace('REMOTE',repr(REMOTE)))
        return
    resources=wait_idle(c);core=resources['idle_candidates'][-1];write(LOCAL/'audit_resources.json',resources)
    cmd=[OLD+'/envs/RouteFinder/bin/python','-B',WORK+'/'+ssh.EXT.name+'/tools/audit_comparison_run06_r2.py','--root',REMOTE,'--parent-run',PARENT_REMOTE]
    shell='export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1; cd '+shlex.quote(WORK)+'; timeout 3600s taskset -c '+str(core)+' '+shlex.join(cmd)+' > '+shlex.quote(REMOTE+'/audit.log')+' 2>&1; echo $? > '+shlex.quote(REMOTE+'/audit.exit')
    ssh.execute(c,'tmux new-session -d -s compare_run06_r2_replay '+shlex.quote(shell));event('INDEPENDENT_REPLAY_STARTED',cpu=core)
    wait_exit(c,'audit',3660)


def pull(c):
    manifest=query(c,"""import pathlib,hashlib,json
r=pathlib.Path(REMOTE);d={}
for p in r.rglob('*'):
 if p.is_file() and 'workspace' not in p.relative_to(r).parts:d[str(p.relative_to(r))]=hashlib.sha256(p.read_bytes()).hexdigest()
print(json.dumps(d))""".replace('REMOTE',repr(REMOTE)))
    write(LOCAL/'remote_output_manifest.json',manifest);f=c.open_sftp()
    try:
        for relative,digest in manifest.items():
            target=LOCAL/'remote'/relative;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise FileExistsError('Preserve previous local evidence: '+str(target))
            f.get(REMOTE+'/'+relative,str(target))
            if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:raise ValueError('Downloaded output differs: '+relative)
    finally:f.close()
    data=json.loads((LOCAL/'remote/delivery/summary.json').read_text(encoding='utf-8'))
    def localize(value):
        if isinstance(value,dict):return {k:localize(v) for k,v in value.items()}
        if isinstance(value,list):return [localize(v) for v in value]
        if isinstance(value,str) and value.startswith(REMOTE+'/'):return str(LOCAL/'remote'/value[len(REMOTE)+1:])
        return value
    data=localize(data);write(LOCAL/'summary.json',data)
    write(LOCAL/'verified_download_manifest.json',dict(files=manifest,all_selected_sha_matched=True))
    event('OUTPUTS_DOWNLOADED',files=len(manifest),new_route_replays=data['new_route_replays'])


def workbook():
    node=Path('C:/Users/mmc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe')
    skill=Path('C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1017.22136/skills/spreadsheets')
    directory=LOCAL/'workbook';directory.mkdir(exist_ok=True)
    if (directory/'operation_started.json').exists():raise ValueError('Workbook operation already started; inspect retained state')
    subprocess.run([str(node),str(skill/'container_tools/mark_artifact_operation_started.mjs'),'--operation-kind','edit','--expected-output-count','1','--output-format','xlsx'],cwd=directory,check=True,timeout=120)
    write(directory/'operation_started.json',dict(marker_completed=True))
    subprocess.run([str(node),str(directory/'build.mjs')],cwd=directory,check=True,timeout=900)
    write(LOCAL/'delivery_pending_visual_review.json',dict(workbook_exported=True,visual_review_pending=True,formal_test_enabled=False))
    event('V5_READY_FOR_ACTUAL_VISUAL_REVIEW')


def main():
    with (LOCAL/'completion_process.json').open('x',encoding='utf-8') as f:
        import psutil
        json.dump(dict(pid=os.getpid(),created_at=psutil.Process().create_time(),command=[sys.executable,'-B',*sys.argv]),f,indent=2)
    try:
        state=wait_jobs();write(LOCAL/'finished_status.json',state)
        c,_=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
        try:
            prepare(c)
            try:validate(c,state)
            except Exception as e:
                write(LOCAL/'validation_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
                event('VALIDATION_FAILED_NO_RETRY',error=str(e))
            audit(c,state);pull(c)
        finally:c.close()
        subprocess.run([sys.executable,'-B',str(ssh.EXT/'tools/report_comparison_run06_r2.py')],check=True,timeout=120)
        workbook()
    except BaseException as e:
        write(LOCAL/'completion_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc()))
        event('COMPLETION_FAILED',error=str(e));raise


if __name__=='__main__':main()
