"""Local JSON/CSV arithmetic for the frozen feasible-archive attempt01."""
import argparse
import csv
import datetime as dt
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
PROJECT=Path(r'D:\PyCharm_\MASKCO-Main')
ORIGIN=HERE.parent/'attempt01'
RAW=PROJECT/'_fa01/outputs'
POOLS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
CASES=('r101','r201','rc101','rc201')
ARMS=('B','Q','M','M-D','ALNS')


class Unknown(ValueError):
    pass


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def integer(value,where):
    if type(value) is not int or value<0:
        raise Unknown(where+': nonnegative stored integer required')
    return value


def field(record,key,where):
    if not isinstance(record,dict) or key not in record:
        raise Unknown(where+'.'+key+': missing required field')
    return record[key]


def parse_counts(record,kind,proof,where):
    counts=field(record,'counts',where)
    if not isinstance(counts,dict):raise Unknown(where+'.counts: object required')
    parsed={};interpretations=[]
    for key in ('route_requests','direct_model_requests','online_independent_routes','forward_attempts','cache_hit','cache_miss'):
        if key in counts:
            parsed[key]=integer(counts[key],where+'.counts.'+key)
        else:
            rule=next((x for x in proof['sparse_zero_rules'] if x['kind']==kind and x['field']==key),None)
            if proof['status']!='PROVED_FOR_ATTEMPT01_SPARSE_COUNTERS' or rule is None:
                raise Unknown(where+'.counts.'+key+': absent without record-type proof')
            parsed[key]=0
            interpretations.append(dict(record=where,kind=kind,field=key,value=0,evidence=rule['evidence']))
    if parsed['cache_hit']+parsed['cache_miss']!=parsed['route_requests']:
        raise Unknown(where+': saved cache hits/misses do not equal interface requests')
    return parsed,interpretations


def integration_cost(record,proof,where):
    c,notes=parse_counts(record,'integration',proof,where)
    cost=dict(prep_strict=c['route_requests']+c['direct_model_requests'],core_strict=0,
        post_closing_strict=0,independent=c['online_independent_routes'],forward_attempts=c['forward_attempts'])
    return dict(kind='integration',case=record['case'],source=where,cost=cost,counts=c,sparse_zero_interpretations=notes)


def core_record(raw,cell):
    cid=cell['id']
    if cell['arm']=='ALNS':
        path=raw/'diagnostics'/(cid+'_child_events.jsonl')
        records=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        stopped=[r for r in records if r['status']=='CORE_STOPPED']
        if len(stopped)!=1:raise Unknown(cid+': expected one saved ALNS core boundary')
        return stopped[0],str(path)+'#CORE_STOPPED'
    path=raw/'diagnostics'/(cid+'_core.json')
    return read(path),str(path)


def cell_cost(record,core,proof,where,core_source):
    arm=record['arm'];c,notes=parse_counts(record,arm,proof,where)
    before,core_notes=parse_counts(core,arm,proof,core_source)
    strict_core=before['route_requests']+before['direct_model_requests']
    stored_core=integer(field(field(record,'quota',where),'cell_core_strict',where+'.quota'),where+'.quota.cell_core_strict')
    if strict_core!=stored_core:raise Unknown(where+': core boundary counters differ from cell quota')
    final_strict=c['route_requests']+c['direct_model_requests']
    if final_strict<strict_core:raise Unknown(where+': decreasing strict counters')
    cost=dict(prep_strict=0,core_strict=strict_core,post_closing_strict=final_strict-strict_core,
        independent=c['online_independent_routes'],forward_attempts=c['forward_attempts'])
    return dict(kind='cell',id=record['id'],arm=arm,source=where,core_source=core_source,cost=cost,
        counts=c,sparse_zero_interpretations=notes,core_sparse_zero_interpretations=core_notes)


def totals(records):
    result={key:sum(integer(r['cost'][key],key) for r in records) for key in POOLS}
    result['total']=sum(result[k] for k in POOLS[:-1])
    return result


def key(row):
    if row['kind']=='integration':return ('integration',row['case'])
    if row['kind']=='cell':return ('cell',row['id'])
    if row['kind']=='post':return ('post',None)
    raise Unknown('undeclared receipt type')


def compare_records(rebuilt,receipts):
    left={key(r):r for r in rebuilt};right={key(r):r for r in receipts}
    differences=[]
    if len(left)!=len(rebuilt) or len(right)!=len(receipts):raise Unknown('duplicate record or receipt identity')
    for identity in sorted(set(left)|set(right),key=str):
        if identity not in left or identity not in right:
            differences.append(dict(record=identity,error='missing record or receipt'));continue
        for pool in POOLS:
            expected=integer(field(right[identity]['cost'],pool,str(identity)),str(identity)+pool)
            actual=left[identity]['cost'][pool]
            if actual!=expected:differences.append(dict(record=identity,pool=pool,reconstructed=actual,receipt=expected,delta=actual-expected))
    return differences


def compare_global(rebuilt,global_record):
    actual=totals(rebuilt);diff=[]
    for pool,value in actual.items():
        expected=integer(field(global_record,pool,'global'),pool)
        if value!=expected:diff.append(dict(pool=pool,reconstructed=value,stored=expected,delta=value-expected))
    return diff


def audit_record_cost(raw):
    proof=read(raw/'independent_verification.json');n=0;states=set();maximum=0.
    with (raw/'independent_verification_routes.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);error=field(row,'max_absolute_error','audit line')
            if not isinstance(error,(int,float)) or not math.isfinite(error) or error>1e-7:
                raise Unknown('saved independent-audit error outside original tolerance')
            maximum=max(maximum,error);n+=1;states.add(row['tag']['state'])
    if proof['status']!='PASS_REQUIRED_STATES' or proof['routes']!=n or proof['states']!=len(states):
        raise Unknown('saved independent-audit record counts do not match proof')
    if states!=set(range(proof['states'])):raise Unknown('saved audit state identities not contiguous')
    return dict(kind='post',source=str(raw/'independent_verification_routes.jsonl'),cost=dict(prep_strict=0,
        core_strict=0,post_closing_strict=n,independent=n,forward_attempts=0)),dict(proof,parsed_route_lines=n,parsed_states=len(states),saved_line_max_error=maximum,route_evaluations_performed=0)


def budget(now,implementation_end):
    old=read(ORIGIN/'final_delivery_accounting.json');prior=old['time']
    start=dt.datetime.fromisoformat(read(HERE/'authorization_and_time.json')['active_start_utc'])
    implementation=(implementation_end-start).total_seconds();post=(now-implementation_end).total_seconds()
    return dict(prior_end_to_end_s=prior['cumulative_end_to_end_delivery_upper_s'],prior_implementation_s=prior['implementation_cumulative_upper_s'],
        prior_delivery_s=prior['recovery_delivery_and_handoff_upper_s'],new_implementation_s=implementation,new_delivery_s=post,
        new_active_s=(now-start).total_seconds(),cumulative_end_to_end_s=prior['cumulative_end_to_end_delivery_upper_s']+(now-start).total_seconds(),
        cumulative_implementation_s=prior['implementation_cumulative_upper_s']+implementation,
        cumulative_delivery_s=prior['recovery_delivery_and_handoff_upper_s']+post)


def require_budget(times,reserve=0):
    if times['cumulative_end_to_end_s']+reserve>14400:raise Unknown('end-to-end remaining time exhausted')
    if times['cumulative_implementation_s']>5400:raise Unknown('implementation remaining time exhausted')
    if times['cumulative_delivery_s']+reserve>1500:raise Unknown('delivery remaining time exhausted')


def close(implementation_end):
    plan=read(ORIGIN/'execution.json');proof=read(HERE/'counter_contract.json')
    completion=read(RAW/'completion.json');historical=read(ORIGIN/'final_delivery_accounting.json')
    state=read(RAW/'state.json');integration=read(RAW/'integration.json')
    required=plan['cells'];records=[];cells=[];diagnostics=[]
    if len(required)!=60 or len({r['id'] for r in required})!=60:raise Unknown('original locked 60-cell matrix differs')
    if state['starts']!=60 or len(state['completed'])!=60 or set(state['completed'])!={c['id'] for c in required}:raise Unknown('search start/completion identity mismatch')
    if integration['status']!='PASS_4_CONTEXTS_8_REBUILDS' or len(integration['contexts'])!=4:raise Unknown('integration proof incomplete')
    if completion['ledger']['offline_rebuilds_complete']!=8:raise Unknown('integration rebuild count mismatch')
    for context in integration['contexts']:
        records.append(integration_cost(context,proof,str(RAW/'integration.json')+'#'+context['case']))
    for config in required:
        path=RAW/'cells'/(config['id']+'.json');record=read(path)
        if any(record[k]!=config[k] for k in ('id','case','arm','seed')):raise Unknown(str(path)+': locked cell identity differs')
        if record['failure'] is not None or record['selected_incumbent_in_budget'] is not True:raise Unknown(str(path)+': numerical cell not complete')
        if not record['history'] or any(e['elapsed_s']>60 or e['score']['independently_audited'] is not True for e in record['history']):raise Unknown(str(path)+': credited incumbent not audited in budget')
        if abs(record['final']['net_benefit_U']-record['history'][-1]['score']['net_benefit_U'])>1e-7:raise Unknown(str(path)+': final differs from selected incumbent')
        core,source=core_record(RAW,record);rebuilt=cell_cost(record,core,proof,str(path),source)
        if rebuilt['cost']!=record['cost']:diagnostics.append(dict(id=record['id'],error='cell saved delta differs',actual=rebuilt['cost'],saved=record['cost']))
        if rebuilt['cost']['core_strict']!=completion['quota']['logical_cells'][record['id']]:diagnostics.append(dict(id=record['id'],error='logical cell core differs'))
        if rebuilt['cost']['core_strict']>plan['cell_core_limits'][record['arm']]:raise Unknown(record['id']+': logical core limit')
        records.append(rebuilt);cells.append(record)
    post,audit=audit_record_cost(RAW);records.append(post)
    if audit['status']!=completion['audit']['status'] or audit['routes']!=completion['audit']['routes'] or audit['states']!=completion['audit']['states']:raise Unknown('completion audit identity differs')
    receipts=[json.loads(line) for line in (RAW/'receipts.jsonl').read_text(encoding='utf-8').splitlines()]
    if len(records)!=65 or len(receipts)!=65:raise Unknown('expected 4 integration +60 cell +1 post record')
    receipt_diff=compare_records(records,receipts);completion_diff=compare_global(records,completion['quota'])
    cumulative_diff=compare_global(records,historical['saved_worker_pools'])
    expected_children={c['id'] for c in required if c['arm']=='ALNS'}
    merged=completion['quota']['merged_children']
    if len(merged)!=12 or set(merged)!=expected_children:diagnostics.append(dict(error='ALNS parent one-time merge token identities differ'))
    for cid in expected_children:
        usage=read(RAW/'diagnostics'/(cid+'_usage.json'))
        merge=read(RAW/'diagnostics'/(cid+'_merged.json'))
        row=next(r for r in records if r['kind']=='cell' and r['id']==cid)
        for pool in POOLS:
            if usage['quota'][pool]!=row['cost'][pool]:diagnostics.append(dict(id=cid,pool=pool,error='child usage differs'))
        if merge['token']!=cid or merge['exit_status']!=0:diagnostics.append(dict(id=cid,error='child merge exit identity'))
    if list((RAW/'diagnostics').glob('*_unknown_usage.json')):diagnostics.append(dict(error='unknown child usage original exists'))
    total=totals(records);limits=plan['request_limits']
    for pool,value in total.items():
        if value>limits[pool]:raise Unknown(pool+': pool limit')
    op_rebuilt=dict(cache_hit=sum(r['counts']['cache_hit'] for r in records if 'counts' in r),
        cache_miss=sum(r['counts']['cache_miss'] for r in records if 'counts' in r),
        strict_actual_computation_attempts=sum(r['counts']['direct_model_requests'] for r in records if 'counts' in r),
        independent_computation_attempts=sum(r['counts']['online_independent_routes'] for r in records if 'counts' in r))
    if op_rebuilt!=completion['quota']['operations']:diagnostics.append(dict(error='operation counters differ',reconstructed=op_rebuilt,saved=completion['quota']['operations']))
    if total['forward_attempts']!=completion['ledger']['maskco_forwards']:diagnostics.append(dict(error='ledger forward attempts differ'))
    identities=read(ORIGIN/'postrun_identity.json');download=read(ORIGIN/'download_verification.json')
    if identities['status']!='PASS' or not all(v is True for v in identities['files'].values()) or download['status']!='PASS':raise Unknown('inherited source/download verification not PASS')
    if completion['status']!='NUMERICAL_COMPLETE_PENDING_DELIVERY' or completion['frozen_before']!=completion['frozen_after']:raise Unknown('numerical or frozen state not complete')
    save(HERE/'record_costs.json',records)
    status='PASS_EXACT_RECORD_RECONCILIATION' if not(receipt_diff or completion_diff or cumulative_diff or diagnostics) else 'MISMATCH'
    save(HERE/'accounting_reconciliation.json',dict(status=status,record_count=65,integration_records=4,cell_records=60,post_records=1,
        reconstructed=total,receipt_differences=receipt_diff,completion_differences=completion_diff,cumulative_ledger_differences=cumulative_diff,
        other_differences=diagnostics,operations_reconstructed=op_rebuilt,normalized_sparse_fields=[n for r in records for n in r.get('sparse_zero_interpretations',[])],
        core_normalizations=[n for r in records for n in r.get('core_sparse_zero_interpretations',[])],audit=audit,identity_source=str(ORIGIN/'postrun_identity.json')))
    if status!='PASS_EXACT_RECORD_RECONCILIATION':raise Unknown('record reconciliation mismatch; no method decision')
    per={c:{} for c in CASES};metrics=('net_benefit_U','quality_loss_value_U','refrigeration_cost_U','used_vehicles')
    for case in CASES:
        for arm in ARMS:
            selected=[r for r in cells if r['case']==case and r['arm']==arm]
            if len(selected)!=3:raise Unknown('incomplete three-seed pairing')
            per[case][arm]={k:math.fsum(r['final'][k] for r in selected)/3 for k in metrics}
            per[case][arm]['distance_cost_U']=math.fsum(r['final']['equivalent_loss_cost_U']-r['final']['quality_loss_value_U']-r['final']['refrigeration_cost_U'] for r in selected)/3
    differences={c:{'M-'+a:per[c]['M']['net_benefit_U']-per[c][a]['net_benefit_U'] for a in ('B','Q','M-D','ALNS')} for c in CASES}
    means={k:math.fsum(differences[c][k] for c in CASES)/4 for k in differences[CASES[0]]}
    gates=dict(mean_M_B_ge25=means['M-B']>=plan['gates']['mean_M_B_ge'],
        positive_three=sum(differences[c]['M-B']>0 for c in CASES)>=plan['gates']['positive_cases_ge'],
        worst_ge_minus25=min(differences[c]['M-B'] for c in CASES)>=plan['gates']['worst_M_B_ge'],
        M_Q_positive=means['M-Q']>plan['gates']['mean_M_Q_gt'],matrix_audit_delivery_accounting=True)
    times=budget(dt.datetime.now(dt.timezone.utc),implementation_end);require_budget(times,reserve=60)
    decision='PASS_FEASIBLE_ARCHIVE_RULE' if all(gates.values()) else plan['gates']['failure']
    summary=dict(status='COMPLETE',decision=decision,origin_attempt_status_unchanged='NOT_COMPLETE',per_case=per,
        differences=differences,means=means,gates=gates,positive_cases=sum(differences[c]['M-B']>0 for c in CASES),
        worst_case=min(differences[c]['M-B'] for c in CASES),learning_ablation_difference=means['M-M-D'],
        method_candidate_locked=False,selected_other_arm=False,formal_generalization_claim=False)
    with (HERE/'all_cells_60.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        fields=['order','id','case','seed','arm','net_benefit_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles',*POOLS,'source']
        writer=csv.DictWriter(stream,fields);writer.writeheader()
        for i,r in enumerate(cells,1):
            final=r['final'];cost=next(x['cost'] for x in records if x['kind']=='cell' and x['id']==r['id'])
            writer.writerow(dict(order=i,**{k:r[k] for k in ('id','case','seed','arm')},**{k:final[k] for k in metrics},
                distance_cost_U=final['equivalent_loss_cost_U']-final['quality_loss_value_U']-final['refrigeration_cost_U'],**cost,
                source=str(RAW/'cells'/(r['id']+'.json'))))
    with (HERE/'paired_cases.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,['case','M-B','M-Q','M-M-D','M-ALNS','quality_saving_U','distance_saving_U','cooling_saving_U','vehicle_difference'])
        writer.writeheader()
        for case in CASES:
            writer.writerow(dict(case=case,**differences[case],quality_saving_U=per[case]['B']['quality_loss_value_U']-per[case]['M']['quality_loss_value_U'],
                distance_saving_U=per[case]['B']['distance_cost_U']-per[case]['M']['distance_cost_U'],cooling_saving_U=per[case]['B']['refrigeration_cost_U']-per[case]['M']['refrigeration_cost_U'],
                vehicle_difference=per[case]['M']['used_vehicles']-per[case]['B']['used_vehicles']))
    finish=dt.datetime.now(dt.timezone.utc);times=budget(finish,implementation_end);require_budget(times,reserve=60)
    save(HERE/'delivery_accounting.json',dict(status='COMPLETE',inherited_pools=total,new_numerical_pools={k:0 for k in total},
        cumulative_pools=total,remaining_pools={k:limits[k]-v for k,v in total.items()},time=times,final_handoff_reserved_s=60,
        cumulative_end_to_end_delivery_upper_s=times['cumulative_end_to_end_s']+60,
        cumulative_recovery_report_delivery_upper_s=times['cumulative_delivery_s']+60,remote_connections=0,
        model_loads=0,forward_attempts=0,route_evaluations=0,search_starts=0,new_training=0,
        attempts_charged_again=0,formal_local_runs=1,origin_ledger=str(ORIGIN/'final_delivery_accounting.json')))
    report=['# 完整可行解档案：本地报告补交','',f'**COMPLETE / {decision}**。4份接入记录、60份单元记录及既有132670条独立审计路线记录的费用重建闭合。原attempt01报告、失败及NOT_COMPLETE身份保持，本补交目录独立登记完成状态。','',
        '## 计数解释与费用闭合','',
        '已回收源码中Meter.count为新建collections.Counter，目标事件只在实际调用时递增，完整dict(meter.count)快照不会输出从未触及的键。只对已证明的类型解释稀疏零：4份接入的direct_model_requests、12份M-D和12份ALNS的forward_attempts。其他缺失字段保持未知并拒绝闭合；没有从receipt、completion或总额反填明细。',
        '', '源码路径、行号和调用链见[counter_contract.json](counter_contract.json)及[计数语义证明.md](计数语义证明.md)。每项解释保留在[record_costs.json](record_costs.json)，原件没有补写。',
        '', '在线核心严格由各单元结束前的原diagnostics计数独立求和，再与单元quota比较；收尾严格由完整计数减核心求得。接入严格、独立复算和前向由原Meter快照计算。既有后处理逐行解析，只读取原保存误差和状态身份，不运行路线评价。4+60+1共65项分别与receipts、completion及最新累计账本比较；12个ALNS使用已存usage/merge记录核对一次合账。',
        '', '|池|逐记录重建|累计上限|剩余|','|---|---:|---:|---:|']
    report.extend(f'|{k}|{v}|{limits[k]}|{limits[k]-v}|' for k,v in total.items())
    report.extend(['','明细与逐字段差异见[accounting_reconciliation.json](accounting_reconciliation.json)。本轮新增数值调用全部0，原60项和8次接入费用只继承一次，不再次扣账。缓存命中/miss、直接计算及独立计算attempts的保存operations另行闭合，不与路线接口请求合并。',
        '', '## 完整同时间业务结果','', '先平均实例内三个搜索种子，再四实例等权；五臂同批、60秒计分口径保持。','',
        '|实例|M−B/U|M−Q/U|M−M-D/U|M−ALNS/U|','|---|---:|---:|---:|---:|'])
    report.extend('|'+c+'|'+'|'.join(f'{differences[c][k]:.6f}' for k in means)+'|' for c in CASES)
    report.append('|等权均值|'+'|'.join(f'{means[k]:.6f}' for k in means)+'|')
    report.extend(['','|门槛|实测|结果|','|---|---:|---|',f'|M−B均值≥25U|{means["M-B"]:.6f}|{gates["mean_M_B_ge25"]}|',
        f'|至少3/4实例改善>0|{sum(differences[c]["M-B"]>0 for c in CASES)}/4|{gates["positive_three"]}|',
        f'|最差M−B≥−25U|{min(differences[c]["M-B"] for c in CASES):.6f}|{gates["worst_ge_minus25"]}|',
        f'|M−Q均值>0|{means["M-Q"]:.6f}|{gates["M_Q_positive"]}|','|矩阵/原审计/交付/费用闭合|完整|True|','',
        '本固定容量4配方按事前规则停止。M−M-D为正不补偿M−B及M−Q未通过；不改选Q或M-D。M−ALNS只作为同批比较，不能替代主要门槛。四个反复使用的train实例不构成正式泛化或显著性证据。','',
        '完整逐单元金额及新闭合费用见[all_cells_60.csv](all_cells_60.csv)，逐实例费用差分见[paired_cases.csv](paired_cases.csv)。原1/10/30/60秒端点、候选、history和耗时继续引用[attempt01](../attempt01/RESULTS.md)及其已回收原件，不重算或替换。','',
        '## 时间、回归和冻结','',f'沿用最新交付上界：端到端{times["prior_end_to_end_s"]:.6f}秒、实施{times["prior_implementation_s"]:.6f}秒、回收报告{times["prior_delivery_s"]:.6f}秒。本轮本地修复/回归{times["new_implementation_s"]:.6f}秒，本地正式收尾{times["new_delivery_s"]:.6f}秒；新增活动{times["new_active_s"]:.6f}秒。实施累计{times["cumulative_implementation_s"]:.6f}/5400秒；含最后交接60秒保守预留，端到端{times["cumulative_end_to_end_s"]+60:.6f}/14400秒、回收报告{times["cumulative_delivery_s"]+60:.6f}/1500秒。暂停间隔不计为活动，不退款历史上界。',
        '', '回归使用已回收真实记录及内存内缺失/非零扰动，未导入模型、评价器、修复器或搜索入口。见[regression_summary.json](regression_summary.json)。正式本地收尾单次启动，未重跑数值、重新下载或独立路线审计。',
        '', '本轮关闭原报告接口及费用缺口；旧attempt01 NOT_COMPLETE、原错误及账本不改写。终端序列等旧专项的历史缺口保持各自身份，不宣称全项目精确总账闭合。METHOD_FINAL、12终点、基础16/5/4/4、其他旧STOP、六冻结对比不变；不训练、不validation、不正式测试、outer-test、CPU资格或108项比较。监控PAUSED，无提交推送。'])
    (HERE/'RESULTS.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    require_budget(budget(dt.datetime.now(dt.timezone.utc),implementation_end),reserve=60)
    save(HERE/'summary.json',summary)
    return dict(status='COMPLETE',decision=decision,reconstructed=total,means=means)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--implementation-ended-utc',required=True);args=parser.parse_args()
    ended=dt.datetime.fromisoformat(args.implementation_ended_utc)
    marker=HERE/'formal_start.json'
    save(marker,dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),attempt=1))
    try:
        require_budget(budget(dt.datetime.now(dt.timezone.utc),ended),reserve=60)
        result=close(ended);save(HERE/'formal_exit.json',dict(exit_code=0,result=result));print(json.dumps(result))
    except BaseException as exc:
        failure=dict(status='NOT_COMPLETE',error=type(exc).__name__+': '+str(exc),formal_runs=1,new_numerical_calls=0,
            time=budget(dt.datetime.now(dt.timezone.utc),ended))
        save(HERE/'formal_failure.json',failure)
        (HERE/'RESULTS.md').write_text('# 本地报告补交\n\nNOT_COMPLETE。正式本地收尾停止：'+str(exc)+'。未重试、扩额或运行数值任务。原件和已生成明细保留。\n',encoding='utf-8')
        raise


if __name__=='__main__':main()
