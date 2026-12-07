"""Summarize r02 saved endpoints and audit proofs without numerical re-execution."""
import csv
import datetime
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[4]
OUT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r02'
FIELDS=('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles')


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    start=time.perf_counter();download=OUT/'download';outputs=download/'outputs'
    summary=read(outputs/'summary.json');completion=read(outputs/'process_completion.json')
    resource=read(outputs/'resource.json');request=read(download/'inputs/execution.json')
    ids=request['input']['context_ids_in_order'];records={r['id']:r for r in summary['complete_contexts']}
    rows=[];proofs=[];all_costs=[];strict_expected=0;independent_expected=0
    for ident in ids:
        pool=read(download/'inputs/pools'/(ident+'.json'));directory=outputs/'pools'/ident
        B30=dict(pool['B30']['state']['score']);B60=dict(pool['B60']['score']);record=records.get(ident)
        # Frozen distance price is 1 U/km; historical complete-state scores store km.
        B30['distance_cost_U']=B30['distance_km']
        B60['distance_cost_U']=B60['distance_km']
        audit=read(directory/'endpoint.json') if (directory/'endpoint.json').exists() else None
        score=record['R30'] if record else (audit['strict_score'] if audit else None)
        row=dict(id=ident,case=pool['case'],seed=pool['seed'],status='PASS' if record else ('PARTIAL_ENDPOINT' if score else 'NOT_STARTED'),
            columns=len(pool['columns']),B30_U=B30['net_benefit_U'],B60_U=B60['net_benefit_U'],
            R30_U=None if score is None else score['net_benefit_U'],
            R30_minus_B30_U=None if score is None else score['net_benefit_U']-B30['net_benefit_U'],
            R30_minus_B60_U=None if score is None else score['net_benefit_U']-B60['net_benefit_U'],
            B60_minus_B30_U=B60['net_benefit_U']-B30['net_benefit_U'])
        for field in FIELDS:
            row['B30_'+field]=B30[field];row['B60_'+field]=B60[field]
            row['R30_'+field]=None if score is None else score[field]
            row['R30_minus_B30_'+field]=None if score is None else score[field]-B30[field]
            row['R30_minus_B60_'+field]=None if score is None else score[field]-B60[field]
        for field in ('model_submission_s','native_call_s','solve_and_raw_return_s','qualification_audit_export_s'):
            row[field]=record[field] if record else None
        row['p07_skeleton_domain']=record['p07_membership']['in_p07_skeleton_domain'] if record and record['p07_membership'] is not None else None
        rows.append(row)
        if record:
            adoption=read(directory/'runtime_adoption.json');consistency=read(directory/'returned_consistency.json')
            independent_lines=sum(1 for _ in (directory/'endpoint_independent_routes.jsonl').open(encoding='utf-8'))
            n=len(audit['routes']);strict_expected+=n;independent_expected+=independent_lines
            proof=dict(id=ident,adoption=adoption['runtime_adoption_verified'],return_qualified=consistency['qualified_for_business_audit'],
                audit=audit['status'],strict_routes=n,independent_lines=independent_lines,
                maximum_field_error=audit['maximum_route_field_error'],complete_amount_error=audit['complete_amount_error'],
                vector_info_error=consistency['vector_minus_info_objective'],vector_bound_error=consistency['vector_minus_final_primal_bound'],
                archived_amount_max_error=max(abs(v) for v in record['archived_amount_errors'].values()))
            proofs.append(proof)
            all_costs.append(dict(id=ident,B30=B30,B60=B60,R30=score,selected_columns=record['selected_columns'],
                selected_sources=record['selected_sources'],p07_membership=record['p07_membership']))
    full=summary['status']=='COMPLETE' and completion['exitcode']==0 and len(records)==len(proofs)==8
    proof_pass=full and strict_expected==summary['counts']['strict'] and independent_expected==summary['counts']['independent'] and all(
        p['adoption'] and p['return_qualified'] and p['audit']=='PASS_STRICT_AND_INDEPENDENT' and p['strict_routes']==p['independent_lines'] and
        max(p['maximum_field_error'],p['complete_amount_error'],p['archived_amount_max_error'],abs(p['vector_info_error']),abs(p['vector_bound_error']))<=1e-7 for p in proofs)
    if not full or not proof_pass:
        status='NOT_COMPLETE';decision='NOT_COMPLETE';primary=None
    else:
        status='COMPLETE';decision=summary['decision'];primary=summary['primary_mean_R30_minus_B60_U']
    case_rows=[]
    for case in request['gates']['case_order']:
        selected=[r for r in rows if r['case']==case and r['status']=='PASS']
        case_rows.append(dict(case=case,completed=len(selected),
            mean_R30_minus_B60_U=math.fsum(r['R30_minus_B60_U'] for r in selected)/2 if len(selected)==2 else None,
            mean_R30_minus_B30_U=math.fsum(r['R30_minus_B30_U'] for r in selected)/2 if len(selected)==2 else None))
    if full and abs(primary-math.fsum(r['mean_R30_minus_B60_U'] for r in case_rows)/4)>1e-7:
        raise ValueError('stored aggregate and read-only case reconstruction disagree')
    with (OUT/'paired_results.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    with (OUT/'case_means.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(case_rows[0]));writer.writeheader();writer.writerows(case_rows)
    elapsed=time.perf_counter()-read(OUT/'transport_start.json')['monotonic']
    recovery=read(OUT/'recovery_start.json') if (OUT/'recovery_start.json').exists() else None
    analysis=dict(status=status,decision=decision,primary_mean_R30_minus_B60_U=primary,pools_completed=len(records),
        cases=case_rows,rows=rows,costs_and_origins=all_costs,proof_readback_status='PASS' if proof_pass else 'NOT_COMPLETE',
        proofs=proofs,counts=summary['counts'],native_counts=summary['native_counts'],failure=summary['failure'],
        process_completion=completion,resource=resource,deployment_s=read(OUT/'deployment_completion.json')['elapsed_s'],
        total_observed_s=elapsed,within600s=elapsed<=600,recovery_observed_s=None if recovery is None else time.perf_counter()-recovery['monotonic'],
        report_processing_s=time.perf_counter()-start,bundle=read(OUT/'result_bundle_identity.json'),
        download=read(OUT/'download_verification.json'),P2_started=False,P2_authorized=False,
        base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED',r01_preserved=True,
        old_r01_cost=dict(solver_calls=1,strict_route_requests=42,independent_recomputations=42,status='NOT_COMPLETE'),
        old_results_in_matrix=False,weight_loads=0,forwards=0,training_updates=0,online_MASKCO_searches=0,
        report_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (OUT/'analysis_summary.json').write_text(json.dumps(analysis,ensure_ascii=False,indent=2),encoding='utf-8')
    def number(v):return '—' if v is None else f'{v:+.6f}'
    table='\n'.join('|'+ '|'.join((r['case']+'/'+str(r['seed']),r['status'],f"{r['B30_U']:.6f}",f"{r['B60_U']:.6f}",
        '—' if r['R30_U'] is None else f"{r['R30_U']:.6f}",number(r['R30_minus_B30_U']),number(r['R30_minus_B60_U'])))+'|' for r in rows)
    cases='\n'.join('|'+ '|'.join((r['case'],str(r['completed']),number(r['mean_R30_minus_B30_U']),number(r['mean_R30_minus_B60_U'])))+'|' for r in case_rows)
    totals={k:math.fsum(r[k] for r in records.values()) for k in ('model_submission_s','native_call_s','solve_and_raw_return_s','qualification_audit_export_s')}
    text=f'''# 同轨迹完整路线池重组P1 — r02

状态：**{status}**；一次性判定：**{decision}**。退出码{completion['exitcode']}，完整单元{len(records)}/8；主要四实例等权R30−归档B60为 **{number(primary)} U**。不拼接r01结果。

## 修复与回归

仅补充实际审计汇总的`equivalent_loss_cost_U=fsum(quality_loss_value_U,distance_cost_U,refrigeration_cost_U)`。模型、工作器、池、顺序、选项和判据原字节继承；其余载荷变化仅为r02路径及授权身份。新增1项无数据回归已通过：用mock oracle走实际audit_endpoint、真实JSON保存与归档archived_amounts接口，对照全部字段及原工作器的金额字典相减。未读取真实实例或调用真实路线评价、求解器、权重、前向。继承6项集成检查，不重跑。r01及其NOT_COMPLETE/成本原件保持。

## 逐池结果

|实例/归档种子|状态|B30/U|归档B60/U|R30/U|R30−B30/U|R30−B60/U|
|---|---|---:|---:|---:|---:|---:|
{table}

|实例|完整单元|双种子平均R30−B30/U|双种子平均R30−B60/U|
|---|---:|---:|---:|
{cases}

继续门槛保持：完整八项与资格审计全部通过；各R30≥B30−1e−7U；四实例平均R30−B60>0U；至少3/4实例双种子平均>1U。搜索种子只在实例内平均，不作为独立实例。未认证界为null；原生Optimal仅保留原生状态，不宣称局部域最优或空间泛化。

品质价值损失、距离费、制冷费、车辆数及各自相对B30/B60差额见paired_results.csv；完整原分解、选列及首次来源见analysis_summary.json。每池返回路线及选列来源另存download/outputs/pools/<id>/decoded_endpoint.json。B60为原归档后30秒机会成本参照，本离线诊断不是同批在线60秒比较。p07成员判断只记录实际改善组合；持平或未返回时为空，不把空值解释成骨架外收益。

## 资格、调用与原件

保存证明回读：**{analysis['proof_readback_status']}**。实际B30采纳、返回向量/info/最终primal bound一致性先通过，再审计唯一实际端点；未以B30替代。严格请求{summary['counts']['strict']}/800、独立复算{summary['counts']['independent']}/800、新审计状态{summary['counts']['states_complete']}/8，原生调用{summary['counts']['solver_calls']}/8。各池passModel/setSolution/run各一次，提交后未重新装模或clear。B30/B60原审计继承，没有重审。

逐路线覆盖、容量、时窗、连续等待、规范出库、完成品质、回仓与金额按冻结严格/独立接口检查，证明字段与请求计数回读核对，无重复路线评价。原生日志、原始返回向量、完整B30向量、全部源池及审计原件已回收，ZIP共{analysis['bundle']['files']}件，SHA通过：`{analysis['bundle']['sha256']}`。

## 资源与耗时

一次资源准入，CPU1/数值线程1/GPU关闭，自有父子进程同一亲和性；实际CPU {resource['cpu_model']}。可用RAM{resource['available_RAM_bytes']/1024**3:.3f}GiB、磁盘{resource['free_disk_bytes']/1024**3:.3f}GiB，树RSS峰值{completion['telemetry']['peak_tree_RSS_bytes']/1024**2:.3f}MiB；观察OS线程合计{completion['telemetry']['maximum_observed_OS_threads']}，不是使用多个逻辑CPU。Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1，隔离绑定222cce7+storage_guard_v1只读复用。

部署{analysis['deployment_s']:.6f}秒，主进程{completion['complete_wall_s']:.6f}秒，至报告观测{elapsed:.3f}秒，600秒保护内={elapsed<=600}。完整单元装模/提交合计{totals['model_submission_s']:.6f}秒；原生调用{totals['native_call_s']:.6f}秒；求解及原始返回{totals['solve_and_raw_return_s']:.6f}秒；资格/审计/导出{totals['qualification_audit_export_s']:.6f}秒。逐池5/10/20秒上限保持，原生9秒＋返回预留1秒，未借用收尾延长求解；预检、准入、实际job.sh读回及bash -n原件保留。历史r01额外1次求解/42严格＋42独立复算单列，不退款、不混入本批。

## 状态边界

失败记录：`{json.dumps(summary['failure'],ensure_ascii=False)}`。缺失不填0；若未完成，不作业务门槛结论。完整但不满足门槛则按STOP_FIXED_30S_ROUTE_POOL_RULE停止固定30秒池配方，不加时、扩池、换种子或修改截点。全部通过也只支持另行申请P2，不自动执行。

METHOD_FINAL、12终点、基础16/5/4/4及全部旧STOP不变；新增validation0，正式测试、CPU资格、108项关闭，监控PAUSED，无提交推送。本批报告后停止。

已执行入口：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_prepare.py
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_r02_execution_20261026/test_audit_amount_contract.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_r02_transport.py pull
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_r02_execution_20261026/report_recovery.py
```

以上prepare/execute/pull为独占单次入口，不能用于覆盖重跑。复查直接读取analysis_summary.json、paired_results.csv、case_means.csv及download原件。
'''
    (OUT/'RESULTS.md').write_text(text,encoding='utf-8')
    state=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'
    line=f'> **同轨迹路线池重组P1 r02：{status} / {decision}。** 独立新批完整{len(records)}/8，主要R30−归档B60四实例等权{number(primary)}U；严格/独立请求{summary["counts"]["strict"]}/{summary["counts"]["independent"]}。r01保留NOT_COMPLETE及历史成本，不拼接；已回收并核验整包SHA，未启动P2。METHOD_FINAL、12终点、16/5/4/4及旧STOP保持；正式测试关闭、监控PAUSED，无提交推送。[报告](results/static_delivery/route_pool_recombination_20261026/r02/RESULTS.md)。\n\n'
    state.write_text(line+state.read_text(encoding='utf-8'),encoding='utf-8')
    print(json.dumps(dict(status=status,decision=decision,pools=len(records),primary=primary,report=str(OUT/'RESULTS.md'),end_to_end_observed_s=elapsed),ensure_ascii=False))


if __name__=='__main__':main()
