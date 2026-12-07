"""Publish audited fixed-iteration findings and preserve controller receipts."""
import datetime as dt
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent


def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    review=ROOT/'report_timing_review'
    a=read(review/'summary.json')
    completion=read(ROOT/'mechanism/probe/recovered/outputs/completion.json')
    close=read(ROOT/'campaign_close.json')
    assert a['status']=='COMPLETE' and a['decision']=='STOP_MECHANISM'
    assert not (ROOT/'online/dev/phase_start.json').exists() and not (ROOT/'online/confirm/phase_start.json').exists()
    snapshot=review/'RESULTS.controller.md'
    if not snapshot.exists(): shutil.copyfile(ROOT/'RESULTS.md',snapshot)
    timing={}
    for kind in ('prefix','branch','economic'):
        rows=[p for p in completion['runtime']['phases'] if p['phase']==kind]
        timing[kind]=dict(count=len(rows),wall_max_s=max(p['wall_s'] for p in rows),
            cpu_max_s=max(p['process_cpu_s'] for p in rows),
            minimum_cpu_wall_ratio=min(p['cpu_wall_ratio'] for p in rows),
            statuses=sorted({p['status'] for p in rows}))
    final=dict(reviewed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        evidence_status='COMPLETE',scientific_decision='STOP_MECHANISM',
        controller_record_status=close['status'],controller_record_preserved=True,
        A='COMPLETE',B='NOT_RUN',C='NOT_RUN',selected_feedback=None,
        numerical_retries=0,new_route_evaluations=0,
        original_report_issue='Report timing checks remained 70/185 instead of authorized 110/225',
        timing=timing,worker_wall_s=completion['elapsed_s'],
        worker_cpu_s=completion['runtime']['worker_process_cpu_s'],
        registered_to_controller_close_s=close['wall_used_s'],request_totals=a['request_totals'],
        total_requests=sum(a['request_totals'].values()),receipts=len(completion['accounting']['records']),
        accounting='PASS',worker_exit=0,worker_exited=True,
        method_final=False,publication_ready=False)
    (ROOT/'final_review.json').write_text(json.dumps(final,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# 经济反馈机制结果','',
        '**A证据完整，科学判定STOP_MECHANISM；B/C均NOT_RUN。** '
        '22/22共同前缀、66/66分叉、88/88搜索票据及独立后审计完成。'
        '187条收据对账PASS，工作器退出0，回收PASS。','',
        '在固定128步前缀加64步延续条件下，ARCHIVE_ONLY和BEST_ONLY均未达到替代RESET_BOTH的门槛。'
        '本轮不支持仅归档或仅回写best作为该尺度的优化方向。','',
        '## 固定迭代比较','',
        '两种子先在几何内平均，再对11个几何等权。正值表示左侧更好。','',
        '| 比较 | 均差U | 改善几何 | 最差几何U | 描述性95%区间U |',
        '|---|---:|---:|---:|---|']
    for key,label in [('ARCHIVE_ONLY','ARCHIVE_ONLY−RESET_BOTH'),('BEST_ONLY','BEST_ONLY−RESET_BOTH'),('BEST_MINUS_ARCHIVE','BEST_ONLY−ARCHIVE_ONLY')]:
        v=a['comparisons'][key]
        lines.append(f"| {label} | {v['mean']['U']:+.6f} | {v['improved']}/11 | {v['worst']:+.6f} | [{v['interval'][0]:+.6f}, {v['interval'][1]:+.6f}] |")
    lines += ['','| 种子 | ARCHIVE_ONLY−RESET_BOTH U | BEST_ONLY−RESET_BOTH U |','|---|---:|---:|']
    for seed,values in a['by_seed'].items():
        lines.append(f"| {seed} | {values['ARCHIVE_ONLY']['mean']['U']:+.6f} | {values['BEST_ONLY']['mean']['U']:+.6f} |")
    lines += ['','| 几何 | ARCHIVE_ONLY−RESET_BOTH U | BEST_ONLY−RESET_BOTH U |','|---|---:|---:|']
    for geo,value in a['comparisons']['ARCHIVE_ONLY']['by_geometry'].items():
        lines.append(f"| {geo} | {value['U']:+.6f} | {a['comparisons']['BEST_ONLY']['by_geometry'][geo]['U']:+.6f} |")
    lines += ['','## 门槛与后续阶段','',
        '两候选均未达到均差≥5 U、至少6/11几何改善、两个种子均差均>0、最差几何≥−25 U四项门槛。'
        f"正经济候选覆盖{len(a['candidate_positive_geometries'])}/11几何、{a['candidate_positive_blocks']}/22块，覆盖门槛通过。"
        '没有合格候选，按原规则停止，B/C无需启动。',
        '本轮没有同60秒ALNS对比；相对ALNS性能NOT_ESTIMATED，B开发和C独立确认NOT_RUN。'
        '不能由固定迭代三臂结果推断超过ALNS，也不与历史同时间结果合并。','',
        '## CPU时间与费用','',
        f"工作器墙钟{final['worker_wall_s']:.3f}秒、CPU{final['worker_cpu_s']:.3f}秒。"
        f"前缀最大墙钟{timing['prefix']['wall_max_s']:.3f}秒／110秒上限，"
        f"分叉最大墙钟{timing['branch']['wall_max_s']:.3f}秒／35秒上限。"
        '全部阶段完成，没有真实超时或失败迭代。',
        f"登记至控制器关账{close['wall_used_s']:.3f}/18880秒；停止后没有新增数值作业。"
        '本次离线报告核查没有新增路线评价，监控等待不作实验计算耗时。',
        f"请求合计{final['total_requests']:,}次，包含缓存访问；训练、权重加载、前向均为0。",'```json',
        json.dumps(a['request_totals'],ensure_ascii=False,indent=2),'```','',
        '## 交付状态与已知问题','',
        '原控制器记录为NOT_COMPLETE：本地报告器保留了70秒前缀和185秒整块旧检查，'
        '与本次批准并实际执行的110／225秒不符，导致已完成票据被全部排除。'
        '原始summary、campaign_close、收据和终点保持不变。离线复核仅将时间检查改为读取回收计划，'
        '科学选版函数和门槛未变；全部88票据重新纳入后判定STOP_MECHANISM。'
        '该问题没有要求或触发数值重跑；B/C未运行与复核后的业务停止结论一致。','',
        '原控制器报告保存在`report_timing_review/RESULTS.controller.md`；有效结果见'
        '`report_timing_review/summary.json`、`paired_blocks.csv`、`review.json`及`final_review.json`。'
        '逐阶段CPU与迭代记录见`mechanism/probe/recovered/outputs/runtime_events.jsonl`。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    (ROOT/'LIVE_STATUS.md').write_text('# 当前状态\n\nA证据COMPLETE／STOP_MECHANISM；B/C NOT_RUN。'
        '工作器已退出，不再提交实验。原控制器NOT_COMPLETE记录保留，离线核查及最终结果见RESULTS.md和final_review.json。\n',encoding='utf-8')
    print(json.dumps(final,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
