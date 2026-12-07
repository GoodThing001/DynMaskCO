"""Summarize the stopped continuation from recovered records only."""
import csv
import datetime as dt
import json
from pathlib import Path

E=Path(__file__).resolve().parents[1]
A=E/'results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt02'
RAW=A/'remote/outputs'
HEADS=('F9100','F9101','S9100','S9101')
POOLS=('prep_strict','core_strict','post_closing_strict','independent','total','forward_attempts')

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def rows(path):
    if not path.is_file():return []
    with path.open(encoding='utf-8') as stream:return [json.loads(line) for line in stream]
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def csvfile(path,records):
    if not records:return
    fields=list(dict.fromkeys(k for r in records for k in r))
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(records)
def fmt(value):return '未知' if value is None else f'{value:.6f}' if isinstance(value,float) else str(value)
def table(headers,records):
    return ['|'+'|'.join(headers)+'|','|'+'|'.join('---' for _ in headers)+'|']+['|'+'|'.join(fmt(v) for v in row)+'|' for row in records]

def main():
    plan=read(A/'execution.json');completion=read(RAW/'completion.json')
    origin=read(RAW/'continuation_origin.json');summary=read(A/'continuation_report/summary.json')
    quota=completion['quota'];ledger=completion['ledger'];old=origin['historical_quota']
    historical=origin['historical_budget'];oldledger=origin['historical_ledger'] if 'historical_ledger' in origin else read(A/'plan_workspace/inherited/completion.json')['ledger']
    now=dt.datetime.now(dt.timezone.utc);active=(now-dt.datetime.fromisoformat(plan['continuation']['active_start_utc'])).total_seconds()
    review=plan['continuation']['engineering_review_upper_s'];end_to_end=historical['end_to_end_s']+review+active
    implementation_upper=historical['implementation_integration_upper_s']+review+active
    post_upper=historical['post_recovery_report_upper_s']+active
    gpu_upper=historical['GPU_upper_s']+ledger['GPU_allocated_seconds']-oldledger['GPU_allocated_seconds']
    limits=plan['limits'];pool_limits={k:limits['forwards' if k=='forward_attempts' else k] for k in POOLS}
    capacity=rows(RAW/'capacity.jsonl');resources=rows(RAW/'shared_resources.jsonl')
    peak_rss=max((r['rss_bytes'] for r in capacity),default=None)
    output_bytes=sum(p.stat().st_size for p in RAW.rglob('*') if p.is_file())
    admission=rows(RAW/'admission.jsonl');session=read(A/'session_closed.json')
    checks={k:quota[k]<=pool_limits[k] for k in POOLS}
    checks.update(end_to_end=end_to_end<=limits['end_to_end_s'],implementation_upper=implementation_upper<=limits['implementation_s'],
        post_upper=post_upper<=limits['post_s'],load=ledger['load_seconds']<=limits['load_s'],wait=ledger['resource_wait_seconds']<=limits['wait_s'],
        environment=ledger['environment_seconds']<=limits['environment_s'],training=ledger['training_seconds']<=limits['training_s'],
        GPU_upper=gpu_upper<=limits['GPU_s'],sampled_RSS=peak_rss is not None and peak_rss<=limits['RSS_gib']*2**30,
        output=output_bytes<=limits['output_gib']*2**30,per_rebuild=quota['max_rebuild_strict']<=limits['rebuild_strict'],
        per_cell=all(v<=limits['cell_core_strict'] for v in quota['logical_cells'].values()),
        download=read(A/'download_verification.json')['status']=='PASS',source_identity=read(A/'remote/postrun_identity.json')['status']=='PASS',
        owned_session_ended=not session['tmux_present'] and not session['owned_workers'])
    records=[];endpoints=[];details=[];totals={};timings={};failed=[]
    for panel,cells in plan['locked_matrices'].items():
        for cell in cells:
            path=RAW/panel/'cells'/(cell['id']+'.json');r=read(path) if path.is_file() else None
            valid=bool(r and not r.get('failure') and r.get('selected_incumbent_in_budget'))
            status='VALID_60S' if valid else 'FAILED_NOT_A_60S_RESULT' if r else 'NOT_STARTED'
            score=r['final'] if valid else {}
            row=dict(panel=panel,id=cell['id'],case=cell['case'],seed=cell['seed'],arm=cell['arm'],status=status)
            for key in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles'):row[key]=score.get(key)
            row['distance_cost_U']=score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U'] if score else None
            row['iterations']=r['iterations'] if valid else None
            row['throughput_iterations_s']=r['iterations']/60 if valid else None
            row['elapsed_search_s']=r['timing']['search_finished_s'] if r else None
            records.append(row)
            for endpoint in ('1','10','60'):
                value=r.get('anytime',{}).get(endpoint,{}) if valid else {}
                incumbent=value.get('incumbent')
                endpoints.append(dict(panel=panel,id=cell['id'],status=status,endpoint_s=endpoint,
                    incumbent_elapsed_s=incumbent['elapsed_s'] if incumbent else None,
                    net_benefit_U=incumbent['score']['net_benefit_U'] if incumbent else None))
            if r:
                if not valid:failed.append(dict(id=cell['id'],failure=r['failure'],timing=r['timing'],counts=r['counts'],quota=r['quota']))
                details.append(dict(id=cell['id'],status=status,counts=r['counts'],phase_seconds=r['phase_seconds']))
                for k,v in r['counts'].items():totals[k]=totals.get(k,0)+v
                for k,v in r['phase_seconds'].items():timings[k]=timings.get(k,0)+v
    csvfile(A/'matrix_status_144.csv',records);csvfile(A/'audited_endpoints_1_10_60.csv',endpoints)
    write(A/'online_counts_and_timing.json',dict(cells=details,all_started_cells_including_failed=dict(counts=totals,phase_seconds=timings)))
    train_costs=rows(RAW/'training_costs.jsonl');training=[]
    for head in HEADS:
        receipts=[r for r in train_costs if r['head']==head]
        updates=rows(RAW/'training'/(head+'_updates.jsonl'));last=updates[-1] if updates else None
        counts={};seconds={}
        for receipt in receipts:
            for k,v in receipt['counts'].items():counts[k]=counts.get(k,0)+v
            for k,v in receipt['phase_seconds'].items():seconds[k]=seconds.get(k,0)+v
        training.append(dict(head=head,condition=head[0],training_seed=int(head[1:]),updates=last['update'] if last else None,
            policy_sequences=8*len(updates),action_decisions=counts.get('policy_action_decisions'),actions_deviating_B=counts.get('actions_deviating_B'),
            support_size_sum=counts.get('action_support_size_sum'),last_loss=last['loss'] if last else None,
            last_gradient_norm=last['gradient_norm'] if last else None,counts=counts,phase_seconds=seconds,
            checkpoint_512=str(RAW/'checkpoints/512'/(head+'.npz')),checkpoint_1024=None))
    write(A/'training_and_checkpoint_summary.json',training)
    accounting=dict(status='PASS_SAVED_AGGREGATE_ACCOUNTING',research_status='NOT_COMPLETE',delivered_utc=now.isoformat(),
        historical_pools={k:old[k] for k in POOLS},new_pools={k:quota[k]-old[k] for k in POOLS},
        cumulative_pools={k:quota[k] for k in POOLS},remaining={k:pool_limits[k]-quota[k] for k in POOLS},ledger=ledger,operations=quota['operations'],
        original_per_rebuild_gap_preserved=True,full_new_receipt_reconstruction=None,
        historical_end_to_end_s=historical['end_to_end_s'],engineering_review_upper_s=review,new_active_s=active,
        end_to_end_upper_s=end_to_end,implementation_upper_s=implementation_upper,post_recovery_report_upper_s=post_upper,
        GPU_recorded_cumulative_s=ledger['GPU_allocated_seconds'],GPU_conservative_upper_s=gpu_upper,
        sampled_tree_RSS_peak_bytes=peak_rss,output_bytes=output_bytes,checks=checks,session=session,
        external_stop=read(A/'external_stop_reason.json'),failed_cells=failed,
        approval_interval_wall_s=(dt.datetime.fromisoformat(plan['continuation']['active_start_utc'])-dt.datetime.fromisoformat(historical['delivered_utc'])).total_seconds(),
        approval_interval_nonworking_pause_s=None,
        approval_interval_note='Calendar gap only; exact nonworking pause was not separately recorded. The engineering review is charged separately at its authorized 3600-second upper bound.')
    write(A/'delivery_accounting.json',accounting)
    lines=['# 终端净效益驱动序列修复：attempt02停止汇总','',
        '**NOT_COMPLETE。开发有效13/72，最终0/72；未锁定1024步终点，不作最终方法效果或门槛判定。**','',
        '四头各完成512次更新，合计2048/4096；1024个环境和本次6次接入均完成。第14个开发单元在47.641672秒被受控停止，保留history和全部费用，不计入有效60秒槽位。','',
        '## 停止身份','',
        "本地只读元数据汇总查询对environment_plan.json列表调用.keys()，触发AttributeError。该查询未修改计划、数值模块或输出。按本次工程错误即停边界，执行端向唯一自有Python工作器发送SIGUSR1。原始工作器随后记录owned resource protection并退出1；该错误文字由外部退出信号产生，未观测到真实资源保护触限。停止信号前未发现工作器自身异常。",
        '', '首次停止控制查询同时匹配timeout父进程和Python进程，未发送信号；随后只向精确解释器的自有主进程发送一次SIGUSR1。未启动任何额外数值重试。后续单元未启动；源代码未作启动后修复。','',
        '## 矩阵与终点','']
    lines+=table(['阶段','计划','有效60秒','失败','未启动'],[['512开发',72,13,1,58],['1024最终',72,0,0,72]])
    lines+=['','缺失项保持未知。完整144项身份及费用分解见matrix_status_144.csv；失败轨迹没有作为成功成绩写入。开发尚不完整，未运行阶段整体独立后处理审计。最终F−B、F−S、F−ALNS及所有最终门槛均未判定。','', '## 数据角色、训练与接入','',
        '训练环境直接继承原44个源解及1024个mask计划，未重新抽取。来源为经济SWAP*开发B历史，四实例均为fold0/train；最终比较原件未进入环境池。每实例256个环境，按原计划执行一次H和B完整基线及独立审计。','',
        'r101继承原两次重建及已保存证明；本次按r201、rc101、rc201分别完成B/零残差策略各一次。四上下文证明为PASS_4_CONTEXTS_10_CUMULATIVE_REBUILDS。累计10次接入含历史r201两次消耗；旧r201缺失的证明和逐重建明细仍缺失，新证明不回填旧失败。','']
    lines+=table(['头','条件','训练种子','更新','完整训练序列','动作决策','偏离B动作','末次loss'],[[r['head'],r['condition'],r['training_seed'],r['updates'],r['policy_sequences'],r['action_decisions'],r['actions_deviating_B'],r['last_loss']] for r in training])
    lines+=['','共16384条已审计训练序列及163840次训练动作决策，训练运行4个；不是新增标签或训练为0。四个512检查点及Adam/RNG状态已保存，仅为中间阶段；不回退选版、不选最好训练种子，不形成候选交接。训练序列是重复访问固定环境的on-policy回报记录，不能当作独立实例。','',
        '## 有效开发单元原始结果','',
        '仅逐单元列示已完成成绩，不以部分矩阵计算方法均值。U为净效益；费用单位U。','']
    lines+=table(['单元','净效益','品质损失','距离费','制冷费','车辆'],[[r['id'],r['net_benefit_U'],r['quality_loss_value_U'],r['distance_cost_U'],r['refrigeration_cost_U'],r['used_vehicles']] for r in records if r['status']=='VALID_60S'])
    lines+=['','1/10/60秒已审计端点见audited_endpoints_1_10_60.csv；计数、有效迭代和吞吐见矩阵及online_counts_and_timing.json。已启动单元的完整候选、接受、B/策略重建、支持集、动作偏离和分项耗时均保留在各原始cell与候选日志。','', '## 累计请求与历史成本','']
    lines+=table(['池','历史已存','本次新增已存','累计已存','累计上限','剩余'],[[k,old[k],quota[k]-old[k],quota[k],pool_limits[k],pool_limits[k]-quota[k]] for k in POOLS])
    lines+=['','历史四次接入及失败消耗不退款。上述为保存的精确聚合计数；本批停止，报告器标记SAVED_AGGREGATE_ONLY，未声称完整新增费用逐记录独立重建通过。旧r201逐重建缺口保留；缺失没有填0。缓存和实际计算接口原始分类：`'+json.dumps(quota['operations'],ensure_ascii=False)+'`。','', '## 时间与资源','']
    lines+=table(['项目','秒/数量'],[['历史端到端',historical['end_to_end_s']],['工程审阅保守扣账',review],['本次实际开工至报告',active],['累计端到端上界',end_to_end],['实施/接入保守上界',implementation_upper],['收尾/回收/报告保守上界',post_upper],['加载累计',ledger['load_seconds']],['等待累计',ledger['resource_wait_seconds']],['环境准备',ledger['environment_seconds']],['训练累计',ledger['training_seconds']],['GPU累计记录',ledger['GPU_allocated_seconds']],['GPU保守上界',gpu_upper],['采样自有树RSS峰值MiB',peak_rss/2**20 if peak_rss is not None else None],['原始输出MiB',output_bytes/2**20]])
    lines+=['','实施与收尾均将本次全部实际时间保守计入，因此上界重叠；不相加作为实际墙钟。历史交付至本次开工的日历间隔单列于delivery_accounting.json，其中真正无作业暂停的精确长度未单独记录，保持未知；工程审阅3600秒另按授权扣账。本次实际工作从06:35:26 UTC计起。工程审阅不冒充CPU/GPU实耗，也未重复放入预启动分类。','',
        f"实际CPU{plan['runtime']['cpu']}、单线程，共享RTX5090 GPU{plan['runtime']['gpu_index']}（{plan['runtime']['gpu_uuid']}）；未改变其他任务或共享环境。GPU显存启动准入记录{admission[0]['gpu_free_mib'] if admission else None} MiB。资源采样不提供自有显存峰值，保持未知。请求、阶段、RSS、输出和退出身份核对见delivery_accounting.json；当前核对结果："+('均在保护内。' if all(checks.values()) else '存在未通过项，详见原件。'),'',
        '## 实际入口与原件','',
        '- 新计划：execution.json；继承原件：plan_workspace/inherited/。',
        '- 数值入口：远端workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/terminal_sequence_resume_worker.py，实际命令见job.sh。',
        '- 运输入口：tools/terminal_sequence_resume_transport.py；载荷payload.zip含117项登记，每ZIP成员唯一。',
        '- 新报告入口：prepared/terminal_sequence_resume_report.py --attempt 本attempt，输出continuation_report/；未运行旧报告器。',
        '- 回收：delivery.zip，122件下载身份PASS；117项载荷首尾一致；session_closed.json确认自有工作器及tmux结束。',
        '- 环境：remote/outputs/environments.jsonl及heats；训练：training/*.jsonl.gz、*_updates.jsonl；检查点：checkpoints/512/。',
        '- 候选/history/失败：remote/outputs/development512/；原始失败：remote/outputs/failure.log、completion.json、run.log。',
        '- 外部停止原因：external_stop_reason.json、stop_signal.json；历史attempt01原件只读保留。','',
        '## 冻结边界','',
        'METHOD_FINAL、原12份1440步终点、基础16/5/4/4及全部旧STOP保持。本专项没有完成预定最终比较，不形成新方法收益结论；整体MASKCO独立净效益改进目标仍保留。正式测试、outer-test、CPU资格及108项统一比较继续关闭，六对比方法保持，监控PAUSED，无提交或推送。']
    (A/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status='NOT_COMPLETE',valid_cells=summary['valid_cells'],checks=checks,end_to_end_upper_s=end_to_end)))

if __name__=='__main__':main()
