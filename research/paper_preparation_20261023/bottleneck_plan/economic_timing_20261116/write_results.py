"""Summarize completed receipts without evaluating any routes."""
from collections import Counter
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def brief(metric):
    return (f"{metric['mean']['U']:+.6f} U，{metric['improved']}/{len(metric['by_geometry'])}几何改善，"
            f"最差{metric['worst']:+.6f} U，描述95%区间[{metric['interval'][0]:+.6f},{metric['interval'][1]:+.6f}]")


def main():
    close=read(ROOT/'campaign_close.json')
    stages={}
    requests=Counter()
    for name,relative in [('A','screen/probe'),('B','online/dev'),('C','online/confirm')]:
        folder=ROOT/relative
        path=folder/'summary.json'
        if not path.exists():
            stages[name]={'status':'NOT_COMPLETE' if (folder/'phase_start.json').exists() else 'NOT_RUN'}
        else:
            result=read(path)
            stages[name]=result
            requests.update(result.get('request_totals') or {})
    qualification='已核实至少' if close.get('completed_count_is_lower_bound') else '完成'
    lines=['# 经济组件与调用时机实验结果','',
           f"执行状态 **{close['status']}**，判定 **{close['decision']}**。{qualification}单元{close['completed']}/356，实际经过{close['wall_used_s']:.3f}/18000秒。",'',
           '## A：同起点组件和分段回放','']
    a=stages['A']
    if a['status']=='COMPLETE':
        lines += [f"完成{a['valid']}/{a['expected']}；注册选版 **{a['selected']}**。",'',
                  '分段差包含重新调用的搜索状态变化，不解释为纯时间碎片效应。','',
                  '| 对照 | 结果 |','|---|---|']
        for key,label in [('core_split_minus_full_split','CORE_SPLIT−FULL_SPLIT'),
                          ('core_minus_full_continuous','CORE−FULL'),
                          ('full_split_minus_continuous','FULL_SPLIT−FULL'),
                          ('core_split_minus_continuous','CORE_SPLIT−CORE')]:
            lines.append(f"|{label}|{brief(a['comparisons'][key])}|")
        interaction=a['comparisons']['core_split_minus_full_split']['mean']['U']-a['comparisons']['core_minus_full_continuous']['mean']['U']
        lines += ['',f'组件与分段策略的均值交互为{interaction:+.6f} U。','']
    else:
        lines += [a['status'],'']
    for name,title in [('B','在线开发'),('C','独立几何确认')]:
        data=stages[name]
        lines += [f'## {name}：{title}','']
        if data['status']!='COMPLETE':
            lines += [data['status'],'']; continue
        lines += [f"完成{data['valid']}/{data['expected']}；{data['decision']}。",'',
                  '| 对照 | 结果 |','|---|---|']
        for key,label in [('ALNS','INTERLEAVED−ALNS'),('LATE','INTERLEAVED−LATE'),('LATE_ALNS','LATE−ALNS')]:
            lines.append(f"|{label}|{brief(data['comparisons'][key])}|")
        lines += ['','| 几何 | INTERLEAVED−ALNS U | INTERLEAVED−LATE U |','|---|---:|---:|']
        for geo,row in data['comparisons']['ALNS']['by_geometry'].items():
            lines.append(f"|{geo}|{row['U']:+.6f}|{data['comparisons']['LATE']['by_geometry'][geo]['U']:+.6f}|")
        lines += ['','逐种子：']
        for seed,metrics in data['by_seed'].items():
            lines.append(f"- {seed}：INTERLEAVED−ALNS {metrics['ALNS']['mean']['U']:+.6f} U；INTERLEAVED−LATE {metrics['LATE']['mean']['U']:+.6f} U。")
        lines += ['','门槛：`'+json.dumps(data['checks'],ensure_ascii=False)+'`','']
    lines += ['## 费用与证据范围','',
              '0训练、0权重加载、0前向。各阶段请求包含缓存访问，不能与底层实际计算量混称。未完整回收阶段费用为UNKNOWN；以下只汇总已有阶段收据。',
              '```json',json.dumps(dict(requests),ensure_ascii=False,indent=2),'```','',
              '已见开发和保留几何分别报告，不合并估计。只有通过注册开发门槛才运行确认；未运行不计作零收益。正式outer-test、METHOD_FINAL、提交与推送未开启。',
              '调用窗口为固定墙钟上界，实际调用在安全迭代边界触发，未使用时间回到ALNS。结果衡量完整调度策略净效应；候选尚不构成MASKCO学习骨干贡献或发表保证。','']
    if (ROOT/'收尾核查.json').exists():
        analysis=read(ROOT/'收尾核查.json')
        lines += ['## 机制结论与收尾','',
                  '保留FULL组件。穿插调用的直接经济增益增加，但终点表现未超过末段调用，'
                  '几何覆盖和逐种子稳定性未通过。下一步机制假设是区分经济改善保存与ALNS搜索状态回写。',
                  '详细门槛、n115/n125、调用次数与收益分解见[B阶段结果](B阶段结果.md)及'
                  '[调用时机诊断](online/dev/调用时机诊断.md)。','',
                  f"登记至实验关账{close['wall_used_s']:.3f}秒；含分析收尾至"
                  f"{analysis['closed_utc']}累计{analysis['total_elapsed_including_analysis_s']:.3f}/18000秒。"
                  'A/B工作器均已退出，C未启动。本轮已停止，不追加实验。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf8')
    (ROOT/'campaign_snapshot.json').write_text(json.dumps(dict(stages=stages,request_totals=dict(requests)),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (ROOT/'LIVE_STATUS.md').write_text(
        '# 当前状态\n\n'+f"执行状态{close['status']}，判定{close['decision']}，关账UTC {close['closed_utc']}。\n\n"
        +f"已核实完成{close['completed']}单元；A/B/C状态为{json.dumps(close['stage_status'],ensure_ascii=False)}。\n\n"
        +'已关闭本轮自动推进。完整性、缺失费用及科研判定见RESULTS.md和campaign_close.json；不得据未使用额度追加、重启或改变门槛。\n',encoding='utf8')


if __name__=='__main__':
    main()
