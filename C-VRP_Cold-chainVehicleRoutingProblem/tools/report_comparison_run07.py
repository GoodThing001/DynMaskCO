"""Summarize the finite CaDA acceptance and saved-log RouteFinder analysis."""
import collections
import json
from pathlib import Path
import shlex
import statistics as st

ROOT=Path(__file__).resolve().parents[2]
LOCAL=ROOT/'CC_Compare/results/ten_methods_20261021/run07_cada_acceptance_rf_analysis'


def main():
    data=json.loads((LOCAL/'summary.json').read_text(encoding='utf-8'))
    method=data['methods'][0];records=method['records'];cps=method['checkpoints']
    cp=max(cps,key=lambda r:r['cursor']) if cps else None
    def read(name):
        p=LOCAL/'remote/outputs/CaDA/acceptance'/name
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
    complete=read('complete.json');review=read('train_acceptance_review.json');proof=read('next_update_resume.json');resource=read('resource_accounting.json')
    cursor=cp['cursor'] if cp else 1
    passed=cursor==456 and complete and complete.get('cursor')==456 and review and review.get('passed') and proof and proof.get('passed')
    state='两轮六条件验收通过，仅train' if passed else '两轮完成，六条件验收未通过' if cursor==456 else '两轮验收未完成' if method['launch'] else '资源准入到期，未启动'
    history=LOCAL/'remote/outputs/CaDA/acceptance/training.jsonl';rows=[]
    if history.exists():rows=[json.loads(line) for line in history.read_text(encoding='utf-8').splitlines()]
    groups=collections.defaultdict(list)
    for row in rows:
        c=row['case']['condition'];groups[(row['epoch'],c['profile'],c['minimum_quality'])].append(row)
    cells=[]
    for (epoch,profile,q),rs in sorted(groups.items()):
        ds=[r['diagnostic'] for r in rs]
        cells.append(dict(epoch=epoch,profile=profile,quality=q,tasks=len(rs),active=sum(d['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for d in ds),gradient_mean=st.fmean(d['policy_grad_norm_before_clipping_and_weight_decay'] for d in ds),native_active={g:sum(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0)>1e-10 for d in ds) for g in ['encoder_or_gnn','decoder','prompt']},native_gradient_mean={g:st.fmean(d['gradient_groups'].get(g,{}).get('norm_before_weight_decay',0) for d in ds) for g in ['encoder_or_gnn','decoder','prompt']},advantage=st.fmean(d['advantage_abs_mean'] for d in ds),zero_advantage=sum(d['advantage_abs_mean']<=1e-10 for d in ds)/len(ds),entropy_all_active=st.fmean(d['mean_entropy'] for d in ds),canonical_diversity=st.fmean(len({tuple(sorted(tuple(route) for route in sol)) for sol in r['routes']}) for r in rs),profit_U=st.fmean(s['net_benefit_U'] for r in rs for s in r['scores'])))
    panels=sorted(data['train_panels'],key=lambda x:x['cursor'])
    payload=dict(state=state,passed=bool(passed),cursor=cursor,new_updates=cursor-1,elapsed_s=resource['elapsed_s'] if resource else None,checkpoint=cp,proof=proof,conditions=cells,panels=panels,validation=0,replays=data['new_route_replays'],command=method['launch']['command'] if method['launch'] else None)
    (LOCAL/'delivery_data.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# CaDA两轮验收与RouteFinder收益分析','',f"CaDA：{state}。真实保存cursor {cursor}/456，本轮新增{cursor-1}次正式更新。RouteFinder本轮训练、推理和验证均为0。所有历史与Excel v5保留。",'', '## CaDA实际运行','']
    if method['launch']:
        identity=records.get('identity.json',{})
        recipe=identity.get('recipe',{})
        lines += [f"资源：172.18.138.236服务器CPU{method['launch']['cpu']}单核，独立CaDA环境及tmux compare_run07_cada；准入等待约13分05秒，总运行耗时{resource['elapsed_s']:.3f}秒，上限7200秒。",'作者commit：`b9868e1e09b3a1a3754960d830e801e51c7cb38d`；优化器配方：'+json.dumps(recipe,ensure_ascii=False)+'。','', '```text',shlex.join(method['launch']['command']),'```','']
    else:
        plan=json.loads((LOCAL/'queue_plan.json').read_text(encoding='utf-8'))
        lines += ['从2026-10-23T01:46:29Z等待至02:16:29Z，30分钟内未获得满足原准入规则的空闲物理核。数值任务没有启动，原interrupt_step1.pt仍为唯一正式验收检查点；本轮新恢复核验和六条件结果均未执行，不是新算法失败。','', '待执行命令（Linux服务器；CPU填写现场已准入核，DEADLINE为取得核后两小时UTC时刻）：','', '```bash','CPU=<现场准入核>','DEADLINE=$(date -u -d "+2 hours" +%Y-%m-%dT%H:%M:%S+00:00)', 'export CUDA_VISIBLE_DEVICES="" JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1', 'timeout --signal=INT --kill-after=20s 7180s taskset -c "$CPU" '+shlex.join(plan['command']).replace("'{cpu}'",'"$CPU"').replace("'{deadline}'",'"$DEADLINE"'),'```','', '该命令未执行；需在原环境的独立tmux内使用，并保留单次启动约束。']
    if cp:
        local_cp=LOCAL/'remote/outputs/CaDA/acceptance'/Path(cp['path']).name
        lines += ['', '检查点：`'+str(local_cp)+'`；SHA `'+cp['sha256']+'`。']
    lines += ['', '配方沿用legal_center、原网络/AdamW/学习率、四起点、六条件和原任务顺序。恢复使用r2优化器深拷贝；仅通过真实下一步一致性及探测后父状态恢复后才推进正式cursor。探测不计更新数。作者源码只读；合法logits中心化属于既有扩展适配偏离。','']
    if proof:lines += ['真实恢复结果：'+json.dumps(proof,ensure_ascii=False),'']
    if cursor==456 and rows:
        active1=sum(r['epoch']==1 and r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10 for r in rows)
        last_active=max((r['update'] for r in rows if r['diagnostic']['policy_grad_norm_before_clipping_and_weight_decay']>1e-10),default=0)
        lines += [f'第一轮非零策略梯度{active1}/228；最后活跃更新为cursor{last_active}。第二轮六条件全部零优势、零策略梯度，每个方案100辆单客户车，四起点规范化有向方案仅1种。此处是新出现的返仓策略/奖励同值退化，不能沿用原先非零优势下的tanh导数全零解释，也不能把含返仓前客户选择的全活跃态熵当作有效返仓条件熵。','']
    lines += ['## 两轮六条件','', '|轮次|动力学|品质|任务|非零梯度|encoder/decoder/prompt活跃|优势绝对均值|全活跃态熵|有向方案差异数|采样净效益 U|','|---|---|---|---|---|---|---|---|---|---|']
    for r in cells:lines.append(f"|{r['epoch']}|{r['profile']}|{r['quality']:.0%}|{r['tasks']}|{r['active']}|{r['native_active']}|{r['advantage']:.6f}|{r['entropy_all_active']:.6f}|{r['canonical_diversity']:.3f}|{r['profit_U']:.2f}|")
    if not cells:lines += ['', '未产生本轮正式更新，不能填为通过或用历史pilot替代。']
    lines += ['', '原门槛保持：两个完整228任务轮次，228项各两次；末轮每条件38例、非零策略梯度至少2批、零优势比例不超过90%，存在的encoder/decoder/prompt组均须活跃；真实恢复一致性通过。各原生组梯度均值和两轮逐项结果见delivery_data.json与Excel v6。', '', '## 固定r101六条件train面板','', '|时点|cursor|动力学|品质|模型采样均值 U|共同初解 U|采样减初解 U|合法返仓多选择熵|方案差异数|','|---|---|---|---|---|---|---|---|---|']
    for p in panels:lines.append(f"|{p['panel']}|{p['cursor']}|{p['item']['condition']['profile']}|{p['item']['condition']['minimum_quality']:.0%}|{p['sampled_U']:.2f}|{p['initial_U']:.2f}|{p['sampled_minus_initial_U']:.2f}|{p['conditional_entropy']:.9f}|{p['canonical_distinct']}|")
    if panels:
        before=[p for p in panels if p['cursor']==1];after=[p for p in panels if p['cursor']==456]
        if len(before)==len(after)==6:
            lines += ['', f"固定六条件采样均值：{st.fmean(p['sampled_U'] for p in before):.2f} U至{st.fmean(p['sampled_U'] for p in after):.2f} U，变化{st.fmean(p['sampled_U'] for p in after)-st.fmean(p['sampled_U'] for p in before):.2f} U；末点相对共同初解{st.fmean(p['sampled_minus_initial_U'] for p in after):.2f} U。此处仅模型解，没有以共同初解回退替换。"]
    if not panels:lines += ['', '未运行固定检查点诊断，无新增收益、条件熵或方案差异数据。']
    lines += ['', f"新增CaDA完整方案独立严格重放{data['new_route_replays']}份。原已审计step1、run06路线和RF旧路线均未重复重放。",'', '## RouteFinder结论与建议','', '第5至10轮采样净效益下降2424.89 U：更少返仓、路线更长导致品质折损增加6554.95 U，超过距离和制冷节省4130.06 U。r101动作间输出跨度17.13增至48.53、原生输出未截断，更支持输出尺度扩大伴随返仓策略摆动。现有日志未隔离唯一上游原因，不能声称因果修复已验证；固定检查点面板也不能替代在线轮均值。', '最小建议：只对合法输出logits中心化并做RMS归一化；保留其余配方。下一轮建议从真实cursor4685接续559任务至cursor5244，完成第22/23两个完整轮次的独立诊断，不原样扩至50轮。详见RF_ANALYSIS.md与rf_next_plan.json；本轮未实施RF修改或运行。','', '## 基准与限制','', 'ALNS、VNS、AM、POMO、DeepACO、CaR原开发基准保留，本轮不重跑。CaDA两轮即使通过也仅是train验收；RF未完成50轮且没有新验证。OR-Tools/PyVRP距离代理不作为同净效益目标基准。正式测试关闭，validation预算无新增，未提交或推送。','']
    (LOCAL/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(dict(state=state,cursor=cursor,passed=bool(passed),replays=data['new_route_replays']),ensure_ascii=False))


if __name__=='__main__':main()
