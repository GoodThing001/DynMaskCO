"""Read p06 raw records and audit proofs; no numerical model imports."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[4]
LOCAL=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p06_5090'
OLD=LOCAL.parent/'p05_5090/download/outputs'
OUT=LOCAL/'download/outputs'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(name,value):
    with (LOCAL/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    start=time.perf_counter()
    s=read(OUT/'summary.json'); done=read(OUT/'process_completion.json'); resource=read(OUT/'resource.json')
    inherited=read(OUT/'tests_inherited.json')
    rows=s.get('complete_contexts',[])
    plan=read(LOCAL/'download/inputs/P0/numerical_request_DRAFT.json')
    expected=plan['context_ids_in_order']
    payload=read(LOCAL/'payload_files.json')
    prepared=Path(payload['source'])
    checks=dict(
        download_SHA=read(LOCAL/'download_verification.json')['status']=='PASS_ARCHIVE_SHA',
        payload_bytes_unchanged=all((prepared/r['path']).read_bytes()==(LOCAL/'download'/r['path']).read_bytes() for r in payload['files']),
        actual_import_preflight=read(LOCAL/'uploaded_path_preflight.json')['status']=='PASS_ACTUAL_UPLOADED_PATH_VERSION_PREFLIGHT',
        original_server_tests_inherited=inherited['record']['status']=='PASS' and inherited['record']['tests']==10 and inherited['checks_rerun']==0,
        adapter_regression_inherited=inherited['adapter_regression']['counts']['run']==0,
        one_resource_admission=resource['resource_admission_attempts']==1 and resource['admitted'],
        CPU_GPU_threads=resource['launcher_affinity']==[1] and resource['environment']['CUDA_VISIBLE_DEVICES']=='' and resource['environment']['JAX_PLATFORMS']=='cpu' and all(resource['environment'][k]=='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')),
        RSS=done['telemetry']['peak_tree_RSS_bytes']<=4*1024**3)
    readback=read(LOCAL/'job_readback.json')
    checks['actual_job_LF_and_syntax']=readback['bytes_equal'] and readback['CR_bytes']==0 and not readback['UTF8_BOM'] and readback['final_LF'] and read(LOCAL/'actual_remote_bash_n.json')['exitcode']==0
    route_count=states=0;maximum_route_error=maximum_amount_error=maximum_cost_residual=0.
    submissions=[];adoptions=[];flat=[]
    for ident in s['attempted']:
        directory=OUT/'contexts'/ident
        for label in ('baseline','endpoint'):
            file=directory/(label+'.json')
            if not file.exists():continue
            state=read(file)
            if state['status']!='PASS_STRICT_AND_INDEPENDENT':continue
            audit=[json.loads(line) for line in (directory/(label+'_independent_routes.jsonl')).read_text().splitlines()]
            assert [r['route'] for r in audit]==state['routes']
            assert len(audit)==len(state['route_results'])
            route_count+=len(audit);states+=1
            maximum_route_error=max(maximum_route_error,state['maximum_route_field_error'])
            maximum_amount_error=max(maximum_amount_error,state['complete_amount_error'])
        if (directory/'start_submission.json').exists():submissions.append(read(directory/'start_submission.json'))
        if (directory/'runtime_adoption.json').exists():adoptions.append(read(directory/'runtime_adoption.json'))
    for r in rows:
        directory=OUT/'contexts'/r['id']
        assert read(directory/'context_result.json')==r
        b,e=r['baseline'],r['endpoint']
        raw=read(directory/'solver_result.json')
        old=read(OLD/'contexts'/r['id']/'context_result.json')
        assert b==old['baseline']
        delta={k:None if e is None else e[k]-b[k] for k in b}
        if e is not None:
            residual=abs(r['delta_U']+sum(delta[k] for k in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U')))
            maximum_cost_residual=max(maximum_cost_residual,residual)
        flat.append(dict(id=r['id'],case=r['case'],archive_seed=r['archive_seed'],status=r['status'],
            baseline_U=b['net_benefit_U'],endpoint_U=None if e is None else e['net_benefit_U'],delta_U=r['delta_U'],
            baseline_quality_loss_U=b['quality_loss_value_U'],endpoint_quality_loss_U=None if e is None else e['quality_loss_value_U'],delta_quality_loss_U=delta['quality_loss_value_U'],
            baseline_distance_cost_U=b['distance_cost_U'],endpoint_distance_cost_U=None if e is None else e['distance_cost_U'],delta_distance_cost_U=delta['distance_cost_U'],
            baseline_refrigeration_U=b['refrigeration_cost_U'],endpoint_refrigeration_U=None if e is None else e['refrigeration_cost_U'],delta_refrigeration_U=delta['refrigeration_cost_U'],
            baseline_vehicles=b['used_vehicles'],endpoint_vehicles=None if e is None else e['used_vehicles'],
            endpoint_minimum_quality=None if e is None else e['minimum_quality'],runtime_adoption_verified=r['runtime_adoption_verified'],
            model_rows=r['rows'],model_columns=r['columns'],nnz=r['nnz'],
            build_s=r['build_seconds'],baseline_audit_s=r['baseline_audit_seconds'],mapping_load_s=r['archive_mapping_load_seconds'],
            complete_start_preparation_s=r['complete_start_preparation_seconds'],native_solve_s=r['solver_call_seconds'],solve_phase_s=r['solve_phase_seconds'],
            adoption_check_s=r['adoption_check_seconds'],endpoint_audit_s=r['endpoint_phase_seconds'],
            native_status=raw['status'],native_gap_uncertified=raw['mip_gap'],native_nodes=raw['mip_node_count'],
            p05_actual_endpoint_U=None if old['endpoint'] is None else old['endpoint']['net_benefit_U'],
            p06_minus_p05_endpoint_U=None if e is None or old['endpoint'] is None else e['net_benefit_U']-old['endpoint']['net_benefit_U'],valid_upper_U=None))
    count=s['counts']; nc=s['native_counts']
    checks['audited_route_ledger']=route_count==count['strict']==count['independent']<=1600 and states==count['states_complete']<=16
    checks['tolerance']=max(maximum_route_error,maximum_amount_error,maximum_cost_residual)<=1e-7
    checks['native_call_caps']=nc['passModel']<=8 and nc['setSolution']<=8 and nc['run']==count['solver_calls']<=8 and nc['clear']==nc['solve']==nc['presolve']==0
    checks['stage_caps']=all(r['build_seconds']<30 and r['solve_phase_seconds']<120 and r['endpoint_phase_seconds']<30 for r in rows) and done['complete_wall_s']<1800
    complete=(s['status']=='COMPLETE' and done['exitcode']==0 and (LOCAL/'download/run.exit').read_text().strip()=='0'
        and [r['id'] for r in rows]==expected and len(rows)==8 and len(adoptions)==8 and all(a['runtime_adoption_verified'] for a in adoptions) and all(checks.values()))
    cases=[]
    for case in ('r101','r201','rc101','rc201'):
        cr=[r for r in flat if r['case']==case]
        cases.append(dict(case=case,completed=len(cr),witnesses_above_1U=sum(r['delta_U'] is not None and r['delta_U']>1 for r in cr),maximum_delta_U=max((r['delta_U'] for r in cr if r['delta_U'] is not None),default=None)))
    supporting=sum(r['witnesses_above_1U']>0 for r in cases)
    primary='SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS' if complete and supporting>=3 else ('UNKNOWN' if complete else 'NOT_COMPLETE')
    if complete:assert primary==s['hypothesis']
    result=dict(batch='p06_5090',status='COMPLETE' if complete else 'NOT_COMPLETE',primary=primary,contexts_completed=len(rows),supporting_cases=supporting,required_cases=3,
        checks=checks,counts=count,native_counts=nc,submission_count=len(submissions),adoption_verified_count=sum(bool(a['runtime_adoption_verified']) for a in adoptions),
        maximum_route_field_error=maximum_route_error,maximum_amount_error_U=maximum_amount_error,maximum_cost_delta_residual_U=maximum_cost_residual,
        cases=cases,context_results=flat,submissions=submissions,adoption_records=adoptions,
        complete_wall_s=done['complete_wall_s'],numeric_worker_wall_s=s['numeric_worker_wall_s'],resource=resource,telemetry=done['telemetry'],
        archive=read(LOCAL/'result_bundle_identity.json'),failure=s.get('failure'),not_started=s['not_started'],
        p05_retained='COMPLETE/UNKNOWN; reference only, not randomized paired causal control',
        valid_upper_U=None,validation_added=0,budget=[16,5,4,4],monitor='PAUSED',formal_tests=False)
    save('report_summary.json',result)
    if flat:
        with (LOCAL/'context_results.csv').open('x',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(flat[0]));writer.writeheader();writer.writerows(flat)
    with (LOCAL/'case_results.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(cases[0]));writer.writeheader();writer.writerows(cases)
    def num(value,digits=6):return '未知' if value is None else f'{value:.{digits}f}'
    table='\n'.join(f"|{r['case']}/{r['archive_seed']}|{num(r['baseline_U'])}|{num(r['endpoint_U'])}|{num(r['delta_U'])}|{r['baseline_vehicles']}→{r['endpoint_vehicles']}|{num(r['native_solve_s'],3)}|" for r in flat)
    costs='\n'.join(f"|{r['case']}/{r['archive_seed']}|{num(r['delta_quality_loss_U'])}|{num(r['delta_distance_cost_U'])}|{num(r['delta_refrigeration_U'])}|" for r in flat)
    adoption_table='\n'.join(f"|{r['id']}|{r['B_minimization_objective']:.12f}|{r['pass_model_status']}|{r['set_solution_status']}|" for r in submissions)
    total=lambda key:math.fsum(r[key] for r in flat)
    text=f'''# 固定骨架完整B启动解诊断 — p06_5090

状态：**{result['status']}**；原存在性判据：**{primary}**。完成{len(rows)}/8上下文，{supporting}/4实例有相对同源B超过1U的独立审计见证，原门槛为至少3/4。

## 运行采纳与真实端点

本批仅增加完整B启动解：原选项→唯一passModel→同p05归一化核对→完整setSolution→读回→同一原生对象唯一run。八条的列映射、矩阵、目标和局部域从p05归档只读加载，没有重建或剪枝；提交后没有重新passModel或clear。

成功提交{len(submissions)}条，原生MIP采纳通过{result['adoption_verified_count']}条。采纳以各目录native_highs.log中的明确可行启动消息、消息目标与完整B成本点乘差≤1e−7、同一对象实际运行及info.valid共同核验。runtime_adoption.json保存原文、目标差和真实状态；不能由setSolution或读回独自推断。

|上下文|B最小化模型目标|passModel状态|setSolution状态|
|---|---:|---|---|
{adoption_table}

只有采纳资格通过后，才对唯一实际返回向量解码并严格/独立审计。所有returned_endpoint.npz来自run之后getSolution的原始col_value，没有用B兜底或替换端点。先按原规范出库评分；原生模型时刻不是业务审计时刻。

|实例/归档种子|同源B U|实际端点 U|端点−B U|车辆数|原生求解秒|
|---|---:|---:|---:|---|---:|
{table}

## 业务成本

差值均为实际端点减同源B，单位U。ΔU=−Δ品质价值损失−Δ距离费−Δ制冷费，分解残差最大{maximum_cost_residual:.3e}U。绝对值、最小品质、逐实例和逐上下文数据见context_results.csv；缺失为null。

|实例/归档种子|Δ品质损失|Δ距离费|Δ制冷费|
|---|---:|---:|---:|
{costs}

## 资格、调用与时间

9件最小载荷实际读回一致；job.sh无CR/BOM、末尾LF、bash -n及真实导入/路径预检通过。唯一资源准入，CPU1、数值线程1、GPU禁用；可用RAM{resource['available_RAM_bytes']/1024**3:.3f}GiB、磁盘{resource['free_disk_bytes']/1024**3:.3f}GiB。Python3.10.19、NumPy2.2.6、SciPy1.15.3、HiGHS1.8.0/222cce7、psutil7.2.1，未更换环境或安装highspy。CPU型号字段为空，不作推测。

原p05服务器10项检查与准备阶段唯一无求解回归只读继承，没有重跑或增加性能试跑。完整状态审计{count['states_complete']}/16，严格路线请求{count['strict']}/1600、独立复算{count['independent']}/1600；最大路线字段差{maximum_route_error:.3e}、整解金额差{maximum_amount_error:.3e}U。覆盖、容量、时窗、连续等待、完成品质、回仓、方向和金额由原冻结严格评价器及独立审计完成，本地分析不再次评价路线。

原生调用计数：{json.dumps(nc,ensure_ascii=False)}。显式presolve方法调用0；原选项presolve=on在原生run内部生效，其成本包含在求解时间内。未产生权重加载、网络前向、训练或在线MASKCO搜索。

|阶段|秒数|
|---|---:|
|已完成上下文的载入/B审计/装模与提交阶段|{total('build_s'):.6f}|
|其中B严格/独立审计|{total('baseline_audit_s'):.6f}|
|其中归档解码映射载入|{total('mapping_load_s'):.6f}|
|其中选项/模型归一化/完整B提交读回合计|{total('complete_start_preparation_s'):.6f}|
|原生run，含内部预处理|{total('native_solve_s'):.6f}|
|求解阶段，含返回/日志采纳核对及导出|{total('solve_phase_s'):.6f}|
|其中采纳日志与目标检查|{total('adoption_check_s'):.6f}|
|端点审计阶段|{total('endpoint_audit_s'):.6f}|
|数值工作器完整墙钟|{s['numeric_worker_wall_s']:.6f}|
|启动器完整墙钟|{done['complete_wall_s']:.6f}|

子项存在包含关系，不叠加为总时间。启动解准备中的选项、passModel/归一化、setSolution/读回只记录合计，没有虚构内部子项耗时。峰值工作器树RSS {done['telemetry']['peak_tree_RSS_bytes']/1024**2:.3f}MiB，最大观测OS线程{done['telemetry']['maximum_observed_worker_OS_threads']}；所有阶段原保护保持。准备回收/端到端时钟另见postprocessing_record.json。

## 判据与证据范围

同八条已见训练停滞状态，按每实例任一>1U见证、至少3/4实例判定；不把八条视为空间独立样本。未认证界全部valid_upper_U=null，无见证保持UNKNOWN，不宣称局部最优。即使出现宽局部域改善，也不能单独区分top8限制和regret2组合影响，也不代表60秒在线收益或泛化。

p05原件与COMPLETE/UNKNOWN保持。CSV中的p06减p05端点仅作跨批描述；两批不是同时随机配对对照，不据此宣称热启动因果效应。旧p01—p05成本与本批成本分别保留，不退款、不覆盖。

## 原件与复查

回收{result['archive']['files']}件原件，整包SHA256为`{result['archive']['sha256']}`，download_verification.json通过。逐条原生日志、提交/采纳证明、实际端点、B/端点成本和独立审计在download/outputs/contexts/；matrix等大模型原件仍引用p05归档。report_summary.json、context_results.csv、case_results.csv为只读后处理结果。

实际执行命令仅作记录，不要求重跑：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p06_transport.py pull
```

失败原件：{json.dumps(s.get('failure'),ensure_ascii=False)}；未启动项：{json.dumps(s['not_started'],ensure_ascii=False)}。主失败零自动重试，不补齐或替换端点。原始启动器自动报告保留为原件，本报告以实际服务器身份、采纳门禁及核验记录为准。

本批结束，不追加求解、强界认证或新实验。METHOD_FINAL、12终点、16/5/4/4、冻结对比与全部STOP保持；新增validation0、正式测试关闭、监控PAUSED，无提交推送。
'''
    with (LOCAL/'RESULTS.md').open('x',encoding='utf-8') as stream:stream.write(text)
    save('analysis_record.json',dict(elapsed_s=time.perf_counter()-start,route_evaluations=0,solver_calls=0,raw_files_unchanged=True,completed_utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    print(json.dumps(dict(status=result['status'],primary=primary,cases=cases,checks=checks,counts=count,native_counts=nc),ensure_ascii=False))


if __name__=='__main__':main()
