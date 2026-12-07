"""Report actual run06 checkpoint, train gates, and new development validation."""
import json
from pathlib import Path
import statistics
from comparison_run06_remote import LOCAL
from static_rrp_remote import ROOT


def main():
    data=json.loads((LOCAL/'summary.json').read_text(encoding='utf-8'))
    pins=json.loads((ROOT/'CC_Compare/configs/SOURCE_PINS.json').read_text(encoding='utf-8'))
    lines=['# RouteFinder续训与CaDA梯度修复结果','',
        f"本轮新增完整路线严格重放{data['new_route_replays']}份。历史结果、负结果和Excel v4保留；正式测试关闭。",'']
    for method in data['methods']:
        name=method['method'];r=method['records'];cps=method['checkpoints']
        latest=max(cps,key=lambda x:(x['cursor'],Path(x['path']).name=='epoch50.pt')) if cps else None
        launch=method['launch'];notstarted=method['not_started']
        lines.extend(['## '+name,''])
        pin=next(p for p in pins if p['method']==name)
        lines.extend([f"作者源版本：{pin.get('upstream_repo')}，commit `{pin.get('commit')}`。",''])
        if notstarted:
            lines.extend(['资源准入时限内没有空闲物理核，本轮未启动数值任务。父检查点和原失败保持原状态。',
                '准入记录：'+json.dumps(notstarted,ensure_ascii=False),'']);continue
        lines.extend([f"实际CPU：{launch['cpu'] if launch else '无'}；分支退出码：{method['exit']}。",
            f"最新保存cursor：{latest['cursor'] if latest else '无新检查点'}；检查点：{latest['path'] if latest else '无'}。",
            f"检查点SHA：{latest['sha256'] if latest else '无'}。",''])
        if launch:lines.extend(['真实命令：','','```text',' '.join(launch['command']),'```',''])
        if name=='RouteFinder':
            gate=r.get('training50_review.json',{});proof=r.get('next_update_resume.json',{})
            lines.extend([f"从修复分支真实epoch2/cursor456接续；下一步恢复：{proof.get('passed','未执行')}；50轮六条件门槛：{gate.get('passed','未完成')}。",
                '配方保持encoding_unit_rms、原生网络、Adam和原任务顺序；作者原码只读。该适配版在编码出口增加单位RMS操作，不能称为作者原配方。',''])
        else:
            cause=r.get('chain_cause.json',{});selected=r.get('selected_recipe.json',{}).get('selected');gate=r.get('acceptance/train_acceptance_review.json',{})
            lines.extend(['梯度链实际证据：','','```json',json.dumps(cause,ensure_ascii=False,indent=2),'```','',
                f"选定修复：{selected['recipe'] if selected else '无合格配方'}；两轮六条件验收：{gate.get('passed','未完成')}；下一步恢复：{r.get('acceptance/next_update_resume.json',{}).get('passed','未执行')}。",
                '从原失败epoch2同时恢复模型、AdamW状态和RNG进行暖启动；修复验收重新计456任务，pilot与定位更新丢弃。legal_center在原生tanh前减合法动作均值；legal_center_rms另外除合法动作RMS。仅实际选中者计修复配方；网络、学习率、强制首动作排除和业务目标不变。仅train，不长训、不验证。',''])
        if 'resource_accounting.json' in r:lines.extend(['耗时：'+json.dumps(r['resource_accounting.json'],ensure_ascii=False),''])
        for failure in ['failure.json','timeout.json','degeneration_stop.json']:
            if failure in r:lines.extend([failure+'：'+json.dumps(r[failure],ensure_ascii=False),''])
    lines.extend(['## 六条件验收','','|方法|分支|末轮|动力学|品质|任务|非零策略梯度|零优势比例|原生组非零任务|','|---|---|---|---|---|---|---|---|---|'])
    for m in ['RouteFinder','CaDA']:
        rs=[r for r in data['condition_rows'] if r['method']==m and r['branch'] in ['.','acceptance']]
        last=max((r['epoch'] for r in rs),default=None)
        for r in rs:
            if r['epoch']==last:lines.append(f"|{m}|{r['branch']}|{r['epoch']}|{r['profile']}|{r['quality']}|{r['tasks']}|{r['nonzero_gradients']}|{r['zero_advantage_fraction']:.6f}|{r['native_active']}|")
    lines.extend(['','## 固定r101六条件train面板','','|方法|时点|cursor|greedy均值 U|采样均值 U|共同初解 U|多选择且合法返仓熵|平均方案差异数|面板策略梯度均值|','|---|---|---|---|---|---|---|---|---|'])
    groups={}
    for r in data['train_panels']:groups.setdefault((r['method'],r['panel'],r['cursor']),[]).append(r)
    for (m,p,cursor),rs in groups.items():
        means=[statistics.fmean(r[k] for r in rs) for k in ['greedy_U','sampled_U','initial_U','conditional_entropy','canonical_distinct','policy_gradient']]
        lines.append('|'+f'{m}|{p}|{cursor}|'+ '|'.join(f'{v:.6f}' for v in means)+'|')
    lines.extend(['','|方法|时点|greedy相对本轮起点变化 U|采样均值相对本轮起点变化 U|','|---|---|---|---|'])
    for (m,p,cursor),rs in groups.items():
        before=next((v for (mm,pp,cc),v in groups.items() if mm==m and pp=='train_panel_before'),None)
        if before is not None and p!='train_panel_before':
            g=statistics.fmean(r['greedy_U'] for r in rs)-statistics.fmean(r['greedy_U'] for r in before)
            s=statistics.fmean(r['sampled_U'] for r in rs)-statistics.fmean(r['sampled_U'] for r in before)
            lines.append(f'|{m}|{p}|{g:.2f}|{s:.2f}|')
    lines.extend(['','## 新增RouteFinder开发验证','','|实例|1秒 U|10秒 U|60秒/采用 U|模型最好 U|共同初解 U|最终来源|可行|实测秒|失败|','|---|---|---|---|---|---|---|---|---|---|'])
    def fmt(x):return '缺失' if x is None else f'{x:.2f}'
    for r in data['validation']:
        times=[r['anytime'].get(t,{}).get('incumbent') for t in ['1','10','60']]
        lines.append('|'+r['case']+'|'+'|'.join(fmt(t['score']['net_benefit_U']) if t else '无预算内解' for t in times)+'|'+
            '|'.join([fmt(r['model_U']),fmt(r['initial_U']),r['origin'],str(r['feasible']),f"{r['elapsed_s']:.3f}",str(r['failure'])])+'|')
    if not data['validation']:lines.extend(['','本轮没有新的开发验证结果。'])
    if (LOCAL/'validation_failure.json').exists():lines.extend(['','验证收尾异常：'+(LOCAL/'validation_failure.json').read_text(encoding='utf-8')])
    lines.extend(['','## 开发基准与限制','',
        'AttentionModel、POMO、DeepACO、CaR的既有50轮检查点和四例同单核60秒开发验证继续有效，本轮未重复运行。ALNS、VNS沿用已有全目标开发基准；OR-Tools与PyVRP仍是距离代理无效结果，不能列为同净效益目标基准。RouteFinder只有本轮50轮验收通过且四例验证完整时才增加为同口径开发基准；CaDA即使本轮两轮验收通过，也仍只是train修复验收。',
        '50轮、策略梯度或可行性均不等于收敛；固定train面板与开发验证分开。当前结果不构成Ours优劣结论。正式测试关闭，未提交或推送。',''])
    with (LOCAL/'RESULTS.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines))


if __name__=='__main__':main()
