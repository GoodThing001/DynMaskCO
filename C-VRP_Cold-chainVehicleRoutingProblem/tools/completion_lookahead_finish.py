"""Publish the incomplete campaign's evidence and exact missing matrix."""
import csv
import datetime as dt
import json
from pathlib import Path
import completion_lookahead_resume as transport

OUT=transport.ORIGINAL;NEW=transport.LOCAL
read=transport.read;save=transport.save
summary=read(OUT/'summary.json');plan=read(NEW/'execution.json')
valid={}
with (OUT/'all_units.csv').open(encoding='utf-8-sig',newline='') as f:
    for row in csv.DictReader(f):valid[row['id']]=row
matrix=[]
for version in ('R1','R2'):
    for cell in plan['locked_matrices'][version]:
        row=dict(panel=version+'_development',id=cell['id'],case=cell['case'],seed=cell['seed'],arm=cell['arm'],version=version,
            status='VALID_60S_UNIT_ONLINE_AUDIT' if cell['id'] in valid else 'FAILED_REQUEST_GUARD' if cell['id']=='R1_dev_r101_4300_ALNS' else 'NOT_STARTED',
            net_benefit_U=valid.get(cell['id'],{}).get('net_benefit_U'),
            inherited_from='attempt01' if cell['id'] in valid else None)
        matrix.append(row)
for cell in plan['locked_matrices']['final_R1']:
    matrix.append(dict(panel='final_unselected',id=None,case=cell['case'],seed=cell['seed'],arm=cell['arm'],version=None,
        status='NOT_STARTED_NO_VERSION_SELECTED',net_benefit_U=None,inherited_from=None))
with (OUT/'matrix_status_132.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(matrix[0]));w.writeheader();w.writerows(matrix)
summary['primary_result']=dict(status='NOT_COMPLETE',R_minus_B_U=None,R_minus_Q_U=None,R_minus_ALNS_U=None,
    positive_cases=None,worst_case_U=None,version_selected=None)
summary['deviations']=[
    'The unit guard counted strict requests plus independent recomputations against8m; strict-only quantity in failed child was not persisted.',
    'Failed ALNS child did not persist history/counter pools before its closing exception; global pool split cannot be certified.']
summary['engineering_repairs']=dict(allowed=2,used=1,second_repair_not_used_for_quota_expansion=True,
    description='Explicit inherited task-scope file in ALNS subprocess; no numerical kernel changes')
summary['costs']=dict(worker_attempt01_s=read(OUT/'remote/outputs/completion.json')['worker_elapsed_s'],
    worker_attempt02_s=read(NEW/'remote/outputs/completion.json')['worker_elapsed_s'],
    cumulative_loading_JIT_and_integration_s=summary['completion']['ledger']['load_seconds'],
    resource_wait_s=summary['completion']['ledger']['resource_wait_seconds'],
    source_tests_s=.371,child_scope_test_s=.114,forwards=13102,real_correctness_rebuilds=8,
    failed_child_phase_envelope_s=33.01539713307284-4.327321188990027,
    end_to_end_s=None,independent_post_s=None)
gpu_bound=0
for base in (OUT/'remote',NEW/'remote'):
    start=dt.datetime.fromisoformat((base/'started_utc.txt').read_text().strip().replace('Z','+00:00'))
    end=dt.datetime.fromisoformat((base/'finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    gpu_bound+=(end-start).total_seconds()+1
summary['costs']['GPU_allocated_upper_bound_s']=gpu_bound
c=transport.study.shared.connect()
try:
    code="import json,subprocess,importlib.metadata as m; sessions=['completion_lookahead_20261027','completion_lookahead_20261027_attempt02'];print(json.dumps(dict(sessions={s:subprocess.run(['tmux','has-session','-t',s],capture_output=True).returncode==0 for s in sessions},versions={n:m.version(n) for n in ('numpy','jax','jaxlib','flax','optax','psutil')},purpose='read-only final environment/session check')))"
    remote=json.loads(transport.study.shared.execute(c,code));save(OUT/'final_environment_sessions.json',remote)
finally:c.close()
summary['environment_and_sessions']=remote
state=read(OUT/'campaign_state.json');now=dt.datetime.now(dt.timezone.utc)
summary['costs']['end_to_end_s']=(now-dt.datetime.fromisoformat(state['start_utc'])).total_seconds()
save(OUT/'summary.json',summary)
save(OUT/'tests.json',dict(new_tests=12,new_tests_passed=12,source_test_seconds=.371,
    repair_regression_tests=1,repair_regression_passed=1,repair_test_seconds=.114,
    inherited_unaffected_tests_repeated=0,real_integration_contexts=4,real_rebuilds=8,extra_rebuilds_after_repair=0,
    actual_policy_child_used=True,instances_read_in_datafree_tests=0,GPU_in_datafree_tests=False))
save(OUT/'engineering_repairs.json',dict(used=1,allowed=2,first_failure='ALNS child missing task scope',
    repair='STATIC_PROFIT_SCOPE_FILE passed explicitly',proof=read(NEW/'semantic_reuse_proof.json'),
    second_stop='ALNS per-unit combined request guard reached; no retry or expansion'))
partial='\n'.join(['# attempt01：NOT_COMPLETE','',
    '3个神经单元完成；首个ALNS子进程在真实实例读取前因缺少scope策略被拒。8次零分支接入通过。原件在remote/，错误及原退出码保持；第1次授权工程修复在attempt02继承三个成功单元，未重跑。',
    '', '原worker墙钟184.993605秒，13101次MASKCO前向；ALNS本次真实数据/搜索/路线请求为0。'])
(OUT/'attempt01_failure.md').write_text(partial+'\n',encoding='utf-8')
(NEW/'RESULTS.md').write_text('# attempt02：NOT_COMPLETE\n\n继承attempt01三个同语义成功单元及8次接入记录。修复子进程scope传递后，首个ALNS单元进入搜索并触发800万合计请求保护，失败分账/history未落盘；未完成有效60秒结果，后续停止。\n\n[整批报告](../RESULTS.md)。原件在remote/，未覆盖attempt01。\n',encoding='utf-8')
report=(OUT/'RESULTS.md').read_text(encoding='utf-8')
report+=f'\n## 最终回收记录\n\n两次作业GPU分配时段的保守上界合计{gpu_bound:.0f}秒（含秒级端点取整余量，并非GPU内核运行时间）。端到端交付实耗{summary["costs"]["end_to_end_s"]:.1f}秒。两个自有tmux会话均已结束：{json.dumps(remote["sessions"])}。\n\n'
report+='matrix_status_132.csv逐项列出132个目标槽位：3项有效、1项失败、128项未启动，缺失金额为空；最终36项因未选版而无实际单元ID。tests.json与engineering_repairs.json保存检查和定点修复身份。依赖版本及会话只读确认见final_environment_sessions.json。\n'
(OUT/'RESULTS.md').write_text(report,encoding='utf-8')
state.update(status='NOT_COMPLETE',decision='NOT_COMPLETE',search_complete=3,selected=None,engineering_repairs_used=1,
    delivery_ready=True,current_attempt=str(NEW),end_to_end_delivery_s=summary['costs']['end_to_end_s'],
    training=0,fits=0,new_labels=0,maskco_forwards=13102,monitor='PAUSED')
save(OUT/'campaign_state.json',state)
project=transport.study.E/'项目当前状态.md';old=project.read_text(encoding='utf-8')
entry='> **完成收益前瞻修复campaign：NOT_COMPLETE，已停止。** 12项无数据检查及四上下文8次零分支真实重建通过；attempt01完成r101/4300的B/Q/R三单元后，ALNS子进程因scope传递失败。第1次定点修复后attempt02继承三单元，ALNS真实搜索触发800万合计请求保护，失败分账/history未保存；全局分池审计未完成。R1为3/48，R2为0/48，最终0/36，未选版、无收益判定，未扩大额度或再试。两批各30件回收SHA及各97件载荷身份通过。METHOD_FINAL、12终点、16/5/4/4及旧STOP保持；训练/拟合/新监督/validation新增0，监控PAUSED，无提交推送。[报告](results/static_delivery/completion_lookahead_campaign_20261027/RESULTS.md)。\n\n'
if entry not in old:project.write_text(entry+old,encoding='utf-8')
print(json.dumps(dict(status='NOT_COMPLETE',complete=3,target=132,used_repairs=1,sessions=remote['sessions'],end_to_end_s=summary['costs']['end_to_end_s'])))
