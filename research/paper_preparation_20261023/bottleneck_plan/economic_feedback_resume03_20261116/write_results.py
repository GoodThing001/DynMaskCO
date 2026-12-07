"""Report registered mechanism and online outcomes from recovered receipts."""
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def brief(value):
    return (f"{value['mean']['U']:+.6f} U；{value['improved']}/{len(value['by_geometry'])}几何改善；"
            f"最差{value['worst']:+.6f} U；描述95%区间"
            f"[{value['interval'][0]:+.6f}, {value['interval'][1]:+.6f}]")


def main():
    close = read(ROOT/'campaign_close.json')
    stages, cost, phase_seconds = {}, Counter(), {}
    for name, relative in [('A','mechanism/probe'),('B','online/dev'),('C','online/confirm')]:
        folder = ROOT/relative
        stages[name] = read(folder/'summary.json') if (folder/'summary.json').exists() else dict(
            status='NOT_COMPLETE' if (folder/'phase_start.json').exists() else 'NOT_RUN')
        cost.update(stages[name].get('request_totals') or {})
        if (folder/'delivery_close.json').exists():
            phase_seconds[name] = read(folder/'delivery_close.json').get('stage_wall_s')
    lines = ['# 经济改进归档与状态反馈实验结果','',
        f"执行状态 **{close['status']}**；判定 **{close['decision']}**。"
        f"登记至关账{close['wall_used_s']:.3f}/18880秒。",'',
        '## A：同快照、同候选、固定迭代','']
    a = stages['A']
    if a['status'] == 'COMPLETE':
        lines += [f"{a['decision']}；选定模式：{a.get('selected') or '未选定'}。",
            '注册22个共同起点、每块128迭代前缀及3个64迭代分叉，共66分叉终点；'
            '公共候选只计算和借记一次。', '',
            '| 固定迭代比较 | 结果 |','|---|---|']
        for name, value in a.get('comparisons',{}).items():
            if 'mean' in value:
                lines.append(f'| {name} | {brief(value)} |')
        lines += ['', '选版门槛及完整性：','```json',
            json.dumps({k:a[k] for k in ('valid_blocks','expected_blocks','valid_branches','expected_branches',
                'selection_checks','checks','candidate_positive_geometries','accounting') if k in a},
                ensure_ascii=False,indent=2), '```','',
            '本阶段识别128→192迭代尺度的反馈差异，不是旧29秒状态复演或60秒性能比较。','']
    else:
        lines += [a['status'],'']
        failure_path=ROOT/'mechanism/probe/recovered/outputs/failure.json'
        if failure_path.exists():
            failure=read(failure_path)
            runtime=failure.get('runtime',{})
            stages_runtime=runtime.get('phases',[])
            latest=runtime.get('active') or (stages_runtime[-1] if stages_runtime else None)
            lines += ['执行失败进度：','```json',json.dumps(dict(
                current=failure.get('current'),ledger=failure.get('ledger'),
                latest_phase=latest,worker_wall_s=runtime.get('worker_wall_s'),
                worker_cpu_s=runtime.get('worker_process_cpu_s')),
                ensure_ascii=False,indent=2),'```','']
            receipts_path=failure_path.parent/'receipts.jsonl'
            if receipts_path.exists():
                partial=Counter()
                records=[json.loads(row) for row in receipts_path.read_text(encoding='utf-8').splitlines() if row]
                for record in records: partial.update(record['cost'])
                keys=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
                fees={k:partial[k] for k in keys}
                reconciled=fees=={k:failure['quota'][k] for k in keys}
                lines += [f"已发生{len(records)}条收据，部分费用对账{'PASS' if reconciled else 'MISMATCH'}；完整阶段账本仍为UNKNOWN。",
                    '```json',json.dumps(fees,ensure_ascii=False,indent=2),'```','']
        if (ROOT/'failure_review.json').exists():
            review=read(ROOT/'failure_review.json')
            lines += [review['summary'],
                      '详见[A执行完整性与费用核查](A执行完整性核查.md)。','']
    for name,title in [('B','同60秒开发'),('C','独立几何确认')]:
        data=stages[name]
        lines += [f'## {name}：{title}','']
        if data['status'] != 'COMPLETE':
            lines += [data['status'],'']; continue
        lines += [f"完成{data['valid']}/{data['expected']}；{data['decision']}。",'',
                  '| 比较 | 结果 |','|---|---|']
        for key,label in [('ALNS','选定模式−ALNS'),('RESET_BOTH','选定模式−RESET_BOTH'),
                          ('RESET_ALNS','RESET_BOTH−ALNS')]:
            lines.append(f"| {label} | {brief(data['comparisons'][key])} |")
        lines += ['','| 几何 | 选定模式−ALNS U | 选定模式−RESET_BOTH U |','|---|---:|---:|']
        for geometry,row in data['comparisons']['ALNS']['by_geometry'].items():
            lines.append(f"| {geometry} | {row['U']:+.6f} | "
                         f"{data['comparisons']['RESET_BOTH']['by_geometry'][geometry]['U']:+.6f} |")
        lines += ['','逐种子宏均差：']
        for seed, metrics in data['by_seed'].items():
            lines.append(f"- {seed}：对ALNS {metrics['ALNS']['mean']['U']:+.6f} U；"
                         f"对RESET_BOTH {metrics['RESET_BOTH']['mean']['U']:+.6f} U。")
        lines += ['','门槛：`'+json.dumps(data['checks'],ensure_ascii=False)+'`','']
    lines += ['## 费用与交付状态','',
        'A的22共同前缀/候选与66分叉按不同票据记账；B/C为完整在线求解。'
        '不同工作类型不相加为独立样本量。0训练、0权重加载、0前向。','',
        '阶段经过秒数：`'+json.dumps(phase_seconds,ensure_ascii=False)+'`。','',
        '完整阶段账本中的请求费用（包含缓存访问，不等同于底层计算次数）：','```json',
        json.dumps(dict(cost) if cost else 'UNKNOWN',ensure_ascii=False,indent=2),'```','',
        '未完整回收阶段费用为UNKNOWN；未运行阶段为NOT_RUN，不填作零收益。'
        '达到业务门槛才开启下一阶段；METHOD_FINAL与论文就绪均为false。','',
        '## 解释范围','',
        '两个best分别表示ALNS内部状态与最终经济档案。固定候选分叉改变内部反馈，'
        '在线比较则衡量含候选生成、审计和缓存处理的完整策略。'
        '同一随机起点不保证分叉后逐步随机调用一致。',
        'A固定迭代不替代同时间结果；开发几何与保留几何分开。'
        '冻结面板数量没有检出25 U效应的预定功效保证，bootstrap区间为描述性区间。','',
        '机制与来源见[文献核查](../economic_feedback_20261116/LITERATURE_REVIEW.md)、'
        '[设计与精度审阅](../economic_feedback_20261116/DESIGN_PRECISION_REVIEW.md)及[执行方案](执行方案.md)。','']
    if (ROOT/'failure_review.json').exists():
        review=read(ROOT/'failure_review.json')
        lines += ['## 已启动工作费用','',
            f"完整阶段账本UNKNOWN；已发生的{review['observed_receipt_count']}条原始收据与终止quota"
            f"部分费用对账{review['partial_receipt_reconciliation']}。",
            '```json',json.dumps(review['observed_request_totals'],ensure_ascii=False,indent=2),'```','',
            f"含收尾累计{review['total_elapsed_including_review_s']:.3f}/18880秒。"
            '工作器已退出，回收PASS，数值重试0。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    (ROOT/'campaign_snapshot.json').write_text(json.dumps(dict(stages=stages,request_totals=dict(cost)),
        ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (ROOT/'LIVE_STATUS.md').write_text('# 当前状态\n\n'
        +f"{close['status']} / {close['decision']}；关账UTC {close['closed_utc']}。\n\n"
        +'本轮自动推进已结束。阶段状态、原始收据及结果见RESULTS.md；没有开放追加实验。\n',
        encoding='utf-8')


if __name__ == '__main__':
    main()
