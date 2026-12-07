"""Summarize verified paired diagnostic results and close accounting."""
import csv
import datetime as dt
import gzip
import json
from collections import defaultdict
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parent


def main():
    summary=json.loads((ROOT/'summary.json').read_text())
    assert summary['status']=='COMPLETE' and summary['valid_tickets']==84 and summary['valid_blocks']==12
    rows=list(csv.DictReader((ROOT/'paired_blocks.csv').open(encoding='utf-8')))
    pairs={'TIME':('WAIT_KEEP','CONTINUE'),'CLEAR':('WAIT_CLEAR','WAIT_KEEP'),
           'INJECT_COLD':('INJECT_CLEAR','WAIT_CLEAR'),'INJECT_WARM':('INJECT_KEEP','WAIT_KEEP'),
           'KEEP':('INJECT_KEEP','INJECT_CLEAR')}
    metrics={}
    for name in [*pairs,'INTERACTION']:
        geos=defaultdict(list);seeds=defaultdict(list)
        for row in rows:
            value=(float(row[pairs[name][0]])-float(row[pairs[name][1]])) if name in pairs else (
                float(row['INJECT_KEEP'])-float(row['WAIT_KEEP'])-float(row['INJECT_CLEAR'])+float(row['WAIT_CLEAR']))
            geos[row['geometry']].append(value);seeds[row['seed']].append(value)
        geo={k:statistics.mean(v) for k,v in geos.items()}
        metrics[name]=dict(mean_U=statistics.mean(geo.values()),improved=sum(v>0 for v in geo.values()),
                           worst_U=min(geo.values()),by_geometry=geo,by_seed={k:statistics.mean(v) for k,v in seeds.items()})
        assert abs(metrics[name]['mean_U']-summary['comparisons'][name]['mean_U'])<1e-8
    completion=json.loads((ROOT/'run/recovered/outputs/completion.json').read_text())
    assert completion['ledger']['audited']==84 and completion['accounting']['status']=='PASS'
    assert completion['accounting']['known_receipt_totals']==summary['request_totals']
    operations=defaultdict(int)
    for record in completion['accounting']['records']:
        for key,value in record.get('counts',{}).items():
            if isinstance(value,(int,float)):operations[key]+=value
    close=json.loads((ROOT/'campaign_close.json').read_text())
    now=dt.datetime.now(dt.timezone.utc)
    auth=json.loads((ROOT/'authorization.json').read_text())
    used=(now-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    assert used<=auth['wall_s']
    costs=summary['request_totals'];total=sum(costs.values())
    labels={'TIME':'等待1秒：WAIT_KEEP − CONTINUE','CLEAR':'清空缓存：WAIT_CLEAR − WAIT_KEEP',
            'INJECT_COLD':'清空缓存时注入：INJECT_CLEAR − WAIT_CLEAR',
            'INJECT_WARM':'保留缓存时注入：INJECT_KEEP − WAIT_KEEP',
            'KEEP':'注入后保留缓存：INJECT_KEEP − INJECT_CLEAR',
            'INTERACTION':'注入收益的缓存交互：INJECT_WARM − INJECT_COLD'}
    lines=['# 缓存扰动诊断结果','',
      '**COMPLETE / STOP_CACHE_DIAGNOSTIC。** 全部12个配对块、84张搜索票据和84张独立审计票据完成，工作器退出0，费用对账PASS。',
      '', '保留缓存没有提高注入后的最终净效益：12个配对块的KEEP均为0。原KEEP门槛未通过，停止缓存优化主线。',
      '', '## 配对结果','',
      '先对同一几何的两个种子求均值，再对6个几何等权平均。正值表示前一臂净效益更高，单位U。',
      '', '| 对比 | 几何等权差 | 改善几何 | 最差几何差 | 种子22400 | 种子22401 |',
      '|---|---:|---:|---:|---:|---:|']
    for name,m in metrics.items():
        lines.append(f"| {labels[name]} | {m['mean_U']:+.6f} | {m['improved']}/6 | {m['worst_U']:+.6f} | {m['by_seed']['22400']:+.6f} | {m['by_seed']['22401']:+.6f} |")
    lines+=['','## 原定门槛','',
      '| KEEP门槛 | 实测 | 判定 |','|---|---:|---|',
      '| 几何等权差≥5 U | 0 U | 未通过 |',
      '| 改善几何≥4/6 | 0/6 | 未通过 |',
      '| 两个种子均为正 | 0、0 U | 未通过 |',
      '| 最差几何≥−25 U | 0 U | 通过 |',
      '| 实际注入≥4/12块 | 10/12 | 通过 |',
      '', '## 研究判断','',
      '本样本中缓存清空的平均影响为−0.528026 U，主要来自n125／22401；注入后是否保留缓存的最终收益完全相同。缓存没有解释本批注入后的收益不稳定。',
      '', '候选注入具有正向信号：清空缓存时平均+84.745903 U，保留缓存时平均+84.217877 U，两者均改善5/6个几何，两个种子的均值均为正。',
      '', 'n101／22400的候选直接收益为+45.938609 U，但注入后的最终收益相对不注入为−50.439657 U。这表明候选当前收益为正不足以保证后续搜索获益。下一步优先区分注入准入与RESET_BOTH改变后续搜索状态的影响；本轮未启动该后续实验。',
      '', '## 费用与交付','',
      f"工作器墙钟{summary['worker_wall_s']:.6f}秒；自有父子进程CPU合计{summary['cpu_s']:.6f}秒。工作器实际运行于2026-11-17 02:50:32—03:28:08 UTC。",
      '',f'最终核验与汇报关账墙钟{used:.3f}/5400秒，含准备、执行、等待及回收；原绝对截止2026-11-17 04:05:58 UTC。',
      '', '| 请求类别 | 实际次数 |','|---|---:|',
      *[f'| {key} | {value:,} |' for key,value in costs.items()],
      f'| 合计 | {total:,} |',
      '', '请求次数包含缓存访问，不等于严格评价器实际计算次数；详细操作计数见final_report_data.json。旧失败的685,355次请求独立保留，不抵扣、不重置；与本次合计81,004,503次。',
      '', '归档1612个成员、1611个文件逐件核验通过；输入与远端原件一致。实际实验只提交一次，无数值重试。',
      '', '## 已知限制与记录','',
      '这是6个已见开发几何、每个2种子、固定共同前缀和同一候选的机制诊断。没有同期完整60秒ALNS性能比较，不能据此宣称完整算法超过ALNS、泛化成立或METHOD_FINAL。无数据验收fixture不计入真实结果。',
      '', '准备阶段连接超时记录保存在preparation_attempt01；本地长路径回收失败记录保存在recovery_attempt01。长路径验收通过后，仅从原归档补齐回收，未重跑搜索。旧数值失败保存在authorization.json指向的原目录。',
      '', '停止原因为预注册KEEP业务门槛未通过；没有启动后续性能阶段。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    data=dict(status='COMPLETE',decision=summary['decision'],comparisons=metrics,operations=dict(operations),
              actual_requests=total,prior_failure_requests=auth['prior_actual_requests'],
              combined_requests=total+auth['prior_actual_requests'],worker_wall_s=summary['worker_wall_s'],
              cpu_s=summary['cpu_s'],final_wall_s=used,finalized_utc=now.isoformat())
    (ROOT/'final_report_data.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    close.update(final_review_closed_utc=now.isoformat(),final_wall_used_s=used)
    (ROOT/'campaign_close.json').write_text(json.dumps(close,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in data.items() if k not in ('comparisons','operations')}))


if __name__=='__main__':main()
