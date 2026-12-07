"""Summarize closed paired evidence without creating new numerical results."""
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean

ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))

def mechanism(folder):
    rows=[]
    for cell in read(folder/'plan.json')['cells']:
        path=folder/'recovered/outputs/cells'/cell['id']/'terminal.json.gz'
        if not path.exists():continue
        with gzip.open(path,'rt',encoding='utf-8') as f:t=json.load(f)
        for call in t.get('economic_calls',[]):
            continuation=call.get('continuation',{})
            for item in call.get('result',{}).get('records',[]):
                rows.append(dict(cell=cell['id'],geometry=cell['geometry'],seed=cell['block_seed'],arm=cell['arm'],variant=cell['variant'],
                    call=call['call'],call_status=call['status'],component=item['component'],status=item['status'],
                    requests=item.get('counts',{}).get('strict_requests' if item['component']=='native' else 'route_requests',0),gain_U=item.get('gain_U',0),
                    started_s=item.get('started_s'),finished_s=item.get('finished_s'),component_deadline_s=item.get('component_deadline_s'),
                    before_temperature=continuation.get('before_temperature'),after_temperature=continuation.get('after_temperature'),
                    reheated=continuation.get('reheated'),completed_iterations=continuation.get('completed_iterations'),
                    process_time_before_s=continuation.get('process_time_before_s'),process_time_after_s=continuation.get('process_time_after_s')))
    if rows:
        with (folder/'mechanism_calls.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['arm'],row['component']].append(row)
    return [dict(arm=k[0],component=k[1],records=len(v),zero_requests=sum(x['requests']==0 for x in v),
        mean_requests=fmean(x['requests'] for x in v),mean_gain_U=fmean(x['gain_U'] for x in v)) for k,v in sorted(grouped.items())]

def failure_details(folder):
    out=folder/'recovered/outputs';lines=[]
    f=out/'failure.json'
    if f.exists():
        d=read(f)
        lines+=['失败现场：','```json',json.dumps({k:d.get(k) for k in ('phase','current','ledger','elapsed_s','error')},ensure_ascii=False,indent=2),'```']
    else:lines+=['完整工作器失败现场：UNKNOWN。']
    receipts=out/'receipts.jsonl'
    if receipts.exists():
        totals=Counter()
        for row in receipts.read_text(encoding='utf-8').splitlines():totals.update(json.loads(row)['cost'])
        lines+=['已发生收据费用（未等同完整计账）：','```json',json.dumps(dict(totals),indent=2),'```']
    return lines

def main():
    close=read(ROOT/'campaign_close.json');totals=Counter();all_complete=True
    lines=['# 五小时自主机制迭代结果','',f"状态 **{close['status']}**；判定 **{close['decision']}**。",
        f"登记至关账{close['wall_used_s']:.3f}/18000秒；未用{close['remaining_s']:.3f}秒。",'']
    mechanism_summary={}
    for phase,label in [('screen','A机制筛查'),('dev','B新种子开发'),('confirm','C独立几何确认')]:
        folder=ROOT/'online'/phase;lines+=['## '+label,'']
        if not (folder/'summary.json').exists():
            started=(folder/'phase_start.json').exists();lines+=['NOT_COMPLETE' if started else 'NOT_RUN','']
            if started:all_complete=False;lines+=failure_details(folder)
            continue
        data=read(folder/'summary.json');lines += [f"{data['status']}；{data['decision']}；完成{data['valid']}/{data['expected']}；计账{data['accounting']}。",'']
        if data.get('selected'):lines+=['锁定变体：'+data['selected']+'。','']
        totals.update(data.get('request_totals') or {})
        delivery=read(folder/'delivery_close.json') if (folder/'delivery_close.json').exists() else {}
        lines += ['阶段墙钟：'+str(delivery.get('stage_wall_s','UNKNOWN'))+'秒。','']
        if data['status']!='COMPLETE':
            all_complete=False;lines+=failure_details(folder);continue
        lines+=['| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |','|---|---:|---:|---:|---|']
        for k,m in data['comparisons'].items():
            label=({'GAIN_REHEAT':'GAIN_REHEAT−STANDARD','REHEAT':'REHEAT−STANDARD','GAIN_MINUS_REHEAT':'GAIN_REHEAT−REHEAT'}[k]) if phase=='screen' else {'ALNS':'SELECTED−ALNS','STANDARD':'SELECTED−STANDARD','STANDARD_ALNS':'STANDARD−ALNS'}[k]
            lines.append(f"| {label} | {m['mean']['U']:+.6f} | {m['improved']}/{len(m['by_geometry'])} | {m['worst']:+.6f} | [{m['interval'][0]:+.6f}, {m['interval'][1]:+.6f}] |")
        lines+=['','逐种子宏均差：']
        for seed,values in data['by_seed'].items():lines.append('- '+seed+'：'+'；'.join(f"{k} {v['mean']['U']:+.6f} U" for k,v in values.items()))
        lines+=['','门槛：','```json',json.dumps(data['checks'],ensure_ascii=False,indent=2),'```','']
        mechanism_summary[phase]=mechanism(folder)
        lines+=['组件顺序贡献（不等同消融效应）：','', '| 臂 | 组件 | 记录数 | 零请求 | 平均请求 | 平均直接收益U |','|---|---|---:|---:|---:|---:|']
        for r in mechanism_summary[phase]:lines.append(f"| {r['arm']} | {r['component']} | {r['records']} | {r['zero_requests']} | {r['mean_requests']:.1f} | {r['mean_gain_U']:.6f} |")
        lines.append('')
    lines+=['## 费用与适用范围','',f"已完整计账阶段请求合计{sum(totals.values())}次（含缓存访问）；全作业计账完整性{'COMPLETE' if all_complete else 'NOT_COMPLETE'}。",'```json',json.dumps(dict(totals),indent=2),'```','',
        '本报告费用表仅列第二周期；总目标费用另加首周期，见GOAL_RESULTS.md。0训练、0权重加载、0前向。A无同期ALNS；B/C未运行时相对同期ALNS为NOT_RUN。先几何内平均种子再几何等权。候选只按预定门槛选择，不按单一几何调参。',
        '重热对照不分离纯ALNS重热效应与经济回写交互；本轮只能评价完整增强策略。保留几何确认独立于开发选版，正式outer-test关闭。METHOD_FINAL与论文就绪均为false。',
        '所有数值与准备计入统一18000秒，绝对截止不重置；全部原始失败和历史STOP保留。','']
    (ROOT/'mechanism_summary.json').write_text(json.dumps(mechanism_summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    master=ROOT.parent/'autonomous_5h_20261116'
    prior=read(master/'online/screen/summary.json')
    grand=Counter(prior['request_totals']);grand.update(totals)
    goal_lines=['# 五小时自主研究总汇总','',f"截止登记为2026-11-16 14:39:43 UTC；实际登记至关账{close['wall_used_s']:.3f}/18000秒。",'',
        '第一周期：66/66完成，STOP_SCREEN；RR_RESERVE−STANDARD +5.200211 U，REHEAT−STANDARD +28.893506 U，稳定性门槛未通过。第一周期B/C未运行。',
        '第二周期采用新种子与GAIN_REHEAT新机制；首周期结果保持原身份，没有数值重试或时钟重置。','',
        '两个周期已完成阶段请求总账：','```json',json.dumps(dict(grand),indent=2),'```',f"合计{sum(grand.values())}次（含缓存访问）；缺失阶段按本报告标记。",'',
        '## 第二周期报告','']+lines[1:]
    (master/'GOAL_RESULTS.md').write_text('\n'.join(goal_lines),encoding='utf-8')
    goal_status=dict(status=close['status'],decision=close['decision'],current_round=str(ROOT),closed_utc=close['closed_utc'],
        wall_used_s=close['wall_used_s'],remaining_s=close['remaining_s'],budget_reset=False,report='GOAL_RESULTS.md',
        stable_gain_confirmed=close['decision']=='CONFIRMATION_SUPPORTED')
    (master/'goal_status.json').write_text(json.dumps(goal_status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

    (ROOT/'LIVE_STATUS.md').write_text(f"# 当前状态\n\n{close['status']} / {close['decision']}；{close['closed_utc']}。\n\n详见RESULTS.md。\n",encoding='utf-8')

if __name__=='__main__':main()
