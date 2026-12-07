"""Summarize recovered timing results without evaluating routes."""
import csv
import datetime as dt
import json
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    folder = ROOT / 'online/dev'
    summary = read(folder / 'summary.json')
    diagnostics = read(folder / 'online_diagnostics.json')
    close = read(ROOT / 'campaign_close.json')
    auth = read(ROOT / 'authorization.json')
    if summary['status'] != 'COMPLETE' or diagnostics['status'] != 'COMPLETE':
        raise ValueError('Completed B evidence required')
    calls = list(csv.DictReader((folder / 'timing_calls.csv').open(encoding='utf-8-sig')))
    audit = [read(path) for path in sorted((folder / 'recovered/outputs/audit').glob('*_receipt.json'))]
    rows = diagnostics['by_geometry']
    contrast = [r for r in rows if r['comparison'] == 'INTERLEAVED_minus_LATE']
    decomposition = {key: fmean(r[key] for r in contrast) for key in (
        'initial_difference_U', 'direct_economic_difference_U',
        'non_economic_history_difference_U', 'closing_residual_difference_U')}
    stable = {name: [r['geometry'] for r in rows if r['comparison'] == name and r['improved_seeds'] == 3]
              for name in ('INTERLEAVED_minus_ALNS', 'LATE_minus_ALNS', 'INTERLEAVED_minus_LATE')}
    accepted = {arm: dict(actions=sum(int(r['accepted']) for r in calls if r['arm'] == arm),
                         positive_calls=sum(float(r['gain_U']) > 1e-7 for r in calls if r['arm'] == arm))
                for arm in ('LATE', 'INTERLEAVED')}
    alns = summary['comparisons']['ALNS']
    late = summary['comparisons']['LATE']
    excluding = fmean(v['U'] for k, v in alns['by_geometry'].items() if k not in ('XTW-n110', 'XTW-n125'))
    stages = {name: read(ROOT / relative) for name, relative in (
        ('A', 'screen/probe/delivery_close.json'), ('B', 'online/dev/delivery_close.json'))}
    recovery = {name: read(ROOT / relative) for name, relative in (
        ('A', 'screen/probe/RECOVERY.json'), ('B', 'online/dev/RECOVERY.json'))}
    finish = dt.datetime.now(dt.timezone.utc)
    actual = (finish - dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    record = dict(status='COMPLETE', closed_utc=finish.isoformat(),
        total_elapsed_including_analysis_s=actual, budget_s=auth['wall_s'],
        experiment_controller_wall_s=close['wall_used_s'],
        analysis_after_controller_close_s=actual-close['wall_used_s'],
        stage_wall_s={k: v['stage_wall_s'] for k, v in stages.items()},
        worker_exit={k: v['worker_exit'] for k, v in recovery.items()},
        worker_exited={k: v['worker_exited'] for k, v in recovery.items()},
        recovery_status={k: v['status'] for k, v in recovery.items()},
        B_audit=dict(receipts=len(audit), all_complete=all(r['status'] == 'COMPLETE' for r in audit),
                     states=sum(r['states'] for r in audit),
                     maximum_absolute_error=max(r['maximum_absolute_error'] for r in audit)),
        registered_checks=summary['checks'], stable_geometries=stable,
        accepted=accepted, interleaved_minus_late_decomposition=decomposition,
        interleaved_minus_alns_excluding_n110_n125_U=excluding,
        C_status='NOT_RUN', numerical_reruns=0, analysis_route_evaluations=0,
        method_final=False, publication_ready=False)
    (ROOT / '收尾核查.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    native = diagnostics['by_arm']
    text = f'''# B阶段结果与下一步机制判断

**99/99完整，独立审计、计账与回收通过；STOP_DEVELOPMENT，C为NOT_RUN。** 穿插调用相对ALNS的均值收益为正，但未达到几何覆盖和逐种子稳定性要求，也没有超过同组件的末段调用策略。

| 注册条件 | 实际 | 判定 |
|---|---:|---|
| INTERLEAVED−ALNS均差≥25 U | {alns['mean']['U']:+.6f} U | 通过 |
| 对ALNS改善≥8/11几何 | {alns['improved']}/11 | 未通过 |
| 三种子各自宏均差>0 | −21.974160、+96.228410、+56.127465 U | 未通过 |
| INTERLEAVED−LATE均差≥10 U | {late['mean']['U']:+.6f} U | 未通过 |
| 对LATE改善≥6/11几何 | {late['improved']}/11 | 未通过 |
| 对LATE最差几何≥−25 U | {late['worst']:+.6f} U | 未通过 |

## 稳定性与关键几何

穿插调用对ALNS三种子全胜的几何仅n110、n125；末段调用为n101、n110、n125。穿插调用对末段三种子全胜的几何仅n134。去掉n110、n125后，穿插调用对ALNS其余9几何的均差为{excluding:+.6f} U，收益仍明显集中。

n125在本批已超过ALNS：穿插+128.360888 U、末段+128.690148 U，均为3/3种子改善；两种调用时机没有形成稳定差距。n115穿插+15.781591 U、末段+36.839616 U，均仅1/3种子改善，稳定性仍不足。这些是当前三种子配对结果，不能替代旧批次的历史差额。

末段调用对ALNS均差+45.381710 U，6/11几何改善，三个种子宏均差为+29.313349、+86.242373、+20.589409 U。它的逐种子宏均值更一致，但几何覆盖仍不足；本轮没有将末段策略替换为确认候选。

## 调用与搜索轨迹

两种策略各完成66次调用，均无错过窗口。末段/穿插调用实际耗时分别为每单元1.429473/1.515959秒，平均边界延迟0.127077/0.112565秒。两臂各有3次native组件因共享额度耗尽而跳过，均计入结果。

| 指标 | LATE | INTERLEAVED |
|---|---:|---:|
| 有正增益调用/66 | {accepted['LATE']['positive_calls']} | {accepted['INTERLEAVED']['positive_calls']} |
| 调用内严格接受动作 | {accepted['LATE']['actions']} | {accepted['INTERLEAVED']['actions']} |
| 直接经济增益U | 58.901677 | 96.068741 |
| native直接增益U | 48.189287 | 80.896238 |
| long直接增益U | 9.453603 | 14.582821 |
| RR直接增益U | 1.258787 | 0.036261 |
| SWAP直接增益U | 0.000000 | 0.553422 |

穿插−末段的终点差为：直接经济增益差{decomposition['direct_economic_difference_U']:+.6f} U，加非经济搜索历史增益差{decomposition['non_economic_history_difference_U']:+.6f} U，等于{late['mean']['U']:+.6f} U；初始差与关闭残差均为0。直接收益变大，没有转化为更好的最终解。n125的直接差+223.697200 U被非经济历史差−224.026460 U抵消；n110对应+125.598523和−189.684720 U。

## 下一步机制

优先研究**保存经济改善与改变ALNS当前搜索状态之间的耦合**，保留FULL组件。固定提前调用未显示优势，直接动作收益也不能替代终点收益。当前执行在严格改善时同时写回current与best；值得区分将改善只留在终点档案、仅写回best，以及同时写回current/best对后续搜索的影响。

最小机制辨识应从同一调用前的ALNS状态及同一已审计经济候选分叉，配对比较上述三种反馈方式；固定后续迭代数用于辨识状态反馈，另用完整60秒配对运行衡量时间代价。调用次数、窗口、组件和候选保持一致。该方向是由本轮轨迹提出的待检验假设，本轮停止后没有启动这些实验。

## 证据范围

A阶段CORE_SPLIT−FULL_SPLIT为−23.108930 U，最差n115−103.190560 U，支持保留FULL；本轮不能依据RR或SWAP的单独账面增益再删组件。B只比较完整调度策略净效应。上述历史差分是轨迹恒等分解，不能独立归因于current回写；实际时长、迭代数、缓存和搜索轨迹仍共同变化。精确ALNS活跃秒数为UNKNOWN。

重复种子不是独立几何样本；B的几何bootstrap区间为描述性区间。保留几何C未运行，未形成独立确认，METHOD_FINAL和论文就绪均为false。`matrix_status`中继承的accepted列不统计新经济调用，接受动作采用`economic_calls`。

证据：[阶段汇总](online/dev/summary.json)、[调用时机诊断](online/dev/调用时机诊断.md)、[A机制诊断](A机制诊断.md)、[收尾核查](收尾核查.json)。
'''
    (ROOT / 'B阶段结果.md').write_text(text, encoding='utf-8')
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
