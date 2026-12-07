"""Reconstruct development continuation costs and publish UTF-8 result tables."""
import argparse
import csv
import datetime as dt
import gzip
import json
from pathlib import Path
from terminal_sequence_development_support import read,write,valid,jsonlines,incremental_cell_cost,HEADS,RETRY,HISTORY_TIME

POOLS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')

def sum_costs(costs):
    result={k:0 for k in POOLS}
    for row in costs:
        for k in POOLS:result[k]+=row[k]
    result['total']=sum(result[k] for k in POOLS[:4]);return result

def stream_costs(root):
    for name in HEADS:
        with gzip.open(root/'training'/(name+'.jsonl.gz'),'rt',encoding='utf-8') as stream:
            for line in stream:yield json.loads(line)['cost']

def inherited_costs(origin):
    proof=read(origin/'integration_equivalence.json')
    for row in proof['contexts'][1:]:yield row['baseline_cost'];yield row['policy_cost']
    for row in jsonlines(origin/'environments.jsonl'):yield row['cost']
    yield from stream_costs(origin)
    for path in sorted((origin/'development512/cells').glob('*.json')):yield incremental_cell_cost(read(path))

def new_costs(raw,origin):
    yield read(raw/'load_receipt.json')['cost']
    yield from stream_costs(raw)
    prior=read(origin/'completion.json')['quota']['logical_cells']
    for panel in ('development512','final1024'):
        for path in sorted((raw/panel/'cells').glob('*.json')):
            record=read(path);yield incremental_cell_cost(record,prior.get(record['id'],0))
    for row in jsonlines(raw/'postprocess_receipts.jsonl'):yield row['cost']

def check_reconstruction(base,cumulative,receipts):
    rebuilt=sum_costs(receipts)
    delta={k:cumulative[k]-base[k] for k in (*POOLS,'total')}
    if rebuilt!=delta:raise ValueError('receipt reconstruction differs: '+repr(dict(rebuilt=rebuilt,delta=delta)))
    return rebuilt

def csvfile(path,rows):
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)

def table(headers,rows):
    def f(v):return '未知' if v is None else f'{v:.6f}' if isinstance(v,float) else str(v)
    return ['|'+'|'.join(headers)+'|','|'+'|'.join('---' for _ in headers)+'|']+['|'+'|'.join(f(v) for v in row)+'|' for row in rows]

def report(attempt,origin):
    started=dt.datetime.now(dt.timezone.utc);raw=attempt/'remote/outputs';plan=read(attempt/'execution.json')
    completion=read(raw/'completion.json');old=read(origin/'completion.json');oldbase=read(origin/'continuation_origin.json')['historical_quota']
    old_rebuilt=check_reconstruction(oldbase,old['quota'],inherited_costs(origin))
    complete=completion['status']=='COMPLETE';new_rebuilt=check_reconstruction(old['quota'],completion['quota'],new_costs(raw,origin)) if complete else None
    rows=[];endpoints=[];attempts=[];summaries={};details=[]
    for panel,cells in plan['locked_matrices'].items():
        for cell in cells:
            inherited=cell['id'] in plan['development_resume']['inherited_valid_ids']
            path=(origin if inherited else raw)/panel/'cells'/(cell['id']+'.json')
            record=read(path) if path.is_file() else None;ok=bool(record and valid(record));score=record['final'] if ok else {}
            row=dict(panel=panel,id=cell['id'],case=cell['case'],seed=cell['seed'],arm=cell['arm'],
                attempt='attempt02' if inherited else 'attempt03',status='VALID_60S' if ok else 'FAILED' if record else 'NOT_STARTED')
            for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles'):row[k]=score.get(k)
            row['distance_cost_U']=(score['equivalent_loss_cost_U']-score['quality_loss_value_U']-score['refrigeration_cost_U']) if score else None
            row['iterations']=record['iterations'] if ok else None;row['throughput_iterations_s']=record['iterations']/60 if ok else None
            rows.append(row)
            for t in ('1','10','60'):
                event=record.get('anytime',{}).get(t,{}).get('incumbent') if ok else None
                endpoints.append(dict(id=cell['id'],attempt=row['attempt'],status=row['status'],endpoint_s=t,
                    audited_elapsed_s=event['elapsed_s'] if event else None,U=event['score']['net_benefit_U'] if event else None))
            if record and not inherited:
                attempts.append(dict(id=cell['id'],attempt='attempt03',status=row['status'],online_s=record['timing']['search_finished_s'],
                    prior_core=old['quota']['logical_cells'].get(cell['id'],0),**incremental_cell_cost(record,old['quota']['logical_cells'].get(cell['id'],0))))
            if record:details.append(dict(id=cell['id'],attempt=row['attempt'],counts=record['counts'],phase_seconds=record['phase_seconds']))
        summary=raw/panel/'summary.json'
        if summary.is_file():summaries[panel]=read(summary)
    for path in sorted((origin/'development512/cells').glob('*.json')):
        record=read(path);attempts.append(dict(id=record['id'],attempt='attempt02',status='VALID_60S' if valid(record) else 'HISTORICAL_FAILED',
            online_s=record['timing']['search_finished_s'],prior_core=0,**incremental_cell_cost(record)))
    if complete and (len(rows)!=144 or any(r['status']!='VALID_60S' for r in rows) or len(attempts)!=145):raise ValueError('complete matrix/attempt identity differs')
    if complete and (completion['ledger']['parameter_updates_complete'],completion['ledger']['training_sequences_audited'])!=(4096,32768):raise ValueError('complete training counters differ')
    csvfile(attempt/'matrix_status_144.csv',rows);csvfile(attempt/'search_attempts_145.csv',attempts);csvfile(attempt/'audited_endpoints_1_10_60.csv',endpoints)
    write(attempt/'online_counts_and_timing.json',details)
    train=[]
    for name in HEADS:
        costs=[r for r in jsonlines(origin/'training_costs.jsonl') if r['head']==name]
        costs += [r for r in jsonlines(raw/'training_costs.jsonl') if r['head']==name] if (raw/'training_costs.jsonl').is_file() else []
        train.append(dict(head=name,condition=name[0],training_seed=int(name[1:]),segments=costs,
            updates=max(r['reached'] for r in costs),checkpoint_512=str(origin/'checkpoints/512'/(name+'.npz')),
            checkpoint_1024=str(raw/'checkpoints/1024'/(name+'.npz')) if (raw/'checkpoints/1024'/(name+'.npz')).is_file() else None))
    write(attempt/'training_and_checkpoint_summary.json',train)
    q=completion['quota'];ledger=completion['ledger'];now=dt.datetime.now(dt.timezone.utc)
    active=(now-dt.datetime.fromisoformat(plan['development_resume']['active_start_utc'])).total_seconds()
    worker_end=dt.datetime.fromisoformat((attempt/'remote/finished_utc.txt').read_text().strip().replace('Z','+00:00'))
    post_new=ledger['post_seconds']-old['ledger']['post_seconds']+(now-worker_end).total_seconds()
    gpu_new=ledger['GPU_allocated_seconds']-old['ledger']['GPU_allocated_seconds']
    limits=plan['limits'];pool_limits={k:limits['forwards' if k=='forward_attempts' else k] for k in (*POOLS,'total')}
    checks={k:q[k]<=pool_limits[k] for k in (*POOLS,'total')}
    checks.update(end_to_end=active<=14400 and HISTORY_TIME['end_to_end_s']+active<=43200,
        implementation=HISTORY_TIME['implementation_s']+ledger['implementation_new_s']<=10800,
        post=HISTORY_TIME['post_s']+post_new<=5400,GPU=HISTORY_TIME['GPU_s']+gpu_new<=28800,
        load=ledger['load_seconds']<=1800,training=ledger['training_seconds']<=10800,wait=ledger['resource_wait_seconds']<=1800,
        online=ledger['online_core_accounted_s']<=8700 and not ledger['online_time_unknown'],starts=ledger['search_units_started']<=145,
        rebuild=ledger['offline_rebuilds_started']<=33802,per_rebuild=q['max_rebuild_strict']<=50000,
        per_cell=all(v<=30000000 for v in q['logical_cells'].values()),
        download=read(attempt/'download_verification.json')['status']=='PASS',source=read(attempt/'remote/postrun_identity.json')['status']=='PASS')
    decision=completion.get('decision') if complete and all(checks.values()) else None
    status='COMPLETE' if complete and all(checks.values()) else 'NOT_COMPLETE'
    account=dict(status='PASS_EXACT_RECORDED_SOURCES' if new_rebuilt is not None and all(checks.values()) else 'SAVED_AGGREGATE_ONLY',research_status=status,
        attempt01_saved_aggregate={k:oldbase[k] for k in (*POOLS,'total')},attempt02_cumulative={k:old['quota'][k] for k in (*POOLS,'total')},
        attempt02_reconstructed_increment=old_rebuilt,new_increment={k:q[k]-old['quota'][k] for k in (*POOLS,'total')},new_reconstructed_increment=new_rebuilt,
        cumulative={k:q[k] for k in (*POOLS,'total')},remaining={k:pool_limits[k]-q[k] for k in (*POOLS,'total')},
        historical_r201_per_rebuild_gap_preserved=True,all_historical_detail_complete=False,ledger=ledger,operations=q['operations'],checks=checks,
        active_start_utc=plan['development_resume']['active_start_utc'],delivered_utc=now.isoformat(),new_active_s=active,
        cumulative_end_to_end_upper_s=HISTORY_TIME['end_to_end_s']+active,cumulative_implementation_upper_s=HISTORY_TIME['implementation_s']+ledger['implementation_new_s'],
        cumulative_post_upper_s=HISTORY_TIME['post_s']+post_new,cumulative_GPU_upper_s=HISTORY_TIME['GPU_s']+gpu_new,
        report_seconds=(now-started).total_seconds(),historical_approval_pause_s=None)
    write(attempt/'delivery_accounting.json',account)
    value=dict(status=status,decision=decision,valid_cells=sum(r['status']=='VALID_60S' for r in rows),stages=summaries,accounting=account,
        inheritance=dict(valid_cells=13,environments=1024,training_sequences=16384,training_updates=2048,integration_rebuilds=10),error=completion.get('error'))
    write(attempt/'summary.json',value)
    lines=['# 终端序列策略开发阶段续接结果','', '**'+status+' / '+str(decision)+'**。有效目标'+str(value['valid_cells'])+'/144；继承13项，不重复计费。','',
        '## 两阶段同时间比较','']
    lines+=table(['阶段','有效/计划','F−B U','F−S U','F−ALNS U','F9100−B U','F9101−B U'],[[panel,str(sum(r['status']=='VALID_60S' and r['panel']==panel for r in rows))+'/72']+[summaries.get(panel,{}).get('means',{}).get(k) for k in ('F_B','F_S','F_ALNS','F9100_B','F9101_B')] for panel in plan['locked_matrices']])
    for panel,stage in summaries.items():
        lines+=['','### '+panel,'']
        lines+=table(['实例','F−B U','F−S U','F−ALNS U','F9100−B U','F9101−B U'],[[case]+[stage['differences'][k][case] for k in ('F_B','F_S','F_ALNS','F9100_B','F9101_B')] for case in ('r101','r201','rc101','rc201')])
        lines+=['']+table(['实例','臂','净效益U','品质损失U','距离费U','制冷费U','车辆'],[[case,arm,score['net_benefit_U'],score['quality_loss_value_U'],score['distance_km'],score['refrigeration_cost_U'],score['used_vehicles']] for case,arms in stage['per_case'].items() for arm,score in arms.items()])
        lines+=['','独立审计：`'+json.dumps(stage['audit'])+'`。']
    lines+=['','仅1024步最终矩阵判定；512不是可回退终点。每头平均三个搜索种子，再平均两个训练种子，最后四实例等权；B和ALNS不因训练头重复计数。F−B须≥25U、改善至少3/4、最差≥−25U、两个F种子均值各>0，且矩阵/审计/账本完整。业务通过后F−S须≥5U。F−ALNS单列，不改变门槛。','',
        '## 训练、来源和终点','',
        '原44个SWAP*开发B源解和1024个源解/mask/H/B环境只读继承，四实例均为历史可见fold0/train。接入累计10次，本次新增0；环境新增0。原16384条训练序列、163840次动作及2048更新继承。四头从各自512参数、Adam m/v和两条RNG继续513—1024，训练运行数保持4。','']
    lines+=table(['头','种子','条件','已达更新','512检查点','1024检查点'],[[r['head'],r['training_seed'],r['condition'],r['updates'],r['checkpoint_512'],r['checkpoint_1024']] for r in train])
    lines+=['','预指定交接单头F9100，F9101为训练随机性复现，不集成、不选最好种子。完整时累计32768条已审计训练序列、327680次训练动作、4096次参数更新；这些是重复环境上的训练回报记录，不能当作独立实例。','', '## 分账与失败成本','']
    lines+=table(['池','attempt01保存聚合','attempt02累计','本次新增','累计','剩余'],[[k,oldbase[k],old['quota'][k],q[k]-old['quota'][k],q[k],pool_limits[k]-q[k]] for k in (*POOLS,'total')])
    lines+=['','attempt02相对attempt01的环境、训练、6次接入及14次搜索费用已按原记录重建。本次完整时继续按加载预热、后半程训练、131次新增搜索和两次阶段独立后处理重建。原13项不再次入账；重试的逻辑core先扣旧1329103，再与新事件计数核对。旧失败的47.641672秒、1329103核心请求、2064独立复算、1468前向及37次收尾严格均保留。','',
        'attempt01旧r201逐重建明细仍未知；保存聚合3723作为起点，不能宣称历史全部细账完整。新重建核对层级：'+account['status']+'。全部145次尝试见search_attempts_145.csv；缺失留空，不填0。','', '## 耗时、资源及身份','']
    lines+=table(['项','秒'],[['本次开工至报告',active],['累计端到端上界',account['cumulative_end_to_end_upper_s']],['累计实施上界',account['cumulative_implementation_upper_s']],['累计收尾/回收/报告上界',account['cumulative_post_upper_s']],['累计GPU上界',account['cumulative_GPU_upper_s']],['累计加载',ledger['load_seconds']],['累计训练',ledger['training_seconds']],['累计在线核心实际计时',ledger['online_core_accounted_s']]])
    lines+=['','新增实施只计开工至工作器开始；新增报告仅计单元收尾、阶段后处理和工作器退出后回收/报告，未把在线运行再次计入实施或报告。历史3600秒审阅不重复扣。历史真正无作业暂停长度未知；本次采用新绝对UTC和4小时保护。','',
        '实际运行资源：`'+json.dumps(plan['runtime'])+'`。单CPU、线程1，共享RTX5090。显存启动准入、共享负载、树RSS、输出与自有会话退出见原始admission/shared_resources/capacity和session_closed记录。','',
        '144项逐搜索种子结果及费用分解见matrix_status_144.csv；1/10/60秒已审计端点见audited_endpoints_1_10_60.csv；B/策略重建、动作偏离、支持集、接受、有效迭代/吞吐及骨干/特征/策略/精评/审计/输出计时见online_counts_and_timing.json、各cell和training_and_checkpoint_summary.json。','',
        '## 原件与冻结','',
        '新入口terminal_sequence_development_worker.py，报告入口terminal_sequence_development_report.py，实际命令见job.sh，计划见execution.json。payload.zip保留attempt02数值依赖；继承13项的原attempt/硬件/负载身份见阶段provenance.json。attempt01/02仍NOT_COMPLETE，原外部SIGUSR1不改写为真实资源触限。','',
        'METHOD_FINAL、12终点、基础16/5/4/4和全部旧STOP保持；本结果仅为历史train条件开发证据，不作正式泛化或显著性主张。正式测试、outer-test、CPU资格、108项比较关闭，六对比方法不改，监控PAUSED，不提交、不推送。']
    (attempt/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=status,valid_cells=value['valid_cells'],decision=decision,report_seconds=account['report_seconds'])))
    return value

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',type=Path,required=True);parser.add_argument('--origin',type=Path,required=True)
    args=parser.parse_args();report(args.attempt,args.origin)
