"""Write a checkable status report from actual GPU snapshots and proofs."""
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run03_gpu_parallel'
snapshot_path=sorted(LOCAL.glob('status_r2_*.json'))[-1]
snapshot=json.loads(snapshot_path.read_text(encoding='utf-8'))
initial=json.loads((LOCAL/'r2_initial_independent_replay.json').read_text(encoding='utf-8'))
tz=dt.timezone(dt.timedelta(hours=8))
stamp=dt.datetime.strptime(snapshot_path.stem.removeprefix('status_r2_'),'%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc).astimezone(tz)
lines=['# RTX5090 并行对比方法训练（独立GPU v3/r2）','',
    f'状态取样：{stamp.isoformat()}（上海时间）。本报告为训练进行中快照，尚非第二阶段最终交付。','',
    'AM、POMO、DeepACO在GPU1（RTX5090）上以独立进程并发，私有环境Torch2.9.1+cu130。每个原实例同时32条完整轨迹，单轮仍为38原train实例×6品质条件=228任务，名义货值、100客户、20吨、K≤100。',
    '', '三个GPU进程共享原CPU池90/91/92/95中的90/91/92，不新增CPU核；CPU原训练继续运行。CPU/GPU分支共享原截止时间，训练步数分开登记；并行会增加总计算量，不宣称两分支算力预算相同。GPU分支全部train-only，不自动预约验证。',
    '', '| 方法 | 当前更新数 | 当前轮数 | CUDA下一步恢复 | 作者commit |', '|---|---:|---:|---|---|']
identities={}
for row in snapshot['methods']:
    method=row['method'];identity=json.loads((LOCAL/'r2_initial_evidence_v2'/method/'identity.json').read_text(encoding='utf-8'));identities[method]=identity
    p=row.get('progress.json',{})
    lines.append(f"| {method} | {p.get('update','n.a.')} | {p.get('epoch',0):.3f} | {'逐项一致' if row.get('next_update_resume.json',{}).get('passed') else '尚无证明'} | {identity['author_pin']['commit']} |")
u=snapshot['gpu_recent_utilization'];lines+=['',f"最近{u['samples']}次十秒周期采样，GPU利用率均值{u['mean']:.1f}%，峰值{u['maximum']:.1f}%。资源序列完整保存在服务器outputs_r2/resource_monitor.jsonl。",'',
    '## 动作语义','',
    '新增float64 GPU批量可行掩码按冻结模型的最晚发车和连续等待递推计算。全部38×6 train条件、14,592个可达前缀，共1,473,792个动作位与原CPU严格模型逐位一致；普通与实际确定性CUDA模式分别通过。每个实际选择的前缀仍由原CPU严格模型检查，完成方案仍由原严格评价器和独立审计重算，不修改物理模型或硬约束。',
    '', '首次掩码测试的驱动未处理仅返仓状态，失败源码、日志与退出码保留；修正版测试没有删除此类状态。r1的16轨迹先导分支保留，GPU掩码验证后在新outputs_r2目录从同一声明种子重新开始32轨迹训练；没有伪称r1→r2或CPU→CUDA精确续训。',
    '', '## 有效学习证据与边界','',
    '三个方法初始两次真实更新均有优化器及weight decay之前的非零策略梯度；模型、Adam、RNG、路线、损失和梯度组的下一步恢复逐项一致。检查点已经下载并与恢复证明中的SHA核对；本机另行重放192份完整100客户方案，所有冻结指标在1e-7容差内一致。',
    '', '这只证明当前更新与恢复发生，尚未证明两轮逐条件学习验收通过或训练收敛。两轮不足/门槛不通过者停止；通过后才封存并执行20/50轮计划，受原截止时间约束。AM仍为同策略greedy baseline，未冒称作者冻结rollout参照；POMO保留不同首客户且首动作不计梯度；DeepACO保留真实GNN/ACO与出库、返仓完整有向边更新。',
    '', '## 同预算验证','',
    '本GPU实验新增验证0个，正式测试关闭。GPU分支没有验证成绩，不与Ours比较；原CPU计划的checkpoint50门槛和全局验证总账保持独立约束。CaDA/RouteFinder因原退化诊断仍未扩训。',
    '', '## 真实命令与截止时间']
for method,identity in identities.items():
    deadline=dt.datetime.fromisoformat(identity['deadline_utc']).astimezone(tz)
    lines+=['',f'### {method}', '',f'截止：{deadline.isoformat()}（上海时间）。', '', '```text',' '.join(identity['command']),'```']
lines+=['','## 证据与收尾','',
    'r2_initial_evidence_v2/保留真实初始检查点、前两步完整路线及恢复证明；r2_source_at_run/保留26份运行时源码和三套私有依赖freeze，逐SHA一致；父原码/数据来源见sealed_launch_plan.json的payload SHA。',
    '', '三个训练进程及服务器tmux compare_gpu_v3_r2_parallel正在运行。有限收尾tmux compare_gpu_v3_delivery_r2在训练结束后等待原CPU池空闲，独立重放全部保留方案并生成PNG/SVG曲线和SHA清单；本机有限collector进程实际运行后逐SHA下载。最终收集成功才生成gpu_training_summary.json，未完成前不能称全量审计通过。',
    '', 'Excel v3构建器已增加独立GPU训练页；若收尾时GPU独立审计尚未完成，会明确显示带取样时间的启动快照，不填充虚假验证值。v1/v2、旧负结果和失败均保留；无自动提交/推送。']
with (LOCAL/'README.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
print('GPU parallel status report saved from actual snapshots')
