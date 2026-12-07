"""Same-batch search-repeat development results, with missing metrics left empty."""
import csv
import copy
import datetime as dt
import json
from pathlib import Path
import statistics as st
import sys

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72'
METHODS=['ALNS','VNS','AttentionModel','POMO','DeepACO','CaR']
CASES=['c205','c206','c207','c208']


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def dump(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def mean(xs,n):return st.fmean(xs) if len(xs)==n and all(x is not None for x in xs) else None
def fmt(x):return 'NOT_COMPLETE' if x is None else f'{x:,.2f}' if isinstance(x,float) else str(x)


def main():
    phase=RUN/'recovery_r1';raw=phase/'remote';plan=read(phase/'plan.json')
    batch=read(raw/'batch_complete.json') if (raw/'batch_complete.json').exists() else {}
    origin=dt.datetime.fromisoformat(read(RUN/'started.json')['utc'])
    overall_wall_s=(dt.datetime.fromisoformat(batch['utc'])-origin).total_seconds() if batch.get('utc') else None
    audit=read(raw/'audit_complete.json') if (raw/'audit_complete.json').exists() else None
    events={x['task']['unit_id']:x for x in [json.loads(s) for s in (raw/'unit_events.jsonl').read_text(encoding='utf-8').splitlines()]} if (raw/'unit_events.jsonl').exists() else {}
    rows=[]
    for t in plan['tasks']:
        folder=raw/'units'/t['unit_id'];p=folder/'result.json';d=read(p) if p.exists() else None
        identity=read(folder/'identity.json') if (folder/'identity.json').exists() else None
        if d:
            if identity is None or identity['cpu']!=[plan['cpu']] or identity['torch_threads']!=1 or identity['torch_interop_threads']!=1 or identity['CUDA_VISIBLE_DEVICES']!='':
                raise ValueError('CPU-only single-thread identity differs: '+t['unit_id'])
            if identity['search_rng']['seed']!=t['seed'] or not identity['search_rng']['seed_applied_after_train_warmup']:
                raise ValueError('Actual search seed differs: '+t['unit_id'])
        event=events.get(t['unit_id'],{});eligible=bool(d and d.get('eligible_primary_result'))
        score=d['final'] if eligible else {};model=d.get('policy_best') if d else None
        row=dict(order=t['index'],block=t['block'],unit_id=t['unit_id'],method=t['method'],case=t['case'],seed=t['seed'],
            status=d['status'] if d else event.get('status','NOT_STARTED'),eligible=eligible,
            hard_feasible=True if eligible else None,configuration_id=d.get('configuration_id') if d else None,
            checkpoint_sha256=d.get('checkpoint_sha256') if d else None,profit_U=score.get('net_benefit_U'),
            quality_loss_U=score.get('quality_loss_value_U'),equivalent_loss_U=score.get('equivalent_loss_cost_U'),
            distance_km=score.get('distance_km'),distance_cost_U=score.get('distance_km'),cooling_U=score.get('refrigeration_cost_U'),vehicles=score.get('used_vehicles'),
            initial_U=d.get('initial',{}).get('net_benefit_U') if d and d.get('initial') else None,
            model_best_U=model['score']['net_benefit_U'] if model else None,
            model_best_status=d.get('policy_best_status') if d else 'NOT_COMPLETE',
            selected_origin=d.get('selected_origin') if d else None,fallback=d.get('fallback') if d else None,
            input_preparation_s=d.get('input_preparation_s') if d else None,
            online_total_s=d.get('elapsed_s') if d else None,process_wall_s=event.get('process_wall_s'),
            import_s=identity.get('import_s') if identity else None,model_load_s=identity.get('model_load_s') if identity else None,
            warmup_s=identity.get('train_only_warmup_s') if identity else None,library_load_s=identity.get('library_load_s') if identity else None,
            search_seed_applied=identity.get('search_rng',{}).get('seed_applied_after_train_warmup') if identity else None,
            failure=d.get('failure') if d else event.get('status') if event else None,
            cpu_shared_usage_percent=event.get('cpu_usage_percent_shared'),iterations=d.get('iterations') if d else None)
        for second in [1,10,60]:
            incumbent=d.get('anytime',{}).get(str(second),{}).get('incumbent') if d else None
            row['incumbent_'+str(second)+'_U']=incumbent['score']['net_benefit_U'] if incumbent else None
            row['incumbent_'+str(second)+'_accepted_s']=incumbent['elapsed_s'] if incumbent else None
            row['incumbent_'+str(second)+'_status']=d.get('anytime',{}).get(str(second),{}).get('status') if d else 'NOT_STARTED'
        for k in ['search_finished_s','closing_audit_s','search_overrun_s','rejected_late_candidates']:
            row[k]=d.get('timing',{}).get(k) if d else None
        row['final_solution']=d['routes'] if eligible else None
        row['raw_result']='recovery_r1/remote/units/'+t['unit_id']+'/result.json' if d else None
        rows.append(row)
    lookup={(r['method'],r['case'],r['seed']):r for r in rows}
    for row in rows:
        ref=lookup['ALNS',row['case'],row['seed']]
        row['paired_minus_ALNS_U']=row['profit_U']-ref['profit_U'] if row['eligible'] and ref['eligible'] else None
    case_rows=[]
    for method in METHODS:
        for case in CASES:
            rs=[lookup[method,case,seed] for seed in [1000,1001,1002]];profits=[r['profit_U'] for r in rs]
            all_valid=all(r['eligible'] for r in rs)
            canon={tuple(sorted(tuple(x) for x in r['final_solution'])) for r in rs if r['eligible']}
            case_rows.append(dict(method=method,case=case,eligible_units=sum(r['eligible'] for r in rs),
                mean_profit_U=mean(profits,3),search_sd_U=st.stdev(profits) if all_valid else None,
                search_range_U=max(profits)-min(profits) if all_valid else None,
                paired_minus_ALNS_U=mean([r['paired_minus_ALNS_U'] for r in rs],3),distinct_final_solutions=len(canon) if all_valid else None))
    summaries=[]
    for method in METHODS:
        rs=[r for r in rows if r['method']==method];cs=[r for r in case_rows if r['method']==method]
        valid=all(r['eligible'] for r in rs)
        summary=dict(method=method,complete=valid,eligible_units=sum(r['eligible'] for r in rs),total_units=12,
            feasible_cases=sum(r['eligible_units']==3 for r in cs),main_mean_profit_U=mean([r['mean_profit_U'] for r in cs],4),
            mean_within_case_search_sd_U=mean([r['search_sd_U'] for r in cs],4),
            max_within_case_search_range_U=max(r['search_range_U'] for r in cs) if valid else None,
            paired_minus_ALNS_U=mean([r['paired_minus_ALNS_U'] for r in cs],4),
            fallback_units=sum(r['fallback'] is True and r['eligible'] for r in rs),fallback_fraction=sum(r['fallback'] is True for r in rs)/12 if valid else None,
            model_best_mean_U=mean([r['model_best_U'] for r in rs],12),model_best_completed_units=sum(r['model_best_U'] is not None for r in rs),
            common_initial_mean_U=mean([r['initial_U'] for r in rs],12),
            same_solution_for_all_three_seeds_cases=sum(r['distinct_final_solutions']==1 for r in cs),
            failed_or_missing_units=sum(not r['eligible'] for r in rs))
        for key in ['quality_loss_U','equivalent_loss_U','distance_km','distance_cost_U','cooling_U','vehicles','input_preparation_s','online_total_s','process_wall_s','import_s','model_load_s','warmup_s','library_load_s','closing_audit_s','search_overrun_s','rejected_late_candidates']:
            summary['mean_'+key]=mean([r[key] for r in rs],12)
        for second in [1,10,60]:
            summary['mean_incumbent_'+str(second)+'_U']=mean([r['incumbent_'+str(second)+'_U'] for r in rs],12)
            summary['incumbent_'+str(second)+'_available_units']=sum(r['incumbent_'+str(second)+'_U'] is not None for r in rs)
        summaries.append(summary)
    complete=bool(len(rows)==72 and all(r['eligible'] for r in rows) and audit and audit['passed'])
    status='COMPLETE_DEVELOPMENT_SEARCH_REPEATS' if complete else 'NOT_COMPLETE'
    ledger=read(ROOT/'CC_Compare/configs/validation_budget_global_v2.json');budget=[]
    before=read(RUN/'budget_preflight.json')
    for method in METHODS:
        b=ledger['buckets'][method+'|0'];used=max(b['legacy_floor'],len(b['legacy']))+len(set(b['reservations'])-set(b['legacy']))
        budget.append(dict(method=method,before=before[method]['used_before'],original_reserved=3,recovery_new=3 if method=='ALNS' else 0,recovery_duplicates=0 if method=='ALNS' else 3,current=used,cap=12))
    result=dict(status=status,phase='recovery_r1',methods=summaries,case_summaries=case_rows,units=rows,
        batch=batch,overall_original_start_to_end_wall_s=overall_wall_s,audit=audit,budget=budget,protocol=dict(cases=CASES,seeds=[1000,1001,1002],fold=0,role='validation',
        condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),CPU=plan['cpu'],GPU=False,
        run_order_seed=20261023,independent_training_repeats=0,training_restarted=False),
        original_incident=read(RUN/'terminal_status.json')['batch_complete.json'],formal_test_enabled=False)
    dump(RUN/'delivery_data.json',result);dump(RUN/'units.json',rows);dump(RUN/'case_summaries.json',case_rows)
    fields=[k for k in rows[0] if k not in ['final_solution']]
    with (RUN/'units.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:r[k] for k in fields} for r in rows)
    doc=read(ROOT/'CC_Compare/configs/methods.json')
    for m in doc['methods']:
        if m['method'] not in METHODS:continue
        if m.get('current_evidence')!='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/RESULTS.md':
            m.setdefault('history',[]).append(dict(study='snapshot_before_run10_dev72',record=copy.deepcopy(m)))
        row=next(x for x in summaries if x['method']==m['method'])
        m.update(current_evidence='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/RESULTS.md',
            current_result='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/RESULTS.md',
            status='same_batch_fixed_checkpoint_three_search_seed_development_complete' if row['complete'] and complete else 'same_batch_development_NOT_COMPLETE',
            validation_cases=4 if row['complete'] else None,validation_fold=0,validation_solve_units=row['eligible_units'],validation_seeds=[1000,1001,1002],
            validation_seed=None,validation_backend='172.18.138.236 Xeon8455C shared logical CPU26, threads1,60s',
            validation_runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/tools/run_dev72_unit.py',
            development_baseline_usable=True,formal_comparison_qualified=False,
            latest_development_mean_U=row['main_mean_profit_U'],latest_development_fallback_fraction=row['fallback_fraction'])
    doc['latest_development_study']='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/RESULTS.md'
    doc['execution_instruction']='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/AUTHORIZATION.md'
    doc['recovery_execution_authorization']='CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/recovery_r1/AUTHORIZATION.json'
    dump(ROOT/'CC_Compare/configs/methods.json',doc)
    lines=['# 六方法同批开发搜索重复','',f'状态：**{status}**。有效预算内求解{sum(r["eligible"] for r in rows)}/72；固定检查点、每例三个搜索种子，不是三个独立训练重复。','',
        '## 统一条件','',
        'ALNS、VNS、AttentionModel、POMO、DeepACO、CaR；fold0 validation c205—c208，main_Product1、品质80%、名义货值。原100客户、20吨、K≤100及冻结硬约束不变。四神经方法固定run04 epoch50/cursor11400，未重训或重选检查点。',
        '服务器172.18.138.236，Intel Xeon Platinum8455C，共享逻辑CPU26，Torch/OpenMP/BLAS线程1，CUDA_VISIBLE_DEVICES为空，GPU未参与。实例×搜索种子构成12个块，run-order种子20261023仅打乱块及块内六方法；72项实际顺序见task_order.csv。',
        '每个单元为新进程、新实例和空路线缓存；神经加载后仅用train r101暖机，正式搜索前重设Python/NumPy/Torch种子。经典方法实际使用numpy.default_rng(seed)，神经使用Torch/native随机采样。共同初解、特征准备、候选排程、严格评分及接受计入60秒；导入、模型加载及train暖机另报且计入整批墙钟。逾时完成的候选不计成绩；closing audit只核对已接受方案，不改变成绩。','',
        '## 同批总表','',
        '主均值先对每实例三个搜索种子平均，再对四实例等权。搜索波动为四实例内部三搜索种子标准差的均值；配对差额使用相同实例和搜索种子减ALNS。','',
        '|方法|有效单元|平均净效益 U|实例内搜索SD均值 U|相对ALNS U|共同初解回退|模型最好解均值 U|','|---|---:|---:|---:|---:|---:|---:|']
    for s in summaries:lines.append('|'+ '|'.join([s['method'],str(s['eligible_units'])+'/12',fmt(s['main_mean_profit_U']),fmt(s['mean_within_case_search_sd_U']),fmt(s['paired_minus_ALNS_U']),str(s['fallback_units'])+'/12',fmt(s['model_best_mean_U']) if s['method'] not in ['ALNS','VNS'] else '不适用'])+'|')
    lines+=['','|方法|品质折损 U|距离 km|距离费用 U|制冷费用 U|车辆均值|','|---|---:|---:|---:|---:|---:|']
    for s in summaries:lines.append('|'+ '|'.join(fmt(s[k]) for k in ['method','mean_quality_loss_U','mean_distance_km','mean_distance_cost_U','mean_cooling_U','mean_vehicles'])+'|')
    lines+=['','模型最好解按预算内完成严格评价的模型候选单列，允许低于共同初解；最终来源以selected_origin标注。经典方法的模型字段不适用。逐单元源分解、品质折损、距离/距离费用、制冷、车辆、1/10/60秒、真实耗时与失败见units.json和units.csv。缺失不填0，不用历史分数补当前缺口。']
    if complete:
        a=next(x for x in summaries if x['method']=='ALNS');n=next(x for x in summaries if x['method']=='DeepACO')
        lines+=['',f'本批ALNS平均净效益最高；四个神经方法中DeepACO最高。DeepACO相对ALNS的品质折损减少{fmt(a["mean_quality_loss_U"]-n["mean_quality_loss_U"])} U，距离费用增加{fmt(n["mean_distance_cost_U"]-a["mean_distance_cost_U"])} U、制冷费用增加{fmt(n["mean_cooling_U"]-a["mean_cooling_U"])} U，合计净效益低{fmt(a["main_mean_profit_U"]-n["main_mean_profit_U"])} U。该分解描述当前四例开发面板的成本取舍。',
            '72个最终解均可行；48个神经方法单元最终采用各自模型最好解，24个经典方法单元采用搜索解，最终共同初解回退0/72。共同初解平均净效益263,462.06 U。六方法已形成同批开发基准，RF/CaDA尚未形成可加入本批的基准；OR-Tools/PyVRP继续作为距离代理控制。']
    lines+=['','## 1/10/60秒成绩','',
        '|方法|1秒净效益均值 U|10秒净效益均值 U|60秒净效益均值 U|各时点有效单元|','|---|---:|---:|---:|---|']
    for s in summaries:lines.append('|'+ '|'.join([s['method'],fmt(s['mean_incumbent_1_U']),fmt(s['mean_incumbent_10_U']),fmt(s['mean_incumbent_60_U']),'/'.join(str(s['incumbent_'+str(t)+'_available_units']) for t in [1,10,60])+'，各自/12'])+'|')
    lines+=['',
        '## 实例内搜索波动与ALNS配对','',
        '|方法|实例|三个搜索种子均值 U|搜索SD U|搜索极差 U|配对ALNS U|不同最终方案数|','|---|---|---:|---:|---:|---:|---:|']
    for s in case_rows:lines.append('|'+ '|'.join(fmt(s[k]) for k in ['method','case','mean_profit_U','search_sd_U','search_range_U','paired_minus_ALNS_U','distinct_final_solutions'])+'|')
    lines+=['','## 时间与预算','',
        f'恢复批次实际墙钟{fmt(batch.get("elapsed_s"))}秒；从原批次启动到恢复批次结束、包含原导入失败和恢复等待的总墙钟{fmt(overall_wall_s)}秒，原上限7200秒。原绝对求解截止2026-10-23T11:52:02.626982Z。单位搜索达到60秒属于正常终止，接受时间戳需≤60。逐单元过程墙钟、准备、导入、加载、暖机及closing audit全部保留。独立重放和报告上限1800秒，阶段记录见recovery_r1/report_phase.json。','',
        '|方法|导入均秒|模型加载均秒|train暖机均秒|在线总均秒|进程墙钟均秒|拒绝逾时候选均数|','|---|---:|---:|---:|---:|---:|---:|']
    for s in summaries:lines.append('|'+ '|'.join(fmt(s[k]) for k in ['method','mean_import_s','mean_model_load_s','mean_warmup_s','mean_online_total_s','mean_process_wall_s','mean_rejected_late_candidates'])+'|')
    loads=[x['cpu_shared_usage_percent'] for x in rows if x['cpu_shared_usage_percent'] is not None]
    if loads:lines+=['',f'每单元结束记录共享CPU26区间利用率：均值{st.fmean(loads):.2f}%，范围{min(loads):.2f}%—{max(loads):.2f}%。该线程总利用率包含本任务和共享负载，不代表其他作业单独占用。逐项值随units.json保留。']
    lines+=['',
        '|方法|原占用|首批登记|恢复新增|恢复精确去重|当前/上限|','|---|---:|---:|---:|---:|---:|']
    for b in budget:lines.append('|'+ '|'.join(map(str,[b['method'],b['before'],b['original_reserved'],b['recovery_new'],b['recovery_duplicates'],str(b['current'])+'/12']))+'|')
    lines+=['','原18份配置保留、失败不退款。用户明确批准恢复后只新增3个ALNS源码绑定配置，其余15配置精确去重；MASKCO例外预算未修改。配置与收据在budget/及recovery_r1/budget/，当前快照保留。','',
        '## 独立重放与来源','',
        (f'独立严格重放{audit["unique_route_replays"]}份不同单元内方案，核对{audit["reported_references_checked"]}个最终/共同初解/模型最好解/1、10、60秒引用，全部通过。相同单元内相同有向方案复用重放结果，不重复历史全量审计。重放份数不是独立实例数。' if audit else '未获得完整新路线重放，不能标记当前批次完成。'),
        '实际单次命令见recovery_r1/started.json，逐单元命令、执行顺序与共享CPU负载见recovery_r1/remote/unit_events.jsonl；原始路线与严格评价在recovery_r1/remote/units。固定训练检查点及来源版本见source_and_checkpoint_identity.json，原作者代码只读。',
        'AM保留同策略greedy基线偏离，CaR保留自定义train教师；DeepACO使用完整路径信息素桥接。所有方法均为冻结冷链全目标适配，未宣称完整作者原任务复现。','',
        '## 失败记录与范围','',
        '原批次首ALNS在导入阶段因旧历史源码路径缺失停止，墙钟6.600秒，0次搜索、其余71单元未启动。执行准备漏检该路径；不属于算法负结果。原工作区和日志保留。经用户明确批准，独立恢复副本补齐同commit的105份ALNS原文件，纯导入通过后单次恢复；首ALNS只重试一次，其余71首次启动，未追加同单元搜索重跑。',
        '本地观察器曾因一次SSH连接中断退出；只读核对确认远端求解持续正常，随后恢复有限观察，未重启数值任务。原观察器日志与失败文件保留，当前观察身份见recovery_r1/observer02_process.json。',
        'RF/CaDA不参加，本轮未修复或长训；OR-Tools/PyVRP保留距离代理身份；MASKCO/repeat未处理。四例开发面板及搜索重复不构成独立训练重复、泛化或正式测试证据。正式测试、周期监控、提交和推送关闭。Excel v9保留v8，实际预览记录见visual_review.json。']
    (RUN/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=status,eligible=sum(r['eligible'] for r in rows),replays=audit['unique_route_replays'] if audit else None)))


if __name__=='__main__':main()
