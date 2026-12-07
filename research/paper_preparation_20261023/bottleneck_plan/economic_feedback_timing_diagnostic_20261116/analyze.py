"""Analyze process timing and budget feasibility without scientific selection."""
import datetime as dt
import gzip
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as stream: return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    folder=ROOT/'mechanism/probe'
    summary=read(folder/'summary.json')
    out=folder/'recovered/outputs'
    phases=summary['runtime']['phases']
    events=[json.loads(row) for row in (out/'runtime_events.jsonl').read_text(encoding='utf-8').splitlines() if row]
    checkpoints=[e['active'] for e in events if e.get('active') and e['event']=='PROGRESS'
                 and e['active']['phase']=='prefix']
    search=[p for p in phases if p['phase'] in ('prefix','branch')]
    previous=BASE/'economic_feedback_20261116/mechanism/probe/recovered/outputs/cells'
    common='EF_A_xtw_n101_derived_17000_COMMON'
    trace_check='NOT_COMPLETE'
    if (out/'cells'/common/'terminal.json.gz').exists():
        current=read(out/'cells'/common/'terminal.json.gz')
        old=read(previous/common/'terminal.json.gz')
        def trajectory(t):
            return [{k:v for k,v in row.items() if k!='elapsed_s'} for row in t['prefix_trace']]
        trace_check='IDENTICAL' if trajectory(current)==trajectory(old) and current['frozen_state']==old['frozen_state'] else 'DIFFERENT'
    proposal=None
    if summary['status']=='COMPLETE' and len(search)==4 and all(p['status']=='COMPLETE' for p in search):
        ratio=min(p['cpu_wall_ratio'] for p in search)
        if ratio<=0: raise ValueError('Positive CPU/wall ratio required')
        normalized={p['ticket']:max(p['wall_s'],p['process_cpu_s']/ratio) for p in search}
        prefix=next(p for p in search if p['phase']=='prefix')
        branches=[p for p in search if p['phase']=='branch']
        prefix_cap=5*math.ceil(1.5*max(normalized[prefix['ticket']],70.72585699381307)/5)
        branch_cap=5*math.ceil(1.5*max(*(normalized[p['ticket']] for p in branches),18.532381622)/5)
        block=prefix_cap+3*branch_cap+10
        a=22*block+430
        total=700+a+6700+5600+500
        proposal=dict(status='PROPOSED_NOT_AUTHORIZED',minimum_observed_cpu_wall_ratio=ratio,
            normalized_phase_wall_s=normalized,margin=1.5,round_up_s=5,
            prefix_s=prefix_cap,each_branch_s=branch_cap,block_s=block,
            preparation_s=700,A_s=a,B_s=6700,C_s=5600,closing_s=500,total_s=total,
            delta_vs_18000_s=total-18000,global_budget_fits_18000=total<=18000,
            worker_A_s=22*block+230,shell_A_s=22*block+260,
            phase_qualification_s=60,phase_recovery_s=80,phase_close_s=30,
            scope='n101/17000 timing-based engineering allowance; other geometries unmeasured')
    auth=read(ROOT/'authorization.json')
    now=dt.datetime.now(dt.timezone.utc)
    elapsed=(now-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    report=dict(status=summary['status'],prefix_trajectory_vs_first_attempt=trace_check,
        phases=phases,worker_wall_s=summary['runtime']['worker_wall_s'],
        worker_process_cpu_s=summary['runtime']['worker_process_cpu_s'],
        prior_failure_cause='UNRESOLVED_NO_HISTORICAL_CPU_RECORD',
        proposed_recovery=proposal,request_totals=summary['request_totals'],
        runtime_record_count=len(events),prefix_checkpoint_count=len(checkpoints),
        last_prefix_checkpoint=checkpoints[-1] if checkpoints else None,
        request_total=sum(summary['request_totals'].values()),
        receipt_reconciliation=summary['receipt_reconciliation'],receipt_count=summary['receipt_count'],
        ledger=summary['ledger'],recovery_status=summary['recovery']['status'],
        worker_exited=summary['recovery']['worker_exited'],worker_exit=summary['recovery']['worker_exit'],
        total_elapsed_s=elapsed,wall_cap_s=1800,reported_utc=now.isoformat(),
        scientific_selection='NOT_PERFORMED',full_A='NOT_RUN',B='NOT_RUN',C='NOT_RUN')
    (ROOT/'diagnosis.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# n101／17000 CPU计时诊断','',
        f"**{summary['status']}**；共同前缀与三个分叉的真实计时诊断已关账。完整A/B/C均未启动。",'',
        '| 阶段 | 完成迭代 | 墙钟秒 | CPU秒 | CPU/墙钟 | 状态 |',
        '|---|---:|---:|---:|---:|---|']
    for p in phases:
        label='前缀' if p['phase']=='prefix' else ('经济调用' if p['phase']=='economic' else p['ticket'].split('_17000_')[-1])
        lines.append(f"| {label} | {p['completed_iterations']}/{p['expected_iterations']} | {p['wall_s']:.3f} | {p['process_cpu_s']:.3f} | {p['cpu_wall_ratio']:.2%} | {p['status']} |")
    lines += ['',f"工作器累计墙钟{report['worker_wall_s']:.3f}秒，CPU {report['worker_process_cpu_s']:.3f}秒；"
        f"从登记至本报告{elapsed:.3f}/1800秒。",'',
        '## 执行诊断','',
        f"与第一次已完成的n101／17000前缀比较：128步轨迹及冻结RNG、温度、算子权重和状态为 **{trace_check}**。"
        '不读取利润差来选择时限或反馈模式。',
        '新记录可区分当前进程实际计算时间和未在CPU上运行的墙钟时间。CPU/墙钟比不能单独区分调度等待与I/O。'
        '两次旧尝试均未记录进程CPU时间，因此不能据本次数据追溯认定此前降速由共享负载导致。',
        '阶段开始、每5秒repair检查点及结束均留有记录；受控失败路径已通过人工故障注入验证。'
        '真实运行的完成状态和最后迭代见runtime_events.jsonl；本次没有人为制造真实超时。','']
    if checkpoints:
        last=checkpoints[-1]
        lines += [f"真实记录共{len(events)}条，其中前缀运行中检查点{len(checkpoints)}条。"
            f"末次前缀检查点：墙钟{last['wall_s']:.3f}秒、CPU {last['process_cpu_s']:.3f}秒，"
            f"已完成{last['completed_iterations']}步、正在第{last['attempted_iteration']}步的{last['operation']}。"
            '这些记录可在终点未写出时定位中断进度。','']
    if search and all(p['cpu_wall_ratio']>.99 for p in search):
        lines += ['本次四个搜索阶段的CPU/墙钟比均超过99%，主要时间用于进程计算，'
                  '本次数据不支持明显CPU等待是耗时主因。计时包含新增记录开销；没有单独测量其开销。','']
    lines += ['## 恢复时限与总预算','']
    if proposal:
        p=proposal
        lines += [f"建议前缀 **{p['prefix_s']}秒**，每个分叉 **{p['each_branch_s']}秒**，整块 **{p['block_s']}秒**。",
            '计算规则在诊断前登记：将各阶段CPU耗时按本块最低CPU/墙钟比换算，取实测与换算墙钟较大者，'
            '再留50%余量并向上取整至5秒；前缀还纳入旧70.726秒失败下界。三分叉取统一最大值，不按机制分别限时。', '',
            '| 预算项 | 秒 |','|---|---:|',f"| 准备 | {p['preparation_s']} |",f"| A | {p['A_s']} |",
            f"| 条件B | {p['B_s']} |",f"| 条件C | {p['C_s']} |",f"| 收尾 | {p['closing_s']} |",
            f"| 总额 | {p['total_s']} |",'',
            f"相对18000秒增加{p['delta_vs_18000_s']}秒；完整A工作器上限{p['worker_A_s']}秒、"
            f"shell上限{p['shell_A_s']}秒。其余三臂、22块、候选、迭代数及原科学门槛不变。",
            '这是一份待批准的工程预算，不是已执行的恢复。单个几何不能覆盖其余几何的计算难度；'
            '任一保护触发仍记录为NOT_COMPLETE，不截短后续分叉、不拼接部分结果、不自动追加种子。','']
    else:
        lines += ['本次未获得四个完整搜索阶段，无法冻结新的完整A时限。保留删失耗时及失败进度，不外推完整运行耗时。','']
    lines += ['## 费用与交付','',
        f"已启动工作原始收据{summary['receipt_count']}条，部分/完整费用对账{summary['receipt_reconciliation']}；"
        f"请求总计{report['request_total']:,}次，包含缓存访问。",'```json',json.dumps(summary['request_totals'],indent=2),'```','',
        f"回收{report['recovery_status']}，工作器退出{report['worker_exit']}，已确认退出：{report['worker_exited']}。"
        '训练、权重加载、模型前向均为0；不据单块进行算法选版或相对ALNS收益主张。','',
        '证据：`diagnosis.json`、`mechanism/probe/summary.json`、`mechanism/probe/RECOVERY.json`、'
        '`mechanism/probe/recovered/outputs/runtime_events.jsonl`与`runtime_progress.json`。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='phases'},ensure_ascii=False,indent=2))


if __name__=='__main__': main()
