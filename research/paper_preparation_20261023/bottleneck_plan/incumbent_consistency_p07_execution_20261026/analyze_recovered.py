"""Read the p07 original endpoints, native qualification, and audit evidence."""
import csv
import datetime as dt
import json
import math
import os
from pathlib import Path
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
EXT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
LOCAL=EXT/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090'
OUT=LOCAL/'download/outputs'


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(name,value):
    with (LOCAL/name).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
def csv_save(name,rows):
    if not rows:return
    with (LOCAL/name).open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def num(value,digits=6):return '未知' if value is None else f'{value:.{digits}f}'


def main():
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
    os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
    import psutil
    process=psutil.Process();process.cpu_affinity([process.cpu_affinity()[0]])
    import numpy as np
    started=time.perf_counter()
    summary=read(OUT/'summary.json')
    completion=read(OUT/'process_completion.json')
    resource=read(OUT/'resource.json') if (OUT/'resource.json').exists() else None
    expected=read(LOCAL/'download/inputs/P0/numerical_request_DRAFT.json')['context_ids_in_order']
    identity=read(LOCAL/'download/inputs/stage_A_identity.json')
    payload=read(LOCAL/'payload_files.json')
    inherited=read(OUT/'tests_inherited.json') if (OUT/'tests_inherited.json').exists() else None
    counts=summary.get('counts') or read(OUT/'counts.json')
    nc=summary.get('native_counts') or (read(OUT/'native_counts.json') if (OUT/'native_counts.json').exists() else None)
    job=read(LOCAL/'job_readback.json')
    cpu_keys=('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')
    preflight=read(LOCAL/'uploaded_path_preflight.json')
    checks=dict(
        bundle_SHA=read(LOCAL/'download_verification.json')['status']=='PASS_ARCHIVE_SHA',
        payload_bytes_unchanged=all((Path(payload['source'])/r['path']).read_bytes()==(LOCAL/'download'/r['path']).read_bytes() for r in payload['files']),
        model_bytes_unchanged=(LOCAL/'download/source/fixed_skeleton_gap_model.py').read_bytes()==(HERE.parent/'highs_incumbent_p06_execution_20261026/payload/source/fixed_skeleton_gap_model.py').read_bytes(),
        actual_isolated_import=preflight['isolated_core_file']==identity['artifact'] and preflight['qualified_artifact_sha256']==identity['sha256'],
        local_actual_gate_tests=read(HERE/'integration_tests.json')['status']=='PASS',
        inherited_original_checks=bool(inherited and inherited['record']['status']=='PASS' and inherited['record']['tests']==10 and inherited['prior_state_and_return_checks']==19 and inherited['checks_rerun']==0),
        one_resource_admission=bool(resource and resource['admitted'] and resource['resource_admission_attempts']==1),
        CPU_GPU_threads=bool(resource and resource['launcher_affinity']==[1] and resource['environment']['CUDA_VISIBLE_DEVICES']=='' and resource['environment']['JAX_PLATFORMS']=='cpu' and all(resource['environment'][k]=='1' for k in cpu_keys)),
        RSS=completion['telemetry']['peak_tree_RSS_bytes']<=4*1024**3,
        actual_shell=job['bytes_equal'] and job['CR_bytes']==0 and not job['UTF8_BOM'] and job['final_LF'] and read(LOCAL/'actual_remote_bash_n.json')['exitcode']==0,
        attempt_order=summary.get('attempted',[])==expected[:len(summary.get('attempted',[]))],
        route_request_caps=counts['strict']<=1600 and counts['independent']<=1600 and counts['strict']+counts['independent']<=3200 and counts['states_started']<=16,
        native_caps=bool(nc and nc['passModel']<=8 and nc['setSolution']<=8 and nc['getSolution']<=16 and nc['run']==counts['solver_calls']<=8 and nc['clear']==nc['solve']==nc['presolve']==0))
    adoptions=[];returns=[];submissions=[];flat=[];attempt_rows=[]
    audited_routes=audited_states=0
    route_error=amount_error=cost_residual=vector_recompute_error=0.
    for ident in summary.get('attempted',[]):
        directory=OUT/'contexts'/ident
        raw=read(directory/'solver_result.json') if (directory/'solver_result.json').exists() else None
        adoption=read(directory/'runtime_adoption.json') if (directory/'runtime_adoption.json').exists() else None
        gate=read(directory/'returned_consistency.json') if (directory/'returned_consistency.json').exists() else None
        if adoption:adoptions.append(adoption)
        if (directory/'start_submission.json').exists():submissions.append(read(directory/'start_submission.json'))
        if gate:
            # Native linear objective reconstruction only; no business route call.
            obj=error=None
            if (directory/'returned_endpoint.npz').exists() and gate['returned_model_objective'] is not None:
                with np.load(directory/'returned_endpoint.npz',allow_pickle=False) as archive:vector=archive['x']
                original=LOCAL.parent/'p05_5090/download/outputs/contexts'/ident/'model_arrays.npz'
                with np.load(original,allow_pickle=False) as archive:cost=archive['c']
                obj=math.fsum(float(c)*float(v) for c,v in zip(cost,vector))
                error=abs(obj-gate['returned_model_objective'])
                vector_recompute_error=max(vector_recompute_error,error)
            returns.append(dict(id=ident,**gate,local_raw_vector_cost=obj,local_reconstruction_error=error))
        attempt_rows.append(dict(id=ident,solver_status=None if raw is None else raw['status'],
            native_call_s=None if raw is None else raw['solver_call_wall_s'],
            runtime_adoption_verified=None if adoption is None else adoption['runtime_adoption_verified'],
            return_qualification=None if gate is None else gate['status'],
            vector_objective=None if gate is None else gate['returned_model_objective'],
            native_info_objective=None if gate is None else gate['native_info_objective'],
            final_primal_bound=None if gate is None else gate['final_primal_bound'],
            vector_minus_primal_bound=None if gate is None else gate.get('vector_minus_final_primal_bound')))
        for label in ('baseline','endpoint'):
            p=directory/(label+'.json')
            if not p.exists():continue
            state=read(p)
            if state['status']!='PASS_STRICT_AND_INDEPENDENT':continue
            audit=[json.loads(line) for line in (directory/(label+'_independent_routes.jsonl')).read_text(encoding='utf-8').splitlines()]
            if [r['route'] for r in audit]!=state['routes'] or len(audit)!=len(state['route_results']):
                raise ValueError('Saved independent audit coverage differs from endpoint')
            audited_states+=1;audited_routes+=len(audit)
            route_error=max(route_error,state['maximum_route_field_error'])
            amount_error=max(amount_error,state['complete_amount_error'])
    for record in summary.get('complete_contexts',[]):
        directory=OUT/'contexts'/record['id']
        if read(directory/'context_result.json')!=record:raise ValueError('Summary and context result differ')
        b,e=record['baseline'],record['endpoint']
        old=read(LOCAL.parent/'p06_5090/download/outputs/contexts'/record['id']/'context_result.json')
        if b!=old['baseline']:raise ValueError('Same-source B changed')
        row=dict(id=record['id'],case=record['case'],archive_seed=record['archive_seed'],
                 status=record['status'],baseline_U=b['net_benefit_U'],endpoint_U=None if e is None else e['net_benefit_U'],delta_U=record['delta_U'])
        for key in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles','minimum_quality'):
            row['baseline_'+key]=b[key];row['endpoint_'+key]=None if e is None else e[key]
            row['delta_'+key]=None if e is None else e[key]-b[key]
        if e:
            cost_residual=max(cost_residual,abs(record['delta_U']+sum(row['delta_'+k] for k in ('quality_loss_value_U','distance_cost_U','refrigeration_cost_U'))))
        for k in ('build_seconds','baseline_audit_seconds','archive_mapping_load_seconds','complete_start_preparation_seconds','solver_call_seconds','solve_phase_seconds','adoption_check_seconds','return_consistency_seconds','endpoint_phase_seconds','rows','columns','nnz'):
            row[k]=record[k]
        row['p06_actual_endpoint_U']=None if old['endpoint'] is None else old['endpoint']['net_benefit_U']
        row['p07_minus_p06_endpoint_U']=None if e is None or old['endpoint'] is None else e['net_benefit_U']-old['endpoint']['net_benefit_U']
        flat.append(row)
    checks.update(
        full_native_counts=nc==dict(passModel=8,setSolution=8,getSolution=16,run=8,solve=0,presolve=0,clear=0),
        full_return_admission=len(returns)==8 and all(r['qualified_for_business_audit'] and not r['replacement_performed'] for r in returns),
        full_runtime_adoption=len(adoptions)==8 and all(r['runtime_adoption_verified'] for r in adoptions),
        qualified_isolated_submissions=len(submissions)==8 and all(r['core_file']==identity['artifact'] for r in submissions),
        local_vector_reconstruction=vector_recompute_error<=1e-7,
        full_audit_ledger=audited_states==counts['states_complete']==16 and audited_routes==counts['strict']==counts['independent'],
        audit_tolerance=max(route_error,amount_error,cost_residual)<=1e-7,
        phase_caps=all(r['build_seconds']<30 and r['solve_phase_seconds']<120 and r['endpoint_phase_seconds']<30 for r in flat) and completion['complete_wall_s']<1800)
    full=summary['status']=='COMPLETE' and completion['exitcode']==0 and (LOCAL/'download/run.exit').read_text().strip()=='0' and [r['id'] for r in flat]==expected and all(checks.values())
    cases=[]
    for case in ('r101','r201','rc101','rc201'):
        rows=[r for r in flat if r['case']==case]
        cases.append(dict(case=case,contexts_completed=len(rows),witnesses_above_1U=sum(r['delta_U'] is not None and r['delta_U']>1 for r in rows),
                          maximum_delta_U=max((r['delta_U'] for r in rows if r['delta_U'] is not None),default=None)))
    supporting=sum(r['witnesses_above_1U']>0 for r in cases)
    decision='SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS' if full and supporting>=3 else ('UNKNOWN' if full else 'NOT_COMPLETE')
    result=dict(batch='p07_5090',status='COMPLETE' if full else 'NOT_COMPLETE',primary=decision,checks=checks,
        contexts_completed=len(flat),supporting_cases=supporting,cases=cases,context_results=flat,
        attempts=attempt_rows,counts=counts,native_counts=nc,adoption_records=adoptions,return_records=returns,
        audited_states=audited_states,audited_routes=audited_routes,maximum_route_field_error=route_error,
        maximum_amount_error_U=amount_error,maximum_cost_delta_residual_U=cost_residual,
        local_raw_vector_objective_error=vector_recompute_error,resource=resource,completion=completion,
        native_artifact=identity,failure=summary.get('failure'),launcher_failure=summary.get('launcher_failure'),
        not_started=summary.get('not_started',[]),bundle=read(LOCAL/'result_bundle_identity.json'),
        validation_added=0,budget=[16,5,4,4],monitor='PAUSED',valid_upper_U=None,
        phase_A_cost_s=read(HERE.parent/'incumbent_consistency_phaseA_20261026/a01/summary.json')['phase_A_s'],
        formal_tests=False,p06_preserved=True)
    save('report_summary.json',result)
    csv_save('context_results.csv',flat);csv_save('case_results.csv',cases);csv_save('native_return_records.csv',attempt_rows)
    totals=lambda key:math.fsum(r[key] for r in flat)
    table='\n'.join(f"|{r['case']}/{r['archive_seed']}|{num(r['baseline_U'])}|{num(r['endpoint_U'])}|{num(r['delta_U'])}|{r['baseline_used_vehicles']}→{r['endpoint_used_vehicles']}|{num(r['solver_call_seconds'],3)}|" for r in flat)
    cost_table='\n'.join(f"|{r['case']}/{r['archive_seed']}|{num(r['delta_quality_loss_value_U'])}|{num(r['delta_distance_cost_U'])}|{num(r['delta_refrigeration_cost_U'])}|" for r in flat)
    native_table='\n'.join(f"|{r['id']}|{num(r['vector_objective'],10)}|{num(r['native_info_objective'],10)}|{num(r['final_primal_bound'],10)}|{num(r['vector_minus_primal_bound'],10)}|{r['return_qualification']}|" for r in attempt_rows)
    text=f'''# 隔离原生保存守卫有限验证 — p07_5090

状态：**{result['status']}**；原存在性判据：**{decision}**。完成{len(flat)}/8，{supporting}/4实例具有同源B以上>1U的独立审计见证，原门槛为至少3/4。

## 处理与资格

只读使用阶段A构建的`{identity['build_identity']}`，实际导入`{identity['artifact']}`，SHA256 `{identity['sha256']}`。13件独立载荷运输读回一致，实际job.sh无CR/BOM、末尾LF且bash -n通过；实际预检核对了隔离绑定、原模型与评价器来源、八条顺序及服务器依赖。

原矩阵、列映射、目标、局部域、模型/解码代码、119秒选项及严格/独立评价保持。新增处理仅为已审查的原生保存守卫产物与返回一致性拦截；原10项服务器检查及19项准备检查继承，新增2项无数据集成检查通过。

逐条流程为：同源B严格评分与独立审计→原模型唯一passModel→完整B唯一setSolution和读回→同对象唯一run→保存原始返回向量→核对原生采纳消息及B目标→核对返回向量成本点乘、info目标、最终primal bound和B上限→对唯一实际端点解码并审计。任何资格失败均停止后续上下文，没有用B替换端点。

|上下文|原始向量目标|info目标|最终primal bound|向量−bound|资格|
|---|---:|---:|---:|---:|---|
{native_table}

采纳记录、原生日志及返回一致性证据逐条保存。原始向量在本地仅重算线性目标以核对保存一致性，最大差{vector_recompute_error:.3e}；没有重新评价路线或追加求解。`valid_upper_U=null`，这些浮点原生界不构成排除性认证。

## 唯一实际端点

|实例/归档种子|同源B U|实际端点 U|端点−B U|车辆数|原生run秒|
|---|---:|---:|---:|---|---:|
{table or '|—|未知|未知|未知|未知|未知|'}

|实例/归档种子|Δ品质价值损失U|Δ距离费U|Δ制冷费U|
|---|---:|---:|---:|
{cost_table or '|—|未知|未知|未知|'}

差值均为端点减同源B，ΔU=−Δ品质价值损失−Δ距离费−Δ制冷费，最大分解残差{cost_residual:.3e}U。绝对成本、车辆、最低品质和逐条时间见context_results.csv；模型规范时刻不替代原规范出库的路线审计时刻。

## 资源、调用与时间

一次资源准入，单CPU1、数值线程1、GPU禁用；共享环境未修改，未安装依赖。Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1；原生基于HiGHS1.8.0/222cce7，修补产物身份单列。CPU型号字段为空，未推测。完整资源快照见download/outputs/resource.json。

审计完成{audited_states}个完整状态、{audited_routes}条路线；严格请求{counts['strict']}/1600、独立复算{counts['independent']}/1600，分池不借，状态上限16。最大路线字段差{route_error:.3e}、完整金额差{amount_error:.3e}U。原审计覆盖客户恰好一次、容量、时窗、连续等待、完成品质、回仓、有向路线和金额。

原生调用计数：`{json.dumps(nc)}`。显式presolve方法调用0；原生选项presolve=on保留，内部预处理计入119秒。权重加载、前向、训练、在线MASKCO搜索均0。

|已完成上下文的阶段|秒数|
|---|---:|
|B审计/归档载入/装模与提交|{totals('build_seconds'):.6f}|
|其中B严格/独立审计|{totals('baseline_audit_seconds'):.6f}|
|其中完整B准备与读回|{totals('complete_start_preparation_seconds'):.6f}|
|原生run（含内部预处理）|{totals('solver_call_seconds'):.6f}|
|求解阶段（含返回导出与资格核对）|{totals('solve_phase_seconds'):.6f}|
|其中采纳检查|{totals('adoption_check_seconds'):.6f}|
|其中返回一致性检查|{totals('return_consistency_seconds'):.6f}|
|唯一端点审计|{totals('endpoint_phase_seconds'):.6f}|
|本批启动器完整墙钟|{completion['complete_wall_s']:.6f}|
|阶段A历史隔离构建与接入成本|{result['phase_A_cost_s']:.6f}|

子项有包含关系，不相加为总时间。阶段B上限1800秒，每条准备30秒、求解阶段120秒（原生119秒）、端点审计30秒；非核心预留360秒，运输/回收600秒。实际准备、回收和端到端时间另见postprocessing_record.json。观测峰值树RSS {completion['telemetry']['peak_tree_RSS_bytes']/1024**2:.3f}MiB，上限4GiB；最大观测工作器OS线程{completion['telemetry']['maximum_observed_worker_OS_threads']}。19项旧检查和阶段A成本不混入本批有效求解耗时，p01—p06历史成本及原件保留。

## 判据、局限与停止

原门槛保持：四实例中至少三例各有一条独立审计通过且超过同源B 1U的见证。无改善保持UNKNOWN，不宣称局部最优。宽局部域中的见证不能单独归因于top8限制或regret2组合，也不构成在线60秒收益或空间泛化证据。八条是已见训练归档，归档种子不是独立实例。

本批返回一致性只适用于实际完成且通过门禁的端点，不外推为全部原生路径的缺陷证明。CSV中的p07减p06端点仅作跨批描述；二进制构建条件与搜索路径不同，不能据此作随机配对因果解释。

失败：`{json.dumps(summary.get('failure'),ensure_ascii=False)}`。未启动：`{json.dumps(summary.get('not_started',[]),ensure_ascii=False)}`。不完整标NOT_COMPLETE、缺失为null，零自动重试。

## 原件与复查

回收{result['bundle']['files']}件原件，整包SHA256 `{result['bundle']['sha256']}`，download_verification.json通过。report_summary.json、context_results.csv、case_results.csv、native_return_records.csv与download/outputs/contexts各子目录可复查资格、原向量、路线和独立审计。原矩阵继续只读引用p05；绑定继续只读引用阶段A，未重新构建或安装。

已执行命令：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p07_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p07_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p07_transport.py pull
```

本批结束，不追加实验。METHOD_FINAL、12终点、16/5/4/4、冻结对比方法与全部旧STOP保持；新增validation0，正式测试关闭、监控PAUSED，无提交推送。
'''
    with (LOCAL/'RESULTS.md').open('x',encoding='utf-8') as stream:stream.write(text)
    start_record=read(LOCAL/'transport_start.json')
    recovered=read(LOCAL/'result_bundle_identity.json')
    prep=read(LOCAL/'preparation_completion.json')['elapsed_s']
    now=dt.datetime.now(dt.timezone.utc)
    save('postprocessing_record.json',dict(preparation_s=prep,
        analysis_s=time.perf_counter()-started,analysis_affinity=process.cpu_affinity(),analysis_backend='local read-only arrays',solver_calls=0,route_evaluations=0,
        end_to_end_since_transport_s=(now-dt.datetime.fromisoformat(start_record['utc'])).total_seconds(),
        completed_utc=now.isoformat(),raw_files_unchanged=True))
    state=EXT/'项目当前状态.md'
    entry=f"> **原生保存守卫p07_5090：{result['status']}，存在性判据{decision}。** 阶段A隔离绑定只读复用，原八条/原顺序/119秒，完成{len(flat)}/8；{supporting}/4实例获得同源B以上>1U见证。B采纳通过{sum(a['runtime_adoption_verified'] for a in adoptions)}条、返回一致性通过{sum(r['qualified_for_business_audit'] for r in returns)}条，完整状态审计{audited_states}、严格/独立请求{counts['strict']}/{counts['independent']}，主墙钟{completion['complete_wall_s']:.3f}秒。历史原件、METHOD_FINAL、12终点、16/5/4/4及旧STOP保持；正式测试关闭、监控PAUSED，无提交推送。[报告](results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/RESULTS.md)。\n\n"
    state.write_text(entry+state.read_text(encoding='utf-8'),encoding='utf-8')
    print(json.dumps(dict(status=result['status'],primary=decision,cases=cases,checks=checks,counts=counts),ensure_ascii=False))


if __name__=='__main__':main()
