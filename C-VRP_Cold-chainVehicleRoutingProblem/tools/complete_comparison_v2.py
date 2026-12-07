"""Bounded completion of the already registered run02, without extra training.

Waits for the four owned jobs, applies the sealed epoch50 gate, reserves at
most one eligible validation per method, audits and downloads the result.
It cannot run formal tests, replace an epoch50 checkpoint, or start training.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import traceback
import static_rrp_remote as ssh

ROOT,EXT=ssh.ROOT,ssh.EXT
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run02'
METHODS=['AttentionModel','POMO','DeepACO','CaR']

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def event(stage,**values):
    row=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=stage,**values)
    with (LOCAL/'completion_pipeline.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)

def command(name,*args,timeout=600):
    cmd=[sys.executable,'-B',str(EXT/'tools'/name),*args]
    target=LOCAL/'pipeline_logs'/(Path(name).stem+'_'+('_'.join(args) or 'run')+'.log')
    target.parent.mkdir(exist_ok=True)
    with target.open('x',encoding='utf-8') as f:
        result=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
    event('command',command=cmd,exit_code=result.returncode,log=str(target))
    if result.returncode:raise RuntimeError('Completion stage failed; evidence retained: '+str(target))

def remote_snapshot():
    c,s=ssh.connect(ROOT/'.vscode/sftp.json')
    remote=s['remotePath'].rstrip('/')+'/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02'
    code='''import pathlib,json
r=pathlib.Path(REMOTE);rows=[]
for m in ['AttentionModel','POMO','DeepACO','CaR']:
 p=r/'outputs'/m;x=dict(method=m)
 q=p/'train50/progress.json'
 if q.exists():x.update(json.loads(q.read_text()))
 q=p/'train50.exit'
 if q.exists():x['exit']=int(q.read_text())
 x['validation_reserved']=(p/'epoch50_receipt.json').exists()
 q=p/'validation50.exit'
 if q.exists():x['validation_exit']=int(q.read_text())
 rows.append(x)
guard=r/'gpu_pilot_budget_guard_plan.json'
print(json.dumps(dict(methods=rows,audit_done=(r/'delivery_audit.done').exists(),gpu_budget_guard_plan=json.loads(guard.read_text()) if guard.exists() else None)))'''.replace('REMOTE',repr(remote))
    try:return json.loads(ssh.execute(c,ssh.PYTHON+' -B -c '+shlex.quote(code)))
    finally:c.close()

def wait_until(kind,seconds):
    until=time.monotonic()+seconds;errors=0
    while time.monotonic()<until:
        try:report=remote_snapshot();errors=0
        except Exception as e:
            errors+=1;event('temporary_connection_failure',error=repr(e),consecutive=errors)
            if errors>=5:raise
            time.sleep(55);continue
        event('wait_'+kind,**report)
        if kind=='training' and all('exit' in x for x in report['methods']):return
        if kind=='validation' and all(not x['validation_reserved'] or 'validation_exit' in x for x in report['methods']):return
        if kind=='audit' and report['audit_done']:return
        time.sleep(55)
    raise TimeoutError('Bounded wait expired: '+kind)

def localize_and_report():
    remote=LOCAL/'remote/outputs'
    audit_exit=int((remote/'strict_delivery_audit.exit').read_text())
    plot_exit=int((remote/'plot.exit').read_text()) if (remote/'plot.exit').exists() else None
    if audit_exit or plot_exit!=0:raise RuntimeError('Independent route replay or plotting failed; inspect downloaded logs')
    d=json.loads((remote/'diagnostics/stage2_summary.json').read_text(encoding='utf-8'))
    root=json.loads((LOCAL/'remote_start.json').read_text(encoding='utf-8'))['remote']
    def local_path(value):
        if value and value.startswith(root+'/outputs/'):
            candidate=LOCAL/'remote'/value[len(root)+1:]
            if not candidate.exists():raise ValueError('Referenced evidence was not downloaded: '+str(candidate))
            return str(candidate)
        return value
    for section in ['methods','condition_rows','validation','failures','budget']:
        for row in d[section]:
            for k in ['evidence','checkpoint']:
                if k in row:row[k]=local_path(row[k])
            for cp in row.get('saved_checkpoints',[]):cp['path']=local_path(cp['path'])
    d['remote_root']=root;d['delivery_visual_review']='PENDING'
    write(LOCAL/'stage2_summary.json',d)
    checkpoint_manifest={x['method']:x['saved_checkpoints'] for x in d['methods']}
    write(LOCAL/'CHECKPOINT_MANIFEST_V2.json',checkpoint_manifest)
    lines=['# 对比方法第二阶段：适配修复与训练验收','',
        '正式测试关闭；本阶段不改Ours、数据、物理参数和冻结统计检验家族。50轮是训练预算，不代表已收敛。',
        '',f"独立重放 {d['strict_routes_replayed']} 条完整原实例路线；新验证逐实例记录 {len(d['validation'])} 条。完整诊断见 stage2_summary.json、remote/outputs/diagnostics/curves.json 和 figures。",'',
        '## 语义与实现身份','',
        'CaDA在扩展层将合法动作转为0/-inf注意力掩码，最终硬掩码保留；四个不同首客户的强制动作不计策略梯度。DeepACO逐蚂蚁变长完整路径包含初始仓库、每次返仓及末次返仓；无padding或虚假0→0沉积。受控张量、原实例有向边多重集合和下一步优化器恢复检查均有独立日志。',
        '', 'AM保留同策略greedy baseline，并非作者冻结rollout参照。CaDA正确入口为AdamW v2a；原Adam短试验保留。RouteFinder保留原RL4CO默认tanh=0，未恢复原指数奖励归一化。CaR保留原rm_n_insert和第二动作stopped逻辑，使用披露的128个完整净效益候选教师；不能称完全原样复现。',
        '', '## 六方法实际训练','',
        '| 方法 | 两轮门槛 | 下一步恢复 | 已完成轮 | 状态 |',
        '|---|---|---|---:|---|']
    for m in d['methods']:
        lines.append(f"| {m['method']} | {'通过' if m['acceptance_passed'] else '未通过'} | {'逐项一致' if m['resume_exact'] else '未通过'} | {m['completed_epochs']:.3f} | {m['status']} |")
    for m in d['methods']:
        lines+=['',f"### {m['method']}",'',f"作者commit：`{m['commit']}`。依赖：`{json.dumps(m['dependencies'],ensure_ascii=False)}`。",'',
            '两轮实际命令：','', '```text',' '.join(m['command']),'```',
            '',f"最终记录 {m['completed_updates']} 次更新；末轮非零策略梯度任务 {m['nonzero_gradient_batches']}，零优势比例 {m['zero_advantage_fraction']}。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。",'',
            f"完整逐实例路线、严格评价净效益与学习诊断：`{m['evidence']}`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。",'',
            f"检查点：`{m['checkpoint']}`；SHA256：`{m['checkpoint_sha256']}`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。"]
    lines+=['','## 验证与预算','',
        '仅完整50轮且逐条件诊断通过者允许一个新配置；预约收据先于任务进程。未完成或退化者不使用较早检查点验证。模型最好解、共同在线初解回退、无预算内incumbent、超时及失败分开记录。MASKCO-base第0折仍受12上限约束，禁止新配置。',
        '', '跨study总账：CC_Compare/configs/validation_budget_global_v2.json；本轮快照和隔离回归日志在本目录。原run01、失败、旧检查点与v1/v2 Excel均保留。',
        '', '## GPU现场试验','',
        '已在独立venv以RTX5090/Torch2.9.1+cu130执行真实CUDA梯度及完整100客户训练步骤计时。首轮探测CaR发生同名utils导入冲突，失败保留，后续改为逐方法独立进程。计时仅用于资源选择，不作为新训练验收或验证结果，不宣称CPU→CUDA逐位续训。详见cuda_environment_probe.json、cuda_pilot及cuda_resource_decision.json。',
        '', '## 交付核验','',
        '独立路线重放和曲线已完成；Excel v3由独立构建器生成。视觉审阅状态须以visual_review.json为准，生成成功不等于人工视觉审阅完成。未提交或推送。']
    (LOCAL/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    event('local_report_ready',routes_replayed=d['strict_routes_replayed'],new_validation=len(d['validation']))

def verify_preserved():
    old=json.loads((ROOT/'CC_Compare/results/ten_methods_20261021/run01/DELIVERY_SHA256.json').read_text(encoding='utf-8'))['files']
    bad=[p for p,h in old.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h]
    write(LOCAL/'parent_delivery_final_verification.json',dict(checked=len(old),mismatches=bad))
    if bad:raise ValueError('Parent evidence changed: '+str(bad))
    with (LOCAL/'pipeline_logs/verify_layout_final.log').open('x',encoding='utf-8') as f:
        check=subprocess.run([sys.executable,'-B','CC_Compare/scripts/verify_layout.py'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
    if check.returncode:raise RuntimeError('Layout/frozen author-byte check failed')

def main():
    p=argparse.ArgumentParser();p.add_argument('--prepare-local',action='store_true');p.add_argument('--status',action='store_true');p.add_argument('--recover-wait',action='store_true');a=p.parse_args()
    if a.status:print(json.dumps(remote_snapshot()));return
    if a.prepare_local:localize_and_report();return
    lock=LOCAL/'completion_pipeline.started.json'
    if a.recover_wait:
        previous=json.loads(lock.read_text(encoding='utf-8'))
        import psutil
        if psutil.pid_exists(previous['pid']):raise RuntimeError('Prior completion process still exists; do not duplicate')
        history=[json.loads(x) for x in (LOCAL/'completion_pipeline.jsonl').read_text(encoding='utf-8').splitlines()]
        if any(x['stage'] not in ['wait_training','temporary_connection_failure'] for x in history):raise ValueError('Recovery only before any review/reservation/process mutation')
        lock=LOCAL/'completion_pipeline.recovered_started.json'
    write(lock,dict(pid=os.getpid(),command=[sys.executable,'-B',*sys.argv],formal_test_enabled=False,
        new_training_allowed=False,hard_wait_limit_s=8*3600))
    try:
        wait_until('training',5*3600)
        command('comparison_v2_remote.py','review50')
        command('launch_comparison_v2_validation.py',timeout=600)
        wait_until('validation',600)
        sys.path.insert(0,str(EXT/'scripts/comparison_methods_v2'))
        from budget_ledger import bootstrap
        bootstrap()
        command('finish_comparison_v2.py','start')
        wait_until('audit',4500)
        command('finish_comparison_v2.py','pull',timeout=1800)
        localize_and_report();verify_preserved()
        # Build exactly once, with the required marker directly before authoring.
        node=Path('C:/Users/mmc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe')
        marker=Path('C:/Users/mmc/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1020.11127/skills/spreadsheets/container_tools/mark_artifact_operation_started.mjs')
        for label,args in [('spreadsheet_marker',[str(node),str(marker),'--operation-kind','edit','--expected-output-count','1','--output-format','xlsx']),
                           ('spreadsheet_build',[str(node),str(LOCAL/'workbook/build.mjs')])]:
            with (LOCAL/'pipeline_logs'/(label+'.log')).open('x',encoding='utf-8') as f:
                result=subprocess.run(args,cwd=LOCAL/'workbook',stdout=f,stderr=subprocess.STDOUT,timeout=600)
            if result.returncode:raise RuntimeError(label+' failed')
        event('ARTIFACT_READY_VISUAL_REVIEW_PENDING',summary=str(LOCAL/'stage2_summary.json'),
            workbook=str(LOCAL/'workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v3.xlsx'))
        write(LOCAL/'completion_pipeline_result.json',dict(numerical_audit_complete=True,workbook_exported=True,visual_review_pending=True,formal_test_enabled=False))
    except Exception as e:
        event('STOPPED_WITH_FAILURE',error=repr(e),traceback=traceback.format_exc())
        write(LOCAL/'completion_pipeline_failure.json',dict(error=repr(e),traceback=traceback.format_exc(),evidence_preserved=True))
        raise
if __name__=='__main__':main()
