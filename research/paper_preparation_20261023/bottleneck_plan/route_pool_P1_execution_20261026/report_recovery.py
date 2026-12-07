"""Describe already saved P1 artifacts; no solver or route evaluator imports."""
import csv
import datetime
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[4]
OUT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_pool_recombination_20261026/r01'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    start=time.perf_counter();download=OUT/'download';source=download/'outputs'
    raw=read(source/'summary.json');completion=read(source/'process_completion.json')
    resource=read(source/'resource.json');plan=read(download/'inputs/execution.json')
    rows=[];details=[]
    for ident in plan['input']['context_ids_in_order']:
        p=source/'pools'/ident;pool=read(download/'inputs/pools'/(ident+'.json'))
        B30=pool['B30']['state']['score'];B60=pool['B60']['score']
        endpoint=read(p/'endpoint.json') if (p/'endpoint.json').exists() else None
        actual=endpoint['strict_score'] if endpoint else None
        row=dict(id=ident,case=pool['case'],archive_seed=pool['seed'],
            status='AUDITED_ENDPOINT_WORKER_EXPORT_FAILED' if endpoint else 'NOT_STARTED',
            B30_U=B30['net_benefit_U'],B60_U=B60['net_benefit_U'],
            R30_U=actual['net_benefit_U'] if actual else None,
            R30_minus_B30_U=actual['net_benefit_U']-B30['net_benefit_U'] if actual else None,
            R30_minus_B60_U=actual['net_benefit_U']-B60['net_benefit_U'] if actual else None,
            B60_minus_B30_U=B60['net_benefit_U']-B30['net_benefit_U'],
            quality_loss_U=actual['quality_loss_value_U'] if actual else None,
            distance_cost_U=actual['distance_cost_U'] if actual else None,
            refrigeration_cost_U=actual['refrigeration_cost_U'] if actual else None,
            vehicles=actual['used_vehicles'] if actual else None,
            pool_columns=len(pool['columns']))
        rows.append(row)
        if endpoint:
            details.append(dict(id=ident,B30=B30,B60=B60,endpoint_audit=endpoint['status'],
                maximum_route_field_error=endpoint['maximum_route_field_error'],
                complete_amount_error=endpoint['complete_amount_error'],
                adoption=read(p/'runtime_adoption.json'),return_consistency=read(p/'returned_consistency.json'),
                native_result=read(p/'native_result.json'),
                selected_columns=read(p/'decoded_endpoint.json')['selected_columns'],
                worker_pool_completed=False,read_only_recovery_not_a_worker_resume=True))
    with (OUT/'paired_partial.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    elapsed=time.perf_counter()-read(OUT/'transport_start.json')['monotonic']
    recovered=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',primary_metric_U=None,
        completed_pool_exports=raw['pools_completed'],solver_calls=raw['counts']['solver_calls'],
        audited_actual_endpoints=raw['counts']['states_complete'],not_started=raw['not_started'],
        failure=raw['failure'],partial_rows=rows,endpoint_details=details,
        resource=resource,process_completion=completion,
        deployment_seconds=read(OUT/'deployment_completion.json')['elapsed_s'],
        counts=raw['counts'],native_counts=raw['native_counts'],baseline_reaudit_calls=0,
        bundle=read(OUT/'result_bundle_identity.json'),download=read(OUT/'download_verification.json'),
        report_processing_s=time.perf_counter()-start,observed_deployment_to_report_s=elapsed,
        total_cap_s=600,within_total_cap=elapsed<=600,P2_started=False,
        budget=[16,5,4,4],monitor='PAUSED',new_validation=0,automatic_retries=0)
    (OUT/'analysis_summary.json').write_text(json.dumps(recovered,ensure_ascii=False,indent=2),encoding='utf-8')
    table='\n'.join('|'+ '|'.join((r['case']+'/'+str(r['archive_seed']),r['status'],
        f"{r['B30_U']:.6f}",f"{r['B60_U']:.6f}",
        '—' if r['R30_U'] is None else f"{r['R30_U']:.6f}",
        '—' if r['R30_minus_B30_U'] is None else f"{r['R30_minus_B30_U']:+.6f}",
        '—' if r['R30_minus_B60_U'] is None else f"{r['R30_minus_B60_U']:+.6f}"))+'|' for r in rows)
    first=rows[0];d=details[0] if details else None
    text=f'''# 同轨迹完整路线池重组 P1 — r01

状态：**NOT_COMPLETE**，退出1。已调用1/8次求解；唯一实际端点完成严格及独立审计，但该池导出未完成，工作器完成池数0/8。后七池未启动，主要指标为null，不作继续/停止业务判定。

## 原因与保留证据

工作器在归档金额对照中读取`strict_score['equivalent_loss_cost_U']`，审计汇总未提供该字段，触发KeyError。发生在实际端点独立审计完成之后、pool_result保存之前。失败原件、完整返回向量、原生日志、审计及计数全部保留；没有修复重启、追加求解或以B30替代返回端点。六项新增集成检查已通过，但未覆盖审计汇总与归档金额接口的完整字段契约。

## 已存端点（仅描述）

|实例/归档种子|本批状态|B30/U|归档B60/U|实际端点/U|端点−B30/U|端点−B60/U|
|---|---|---:|---:|---:|---:|---:|
{table}

第一池三项成本为品质损失{first['quality_loss_U']:.9f}U、距离费{first['distance_cost_U']:.9f}U、制冷费{first['refrigeration_cost_U']:.9f}U，车辆{first['vehicles']}。其端点与B30净效益持平；这一单项不替代八池主要结果，不据此判配方有效或无效。未启动端点和差值均为null，CSV留空，不填0。完整B30/B60三项原分解及已审计端点分解保留于analysis_summary.json。

## 采纳、返回与审计

第一池完整B30仅passModel/setSolution各1次，同一对象run1次，提交后没有重新装模或clear。原生消息确认B30目标21491.608175，较完整向量目标误差4.5402e−9U。实际返回向量目标与info目标一致，与最终primal bound差4.5402e−9U；通过原1e−7U门槛。原生报告Optimal仅保留求解器身份；未认证上界为null，不扩展为局部域最优结论。

唯一返回组合覆盖100原客户；严格路线请求42、独立复算42，完整审计状态1，B30/B60重审0。覆盖、容量、连续等待、时窗、规范出库、完成品质、回仓和金额沿冻结评价/独立接口检查。逐路线记录位于download/outputs/pools/r101_1006_wall60_U/endpoint_independent_routes.jsonl。未执行任何新增权重加载、前向、训练或在线MASKCO搜索。

## 时间、资源与回收

部署、实际读回、bash -n和唯一远端导入预检通过，部署{recovered['deployment_seconds']:.6f}秒。唯一资源准入通过：可用RAM {resource['available_RAM_bytes']/1024**3:.3f}GiB，磁盘{resource['free_disk_bytes']/1024**3:.3f}GiB。Intel Xeon Platinum8455C，CPU1，自有父/子进程均绑定同一逻辑CPU，数值线程1、GPU关闭；两个进程合计观察到2个OS线程，非两核并行。峰值树RSS {completion['telemetry']['peak_tree_RSS_bytes']/1024**2:.3f}MiB。

Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1；隔离绑定222cce7+storage_guard_v1只读复用。第一池原生调用{d['native_result']['native_call_s']:.6f}秒，求解及原始返回阶段{raw['total_solve_and_raw_return_s']:.6f}秒；主进程{completion['complete_wall_s']:.6f}秒。异常前装模阶段及完整进度时间戳见current_stage/progress原件，失败阶段没有补造完成时间。

56件原件已回收，ZIP SHA通过：`{recovered['bundle']['sha256']}`。当前部署至报告观测{elapsed:.3f}秒，600秒总保护内={elapsed<=600}；收尾未恢复求解。原始载荷和56件回收原件均不修改。

## 状态与交接

八池P1未完成，后续7项维持未启动。P2未启动；只有另行明确授权才可修复金额接口并在新的独占批次执行，旧批次不得追溯改为COMPLETE。历史失败和已发生1次求解/84路线请求保留。

METHOD_FINAL、12终点、16/5/4/4及全部旧STOP保持，新增validation0；正式测试、108项和CPU资格关闭，监控PAUSED，无提交推送。本批回收报告后停止。

复查已执行命令：

```text
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/build_payload.py
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/test_integration.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py pull
python -B research/paper_preparation_20261023/bottleneck_plan/route_pool_P1_execution_20261026/report_recovery.py
```

前三个执行/打包命令和pull均为独占单次入口，不用于覆盖重跑。复查以直接读取analysis_summary.json、paired_partial.csv及download原件为准。
'''
    (OUT/'RESULTS.md').write_text(text,encoding='utf-8')
    state=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'
    prefix=f'> **同轨迹路线池重组P1 r01：NOT_COMPLETE。** 第一池B30实际采纳、返回一致性及42严格/42独立路线审计通过；金额汇总缺少equivalent_loss_cost_U触发KeyError，池导出0/8，其余7池未启动。退出1、无自动重试，不作八池收益判定；56件原件已回收并核验整包SHA。METHOD_FINAL、12终点、16/5/4/4、旧STOP、正式测试关闭及监控PAUSED保持，无P2、提交或推送。[报告](results/static_delivery/route_pool_recombination_20261026/r01/RESULTS.md)。\n\n'
    state.write_text(prefix+state.read_text(encoding='utf-8'),encoding='utf-8')
    print(json.dumps(dict(status='NOT_COMPLETE',report=str(OUT/'RESULTS.md'),wall_s=elapsed,strict=42,independent=42,remaining_not_started=7),ensure_ascii=False))


if __name__=='__main__':main()
