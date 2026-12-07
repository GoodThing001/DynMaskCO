"""Preserve available summaries after the stopped archive handoff."""
import csv
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
BASE=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028';A=BASE/'attempt06';S=A/'failure_preservation'
REMOTE='/home/hzeng/project/MASKCO-Main/_ts06r/outputs'
POOLS=('prep_strict','core_strict','post_closing_strict','independent','total','forward_attempts')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def table(headers,rows):
    def f(v):return '未知' if v is None else f'{v:.6f}' if isinstance(v,float) else str(v)
    return ['|'+'|'.join(headers)+'|','|'+'|'.join('---' for _ in headers)+'|']+['|'+'|'.join(f(v) for v in row)+'|' for row in rows]

def main():
    p=read(A/'execution.json');completion=read(S/'completion.json');origin=read(S/'continuation_origin.json')
    old=read(BASE/'attempt02/remote/outputs/completion.json');oldq=old['quota'];q=completion['quota'];l=completion['ledger'];ol=old['ledger']
    stages={name:read(S/name/'summary.json') for name in p['locked_matrices']}
    with (BASE/'attempt02/matrix_status_144.csv').open(encoding='utf-8-sig',newline='') as stream:oldrows={r['id']:r for r in csv.DictReader(stream)}
    rows=[]
    for panel,cells in p['locked_matrices'].items():
        for cell in cells:
            inherited=cell['id'] in p['development_resume']['inherited_valid_ids'];source=oldrows[cell['id']] if inherited else {}
            row=dict(panel=panel,id=cell['id'],case=cell['case'],seed=cell['seed'],arm=cell['arm'],attempt='attempt02' if inherited else 'attempt06',
                status='INHERITED_VALID_60S' if inherited else 'WORKER_REPORTED_COMPLETE_NOT_RECOVERED',
                new_online_core_saved=q['logical_cells'][cell['id']]-oldq['logical_cells'].get(cell['id'],0) if not inherited else None)
            for k in ('net_benefit_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles'):row[k]=source.get(k) if inherited else None
            rows.append(row)
    with (A/'matrix_status_144.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    now=dt.datetime.now(dt.timezone.utc);start=dt.datetime.fromisoformat(p['development_resume']['active_start_utc']);active=(now-start).total_seconds()
    h=p['development_resume']['historical_time'];worker_end=dt.datetime.fromisoformat((S/'finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    oldonline=sum(r['timing']['search_finished_s'] for r in (read(path) for path in (BASE/'attempt02/remote/outputs/development512/cells').glob('*.json')))
    phase=dict(load=l['load_seconds']-ol['load_seconds'],wait=l['resource_wait_seconds']-ol['resource_wait_seconds'],
        training=l['training_seconds']-ol['training_seconds'],online=l['online_core_accounted_s']-oldonline,post=l['post_seconds']-ol['post_seconds'])
    new_worker=l['worker_wall_seconds']-ol['worker_wall_seconds'];unclassified=max(0,new_worker-sum(phase.values()))
    post_after=(now-worker_end).total_seconds();post_upper=h['post_s']+phase['post']+unclassified+post_after
    gpu_upper=h['GPU_s']+l['GPU_allocated_seconds']-ol['GPU_allocated_seconds']
    limits={k:p['limits']['forwards' if k=='forward_attempts' else k] for k in POOLS}
    account=dict(status='SAVED_AGGREGATE_ONLY',research_status='NOT_COMPLETE',numerical_status=completion['status'],
        worker_decision=completion['decision'],cumulative_pools={k:q[k] for k in POOLS},historical_pools={k:oldq[k] for k in POOLS},
        new_saved_pools={k:q[k]-oldq[k] for k in POOLS},remaining_pools={k:limits[k]-q[k] for k in POOLS},
        inherited_ledger=ol,ledger=l,operations=q['operations'],historical_time_charges=h,
        new_phase_seconds_recorded=phase,unclassified_worker_control_or_output_s=unclassified,
        unclassified_phase_split=None,post_worker_recovery_and_failure_report_s=post_after,
        cumulative_time_charges=dict(end_to_end_upper_s=h['end_to_end_s']+active,implementation_upper_s=h['implementation_s']+l['implementation_new_s'],
            post_recovery_report_upper_s=post_upper,load_recorded_s=l['load_seconds'],load_conservative_upper_s=l['load_seconds']+unclassified,
            training_s=l['training_seconds'],wait_s=l['resource_wait_seconds'],GPU_upper_s=gpu_upper),
        unclassified_time_policy='Unknown split conservatively charged to closing and loading upper bounds; excludes recorded online time.',
        active_start_utc=start.isoformat(),delivered_through_utc=now.isoformat(),new_active_s=active,
        continuation_window_remaining_s=(dt.datetime.fromisoformat(p['deadline_utc'])-now).total_seconds(),
        new_receipt_reconstruction=None,full_download_verification=None,postrun_source_identity=None,owned_resource_peaks=None,
        historical_r201_per_rebuild_gap_preserved=True,all_historical_detail_complete=False,historical_pause_seconds=None,
        session=read(A/'session_closed.json'),saved_pool_bounds={k:q[k]<=limits[k] for k in POOLS},
        time_bounds=dict(end_to_end=h['end_to_end_s']+active<=43200,window=now<=dt.datetime.fromisoformat(p['deadline_utc']),
            implementation=h['implementation_s']+l['implementation_new_s']<=10800,post=post_upper<=6000,
            load=l['load_seconds']+unclassified<=1800,training=l['training_seconds']<=10200,GPU=gpu_upper<=28800))
    write(A/'delivery_accounting.json',account)
    write(A/'delivery_failure.json',dict(status='NOT_COMPLETE',phase='archive_collection',error='FileNotFoundError: workspace/payload_manifest.json',
        expected_workspace=p['workspace'],failed_workspace=p['workspace'].rsplit('/',1)[0]+'/workspace',archive_retried=False,
        numerical_retried=False,full_raw_records_location=REMOTE,preserved_local_summaries=str(S),actual_worker_exit=(S/'run.exit').read_text().strip()))
    final=stages['final1024'];write(A/'summary.json',dict(status='NOT_COMPLETE',numerical_status='COMPLETE',worker_decision=completion['decision'],
        worker_reported_valid_cells=144,cumulative_search_starts=145,training_updates=4096,stages=stages,accounting=account))
    train=[dict(head=n,condition=n[0],seed=int(n[1:]),updates_worker_reported=1024,checkpoint_512=str(BASE/'attempt02/remote/outputs/checkpoints/512'/(n+'.npz')),
        checkpoint_1024_remote=REMOTE+'/checkpoints/1024/'+n+'.npz',checkpoint_1024_recovered=False) for n in ('F9100','F9101','S9100','S9101')]
    write(A/'training_and_checkpoint_summary.json',train)
    lineage={name:read(BASE/name/'delivery_accounting.json') for name in ('attempt01','attempt02','attempt03','attempt04','attempt05')}
    write(A/'historical_accounting_lineage.json',lineage)
    lines=['# 终端序列策略attempt06：数值完成，交付未完成','',
        '**整体NOT_COMPLETE：完整数值工作退出0，144/144有效槽位、145次累计启动、4096次更新均由工作器记录完成；归档回收入口发生工程错误，完整原件回收及新增费用逐记录重建未完成。**','',
        '数值工作器原始判定为STOP_TERMINAL_SEQUENCE_POLICY_RULE。该记录保持，不把整体交付改写为COMPLETE。','',
        '## 完整矩阵的工作器摘要','']
    lines+=table(['阶段','有效/计划（工作器）','F−B U','F−S U','F−ALNS U','F9100−B U','F9101−B U'],[[stage,'72/72']+[v['means'][k] for k in ('F_B','F_S','F_ALNS','F9100_B','F9101_B')] for stage,v in stages.items()])
    lines+=['','最终先平均每头三个搜索种子，再平均两个训练种子，最后四实例等权。B和ALNS不因两头重复计数。逐实例差额：','']
    lines+=table(['实例','F−B U','F−S U','F−ALNS U','F9100−B U','F9101−B U'],[[c]+[final['differences'][k][c] for k in ('F_B','F_S','F_ALNS','F9100_B','F9101_B')] for c in ('r101','r201','rc101','rc201')])
    lines+=['','F−B均值−10.694624U、改善1/4、最差−40.804117U；两个F训练种子均值分别−0.583708U和−20.805540U，四项业务门槛均未达到。F−S为正不能替代F对B的收益，也不构成业务通过后的奖励归因成立。F−ALNS为+6.006423U，不改变原判定。','',
        '## 费用分解（按三个搜索种子平均）','']
    lines+=table(['实例','臂','净效益U','品质损失U','距离km','制冷费U','车辆'],[[case,arm]+[score[k] for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')] for case,arms in final['per_case'].items() for arm,score in arms.items()])
    lines+=['','摘要保存距离km，逐单元距离费用原件尚未回收，不以缺失填0。最终完整五项业务分量和逐搜索种子数值须保留其原cell身份；本地matrix_status_144.csv仅13继承项有原值，新增131项标记为工作器报告完成但未回收，不能冒充逐单元本地核验。','', '## 原独立审计及训练身份','']
    lines+=table(['阶段','状态','唯一状态','路线','最大绝对差'],[[stage,v['audit']['status'],v['audit']['states'],v['audit']['routes'],v['audit']['max_absolute_error']] for stage,v in stages.items()])
    lines+=['','四头均达到唯一1024终点，32768条训练序列和327680次训练动作决策完成，运行数4、离线重建33802；前512和后512各2048次更新。F9100为原预指定单头，F9101用于训练重复；未集成、选最好种子或回退512。新增接入0、环境生成0，累计10次接入和1024环境只读继承。','',
        '1024检查点已由工作器导出并在最终比较前重载核对参数、Adam和RNG；文件仍在远端，未回收。骨干参数digest前后相同。原r201逐重建明细仍未知。','', '## 保存聚合分账','']
    lines+=table(['池','attempt02累计（含attempt01）','本次新增已存','累计已存','剩余'],[[k,oldq[k],q[k]-oldq[k],q[k],limits[k]-q[k]] for k in POOLS])
    lines+=['','以上是根账本差分，保存计数在保护上限内；新增费用未从环境、训练gzip、各次搜索及后处理记录独立重建，不能称全局额度已独立核验通过。','',
        f"失败逻辑槽位累计核心{q['logical_cells']['512_r101_4902_S9100']}，扣旧1329103后本次重试新增{q['logical_cells']['512_r101_4902_S9100']-1329103}。原13项不重跑、不重复合账；旧失败47.641672秒及全部费用保留。累计在线实际计时{l['online_core_accounted_s']:.6f}/8700秒，累计启动145/145，完成有效目标仍144。",'',
        '## 回收失败与证据缺口','',
        '数值退出后，复用的回收函数读取远端workspace/payload_manifest.json；实际短根是w，因此在生成归档前触发FileNotFoundError。按授权停止，未修复或重跑该入口，未再启动任何数值工作。原始错误见transport_failure.log。','',
        '失败保存只首次下载了现存completion、continuation_origin、两阶段summary、locked_1024及三份退出/时间文件，保存在failure_preservation。自有Python工作器和tmux已退出。完整history、候选、训练gzip、检查点、计时和资源原件仍在远端'+REMOTE+'，没有删除或覆盖。','',
        '完整压缩包、全部原件下载身份、运行后源码身份、逐单元新增费用闭合及本地1/10/60秒端点明细均未完成；缺失保持未知，不填0。实际报告器未运行，避免把未回收资产当作存在。本文件仅为失败交付，不恢复数值工作或完成旧回收入口。','',
        '## 时间、资源与冻结','']
    lines+=table(['项','秒'],[['本次实际开工至失败报告',active],['累计端到端上界',account['cumulative_time_charges']['end_to_end_upper_s']],['累计实施上界',account['cumulative_time_charges']['implementation_upper_s']],['累计收尾/回收/报告上界',post_upper],['累计GPU上界',gpu_upper],['工作器未分类控制/保存开销',unclassified]])
    lines+=['','实施仅计开工至工作器开始；新在线时间未重复计实施或报告。工作器残余控制/保存开销的精确阶段拆分未知，分别保守扣加载和收尾上界，不相加冒充墙钟。历史3600秒审阅、600秒指导端核对及attempt03—05成本只扣一次；完整历史账本副本见historical_accounting_lineage.json。','',
        '实际资源绑定：`'+json.dumps(p['runtime'])+'`。原数值过程使用单CPU/线程1、共享5090及原准入；资源峰值记录尚未完整回收，保持未知。','',
        '本次计时权威是execution.json中的development_resume.active_start_utc及由其绑定的新截止。根部旧budget_start_utc/continuation属于继承身份，不用于本次预算计算。','',
        '实际入口和原命令见locked_transport.json、job.sh、execution.json；新源码在payload.zip与_ts06。准备两阶段退出码回归通过，实际check-only返回PASS_DEVELOPMENT_ENTRY；这些启动前记录不能替代缺失的完整运行后回收核验。','',
        'METHOD_FINAL、12份原终点、基础16/5/4/4及全部旧STOP保持。此批仅为历史可见fold0/train条件记录，不作正式泛化或显著性主张。正式测试、outer-test、CPU资格与108项统一比较关闭，六对比方法不改，监控PAUSED，无提交推送；整体优化目标保持。']
    (A/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    notice='> **终端序列策略attempt06：整体NOT_COMPLETE，数值COMPLETE。** 实际两阶段入口与退出码传播通过，单次启动完成开发72/72、最终72/72、4096更新；累计145次启动、32768训练序列、327680训练动作，全部独立路线审计由工作器报告通过。最终F−B −10.694624U、改善1/4、最差−40.804117U，两训练种子均值均负，工作器原判定STOP_TERMINAL_SEQUENCE_POLICY_RULE；F−S +765.035472U、F−ALNS +6.006423U不改变业务门槛。回收函数固定workspace而实际为w，归档前失败；未修复重试，仅保存现存根账本和摘要。完整原件仍在远端，费用逐记录重建与完整回收未完成，不把整体交付标COMPLETE。历史原件、METHOD_FINAL、12终点及旧STOP保持，正式测试关闭、监控PAUSED，无提交推送。[失败交付](results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt06/RESULTS.md)。\n\n'
    (A/'status_notice.md').write_text(notice,encoding='utf-8')
    state=next(x for x in E.glob('*.md') if x.name.encode('unicode_escape')==b'\\u9879\\u76ee\\u5f53\\u524d\\u72b6\\u6001.md')
    state.write_bytes(notice.encode('utf-8')+state.read_bytes())
    print(json.dumps(dict(status='NOT_COMPLETE_DELIVERY',numerical_status='COMPLETE',worker_decision=completion['decision'],new_receipt_reconstruction=None,
        active_seconds=active,post_upper_seconds=post_upper,phase_bounds=account['time_bounds'])))

if __name__=='__main__':main()
