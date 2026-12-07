"""Finite stage3 completion: qualified reservation, strict replay, immutable pull, v4 export."""
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path,PurePosixPath
import shlex
import stat
import subprocess
import sys
import time
import traceback
import static_rrp_remote as ssh
from comparison_stage3_remote import LOCAL,remote,old,RESOURCE_CODE,write,sha

METHODS=['AttentionModel','POMO','DeepACO','CaR']
def log(stage,**kw):
    d=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=stage,**kw)
    with (LOCAL/'completion_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(d,ensure_ascii=False)+'\n')
    print(json.dumps(d,ensure_ascii=False),flush=True)
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def query(c,code):return json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
def snapshot(c,s):
    code='''import pathlib,json
r=pathlib.Path(REMOTE);r5=pathlib.Path(REPAIR);cpu={};repairs={}
for m in METHODS:
 p=r/'outputs'/m;cpu[m]=dict(exited=(r/'outputs'/(m+'.exit')).exists(),progress=json.loads((p/'progress.json').read_text()) if (p/'progress.json').exists() else None,eligible=False)
 q=p/'training50_review.json'
 if q.exists():cpu[m]['eligible']=bool(json.loads(q.read_text())['passed'])
for m in ['CaDA','RouteFinder']:repairs[m]=dict(exited=(r5/(m+'.exit')).exists(),blocked=(r5/(m+'_queue_blocked.json')).exists())
print(json.dumps(dict(cpu=cpu,repairs=repairs)))'''.replace('REMOTE',repr(remote(s))).replace('REPAIR',repr(remote(s).rsplit('/',1)[0]+'/run05_degeneration_repair')).replace('METHODS',repr(METHODS))
    return query(c,code)
def wait_jobs(seconds=43200):
    until=time.monotonic()+seconds;last=None
    while time.monotonic()<until:
        c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
        try:d=snapshot(c,s)
        finally:c.close()
        compact={m:(x['progress']['update'] if x['progress'] else None,x['exited']) for m,x in d['cpu'].items()}
        if compact!=last:log('waiting_existing_jobs',cpu=compact,repairs=d['repairs']);last=compact
        if all(x['exited'] for x in d['cpu'].values()) and all(x['exited'] or x['blocked'] for x in d['repairs'].values()):return d
        time.sleep(30)
    raise TimeoutError('Finite stage3 completion wait expired; no new training launched')
def upload(c,path,target):
    f=c.open_sftp()
    try:
        ssh.parents(f,str(PurePosixPath(target).parent))
        with f.file(target,'wx') as x:x.write(Path(path).read_bytes())
    finally:f.close()
def deploy_final_tools(c,s):
    r=remote(s);tool=r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/'
    files={'validate_comparison_stage3.py':ssh.EXT/'tools/validate_comparison_stage3.py','current_validation_scope.py':ssh.EXT/'scripts/static_profit/experiment_scope.py','current_validation_ledger.py':ssh.EXT/'scripts/comparison_methods_v2/budget_ledger.py','audit_comparison_stage3.py':ssh.EXT/'tools/audit_comparison_stage3.py','plot_comparison_stage3.py':ssh.EXT/'tools/plot_comparison_v2.py'}
    manifest={}
    for name,p in files.items():upload(c,p,tool+name);manifest['C-VRP_Cold-chainVehicleRoutingProblem/tools/'+name]=sha(p)
    write(LOCAL/'finalization_tool_manifest.json',manifest)
    return manifest
def idle(c,minimum=1):
    res=query(c,RESOURCE_CODE)
    if len(res['idle_candidates'])<minimum:raise RuntimeError('No idle physical cores; no preemption and no reservation')
    return res
def validate(c,s,status,tools):
    r=remote(s);entries=[]
    binding=module('stage3_validation_binding_local',ssh.EXT/'tools/validate_comparison_stage3.py')
    for m in METHODS:
        if not status['cpu'][m]['eligible']:continue
        code='''import pathlib,json,hashlib
r=pathlib.Path(REMOTE);p=r/'outputs'/METHOD
identity=json.loads((p/'identity.json').read_text());cp=p/'epoch50.pt';source=dict(identity['source']);w=r/'workspace'
for name in ['validate_comparison_stage3.py','current_validation_scope.py','current_validation_ledger.py']:
 p2=w/'C-VRP_Cold-chainVehicleRoutingProblem/tools'/name;source[str(p2.relative_to(w))]=hashlib.sha256(p2.read_bytes()).hexdigest()
for p2 in (w/'CC_Compare/models'/METHOD).rglob('*.py'):source[str(p2.relative_to(w))]=hashlib.sha256(p2.read_bytes()).hexdigest()
print(json.dumps(dict(identity=identity,sha256=hashlib.sha256(cp.read_bytes()).hexdigest(),source=source)))'''.replace('REMOTE',repr(r)).replace('METHOD',repr(m))
        info=query(c,code);res=idle(c);core=res['idle_candidates'][-1]
        folder=LOCAL/'validation_inputs'/m;folder.mkdir(parents=True,exist_ok=False)
        settings=binding.configuration(m,info['sha256'],info['source'],info['identity']);write(folder/'configuration.json',settings);write(folder/'resource.json',res)
        # Import and merge the ACTIVE ledger at reservation time, never the old payload module.
        ledger=module('stage3_active_reservation_'+m,ssh.EXT/'scripts/comparison_methods_v2/budget_ledger.py')
        receipt=folder/'receipt.json';reserved=ledger.reserve(settings,receipt)
        snapshot=folder/'ledger_snapshot.json';snapshot.write_bytes(ledger.DEFAULT_LEDGER.read_bytes())
        dest=r+'/validation_inputs/'+m
        for name in ['configuration.json','receipt.json','ledger_snapshot.json']:upload(c,folder/name,dest+'/'+name)
        cmd=[old(s)+'/envs/'+m+'/bin/python','-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/validate_comparison_stage3.py','--method',m,'--checkpoint',r+'/outputs/'+m+'/epoch50.pt','--out',r+'/validations/'+m,'--cpu',str(core),'--receipt',dest+'/receipt.json','--ledger-snapshot',dest+'/ledger_snapshot.json','--configuration',dest+'/configuration.json']
        shell='export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1; mkdir -p '+shlex.quote(r+'/validations')+'; cd '+shlex.quote(r+'/workspace')+'; timeout 360s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in cmd)+' > '+shlex.quote(r+'/validations/'+m+'.log')+' 2>&1; echo $? > '+shlex.quote(r+'/validations/'+m+'.exit')
        ssh.execute(c,'tmux new-session -d -s compare_stage3_val_'+m+' '+shlex.quote(shell))
        record=dict(method=m,configuration_id=reserved['configuration_id'],budget_used=reserved['total'],command=cmd,receipt_precedes_launch=True);write(folder/'launch.json',record);entries.append(record);log('validation_started',**record)
        # Sequential validations reuse a single currently idle physical core.
        until=time.monotonic()+420
        while time.monotonic()<until:
            d=query(c,'import pathlib,json; p=pathlib.Path('+repr(r+'/validations/'+m+'.exit')+'); print(json.dumps(dict(done=p.exists(),exit=p.read_text() if p.exists() else None)))')
            if d['done']:log('validation_exit',method=m,exit=d['exit']);break
            time.sleep(15)
        else:raise TimeoutError('Owned validation wrapper did not finish in bound')
    write(LOCAL/'validation_eligibility_and_launches.json',dict(entries=entries,new_configurations=len(entries),formal_test_enabled=False))
def audit(c,s):
    r=remote(s);r5=r.rsplit('/',1)[0]+'/run05_degeneration_repair';res=idle(c);core=res['idle_candidates'][-1]
    write(LOCAL/'audit_resource.json',res)
    cmd=[ssh.PYTHON,'-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_comparison_stage3.py','--root',r,'--repair-root',r5]
    plot=[ssh.PYTHON,'-B',r+'/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/plot_comparison_stage3.py','--curves',r+'/delivery/curves.json','--out',r+'/delivery/figures']
    shell='export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1; cd '+shlex.quote(r+'/workspace')+'; timeout 7200s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in cmd)+' > '+shlex.quote(r+'/audit.log')+' 2>&1; result=$?; echo "$result" > '+shlex.quote(r+'/audit.exit')+'; if [ "$result" -eq 0 ]; then timeout 300s taskset -c '+str(core)+' '+' '.join(shlex.quote(x) for x in plot)+' > '+shlex.quote(r+'/plot.log')+' 2>&1; echo $? > '+shlex.quote(r+'/plot.exit')+'; fi'
    ssh.execute(c,'tmux new-session -d -s compare_stage3_audit '+shlex.quote(shell));log('independent_audit_started',cpu=core)
    until=time.monotonic()+7600
    while time.monotonic()<until:
        report=query(c,'import pathlib,json; r=pathlib.Path('+repr(r)+'); print(json.dumps({n:(r/n).read_text() if (r/n).exists() else None for n in ["audit.exit","plot.exit"]}))')
        if report['audit.exit'] is not None:
            if int(report['audit.exit']):raise RuntimeError('Independent replay failed; raw outputs retained')
            if report['plot.exit'] is not None:
                if int(report['plot.exit']):raise RuntimeError('Diagnostic plotting failed')
                return
        time.sleep(30)
    raise TimeoutError('Independent audit did not complete in bound')
def pull(c,s):
    r=remote(s);r5=r.rsplit('/',1)[0]+'/run05_degeneration_repair'
    code='''import pathlib,hashlib,json,stat
roots={'cpu':pathlib.Path(REMOTE),'repair':pathlib.Path(REPAIR)};files={}
for label,r in roots.items():
 for p in r.rglob('*'):
  if p.is_symlink() or not p.is_file() or 'workspace' in p.relative_to(r).parts or 'matplotlib_cache' in p.parts:continue
  key=label+'/'+str(p.relative_to(r));files[key]=hashlib.sha256(p.read_bytes()).hexdigest()
print(json.dumps(files))'''.replace('REMOTE',repr(r)).replace('REPAIR',repr(r5))
    manifest=query(c,code);write(LOCAL/'remote_output_manifest.json',manifest);f=c.open_sftp();verified={}
    try:
        for relative,digest in manifest.items():
            rel=PurePosixPath(relative)
            if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe delivery path')
            if rel.name=='payload.zip':continue
            target=LOCAL/'remote'/Path(*rel.parts);target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():raise FileExistsError('Never overlay existing stage3 delivery')
            base=r if rel.parts[0]=='cpu' else r5;f.get(base+'/'+str(PurePosixPath(*rel.parts[1:])),str(target));assert sha(target)==digest;verified[relative]=digest
    finally:f.close()
    write(LOCAL/'verified_download_manifest.json',dict(files=verified,all_selected_sha_matched=True))
    d=json.loads((LOCAL/'remote/cpu/delivery/stage3_summary.json').read_text(encoding='utf-8'))
    def localize(x):
        if isinstance(x,dict):return {k:localize(v) for k,v in x.items()}
        if isinstance(x,list):return [localize(v) for v in x]
        if isinstance(x,str) and x.startswith(r+'/'):return str(LOCAL/'remote/cpu'/x[len(r)+1:])
        if isinstance(x,str) and x.startswith(r5+'/'):return str(LOCAL/'remote/repair'/x[len(r5)+1:])
        return x
    d=localize(d);old_summary=json.loads((LOCAL.parent/'run02/stage2_summary.json').read_text(encoding='utf-8'))
    for m in d['methods']:
        previous=next(x for x in old_summary['methods'] if x['method']==m['method']);m['historical_CPU_elapsed_s']=previous['training_elapsed_s'];m['historical_last_logged_cursor']=previous['completed_updates'];m['cumulative_CPU_elapsed_s']=previous['training_elapsed_s']+(m['accounting']['new_stage_elapsed_s'] if m['accounting'] else 0)
    d['historical_GPU_process_wall_seconds']=[]
    for phase in ['outputs','outputs_r2']:
        for m in ['AttentionModel','POMO','DeepACO']:
            p=LOCAL.parent/'run03_gpu_parallel/remote'/phase/m/'timeout.json'
            if p.exists():
                t=json.loads(p.read_text(encoding='utf-8'));d['historical_GPU_process_wall_seconds'].append(dict(method=m,revision=phase,elapsed_s=t['elapsed_s'],note='Concurrent process wall seconds; do not sum as exclusive GPU occupancy',source=str(p)))
    d['stage3_GPU_seconds']=0
    ledger=module('stage3_active_budget_at_delivery',ssh.EXT/'scripts/comparison_methods_v2/budget_ledger.py');ledger.bootstrap();d['global_budget']=ledger.counts(ledger.read(ledger.DEFAULT_LEDGER));(LOCAL/'final_budget_snapshot.json').write_bytes(ledger.DEFAULT_LEDGER.read_bytes())
    write(LOCAL/'stage3_summary.json',d)
    report=['# 第三阶段原检查点续训与退化修复','',f"新增完整路线方案严格重放：{d['new_route_replays']} 份。历史 CPU 103997 份、独立 GPU 68848 份，合计172845份；review02仅分层复核432份。以上均不是独立数据实例数。",'', '正式测试关闭。原CPU适配、独立GPU、修复分支身份分开；50轮不等于收敛。','']
    for m in d['methods']:
        cp=m['checkpoint'];report.extend([f"## {m['method']}",'',f"状态：{m['status']}。父保存cursor {m['identity']['parent_cursor']}；旧日志 {m['historical_last_logged_cursor']}。最终保存cursor {cp['cursor'] if cp else '无'}；新日志 {m['last_logged_cursor']}。",f"历史CPU秒数 {m['historical_CPU_elapsed_s']:.3f}；新增阶段秒数 {m['accounting']['new_stage_elapsed_s'] if m['accounting'] else '缺失'}；累计CPU秒数 {m['cumulative_CPU_elapsed_s']:.3f}。",f"检查点：{cp['path'] if cp else '无'}；SHA {cp['sha256'] if cp else '无'}。",'真实命令、依赖、原源码、每次恢复证明、固定六条件业务收益和失败详见stage3_summary.json及remote原件。',''])
    report.extend(['## 适配偏离','','AM仍为同策略greedy baseline，并非作者冻结rollout；CaR保留原rm_n_insert、第二动作stopped及自定义128候选profit教师。CaDA/RF修复分支不允许验证，不自动长训。','','## 交付状态','','Excel v4导出后仍须检查实际预览；视觉状态以visual_review.json为准。未提交或推送。'])
    with (LOCAL/'README.md').open('x',encoding='utf-8') as f:f.write('\n'.join(report)+'\n')
    log('all_selected_files_downloaded',files=len(verified),new_strict_route_replays=d['new_route_replays'])
def workbook():
    node=Path('C:/Users/mmc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe')
    skill=Path('C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1017.22136/skills/spreadsheets')
    started=LOCAL/'workbook/operation_started.json'
    if started.exists():raise RuntimeError('Workbook authoring already began; do not repeat artifact marker')
    marker=[str(node),str(skill/'container_tools/mark_artifact_operation_started.mjs'),'--operation-kind','edit','--expected-output-count','1','--output-format','xlsx']
    subprocess.run(marker,cwd=LOCAL/'workbook',check=True,timeout=120);write(started,dict(marker_completed=True))
    subprocess.run([str(node),str(LOCAL/'workbook/build.mjs')],cwd=LOCAL/'workbook',check=True,timeout=900)
    write(LOCAL/'completion_pipeline_result.json',dict(numerical_audit_complete=True,workbook_exported=True,visual_review_pending=True,formal_test_enabled=False));log('ARTIFACT_READY_VISUAL_REVIEW_PENDING')
def preserved():
    reports=[]
    for label,manifest,base in [('run01',LOCAL.parent/'run01/DELIVERY_SHA256.json',ssh.ROOT),('run02',LOCAL.parent/'run02/verified_download_manifest.json',LOCAL.parent/'run02/remote'),('run03_gpu_parallel',LOCAL.parent/'run03_gpu_parallel/gpu_verified_download_manifest.json',LOCAL.parent/'run03_gpu_parallel/remote')]:
        files=json.loads(manifest.read_text(encoding='utf-8'))['files'];bad=[p for p,h in files.items() if not (base/p).is_file() or sha(base/p)!=h];reports.append(dict(label=label,checked=len(files),mismatches=bad))
    workbook=LOCAL.parent/'run02/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v3.xlsx'
    reports.append(dict(label='Excel_v3',checked=1,mismatches=[] if sha(workbook)=='ce0e9e3ddc0a14b58b8059107336885b9f3a4e98a09d2d61b91564b16ec8295d' else [str(workbook)]))
    write(LOCAL/'historical_delivery_preservation_final.json',dict(reports=reports))
    if any(r['mismatches'] for r in reports):raise RuntimeError('Historical file SHA changed; preserve and report, never overwrite')
def main():
    try:
        seal=json.loads((LOCAL/'finalization_runtime_seal.json').read_text(encoding='utf-8'))
        for path,digest in seal['files'].items():
            if sha(ssh.ROOT/path)!=digest:raise RuntimeError('Sealed stage3 finalization source changed: '+path)
        status=wait_jobs();write(LOCAL/'finished_job_status.json',status)
        for path,digest in seal['files'].items():
            if sha(ssh.ROOT/path)!=digest:raise RuntimeError('Sealed stage3 finalization source changed during training: '+path)
        c,s=ssh.connect(ssh.ROOT/'.vscode/sftp.json')
        try:
            tools=deploy_final_tools(c,s);validate(c,s,status,tools);audit(c,s);pull(c,s)
        finally:c.close()
        result=subprocess.run([sys.executable,'-B',str(ssh.ROOT/'CC_Compare/scripts/verify_layout.py')],cwd=ssh.ROOT,capture_output=True,text=True,timeout=120)
        with (LOCAL/'verify_layout_final.log').open('x',encoding='utf-8') as f:f.write(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('Final source/freeze/layout verification failed')
        preserved()
        workbook()
    except BaseException as e:
        write(LOCAL/'completion_failure.json',dict(error=type(e).__name__+': '+str(e),traceback=traceback.format_exc(),formal_test_enabled=False));log('COMPLETION_FAILED',error=str(e));raise
if __name__=='__main__':main()
