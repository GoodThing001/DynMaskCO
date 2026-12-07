"""Summarize the downloaded p05 records without executing model or route code."""
import csv
import datetime as dt
import json
import math
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'download/outputs'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(name, value):
    with (ROOT / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def main():
    started = time.perf_counter()
    summary = read(OUT / 'summary.json')
    completion = read(OUT / 'process_completion.json')
    tests = read(OUT / 'tests.json')
    resource = read(OUT / 'resource.json')
    request = read(ROOT / 'download/inputs/P0/numerical_request_DRAFT.json')
    manifest = read(ROOT / 'download/inputs/archived_contexts8_DRAFT.json')['contexts']
    contexts = summary['complete_contexts']
    ids = request['context_ids_in_order']
    checks = {}
    checks['exit_and_complete'] = (ROOT / 'download/run.exit').read_text().strip() == '0' and completion['exitcode'] == 0 and summary['status'] == 'COMPLETE'
    checks['eight_unique_locked_order'] = [r['id'] for r in contexts] == ids == [r['id'] for r in manifest] and len(set(ids)) == 8
    checks['server_ten_checks'] = tests['status'] == 'PASS' and tests['tests'] == 10 and tests['errors'] == tests['failures'] == 0
    checks['one_admission'] = resource['resource_admission_attempts'] == 1 and resource['admitted']
    checks['CPU_GPU_threads'] = resource['launcher_affinity'] == [1] and resource['environment'] == dict(CUDA_VISIBLE_DEVICES='', JAX_PLATFORMS='cpu', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1') and resource['explicit_highs_options'] == {'threads': 1}
    checks['RSS'] = completion['telemetry']['peak_tree_RSS_bytes'] <= 4 * 1024**3
    checks['download_SHA'] = read(ROOT / 'download_verification.json')['status'] == 'PASS_ARCHIVE_SHA'
    readback = read(ROOT / 'job_readback.json')
    checks['uploaded_job_bytes_LF'] = readback['bytes_equal'] and readback['CR_bytes'] == 0 and not readback['UTF8_BOM'] and readback['final_LF']
    checks['bash_syntax'] = read(ROOT / 'actual_remote_bash_n.json')['exitcode'] == 0
    checks['actual_import_preflight'] = read(ROOT / 'uploaded_path_preflight.json')['status'] == 'PASS_ACTUAL_UPLOADED_PATH_VERSION_PREFLIGHT'
    payload = read(ROOT / 'payload_files.json')
    prepared = Path(payload['source'])
    checks['downloaded_payload_bytes'] = all((ROOT / 'download' / r['path']).read_bytes() == (prepared / r['path']).read_bytes() for r in payload['files'])
    max_route_error = max_amount_error = max_embedding_error = max_delta_error = 0.
    route_rows = 0
    state_count = 0
    flat = []
    for r, original in zip(contexts, manifest):
        directory = OUT / 'contexts' / r['id']
        assert read(directory / 'context_result.json') == r
        embedding = read(directory / 'baseline_embedding.json')
        max_embedding_error = max(max_embedding_error, embedding['absolute_objective_difference'], *(embedding['violations'][k] for k in ('row', 'bounds', 'integer')))
        assert abs(r['baseline']['net_benefit_U'] - original['baseline_complete_U']) <= 1e-7
        for label in ('baseline', 'endpoint'):
            state = read(directory / (label + '.json'))
            assert state['status'] == 'PASS_STRICT_AND_INDEPENDENT'
            assert state['strict_score'] == r[label]
            max_route_error = max(max_route_error, state['maximum_route_field_error'])
            max_amount_error = max(max_amount_error, state['complete_amount_error'])
            audit = [json.loads(line) for line in (directory / (label + '_independent_routes.jsonl')).read_text().splitlines()]
            assert len(audit) == len(state['routes']) == len(state['route_results'])
            assert [a['route'] for a in audit] == state['routes']
            route_rows += len(audit)
            state_count += 1
        solver = read(directory / 'solver_result.json')
        options = read(directory / 'solver_options.json')
        assert options['options']['threads'] == 1 if 'options' in options else options['threads'] == 1
        assert solver['status'] == r['solver_status'] == 1
        assert solver['valid_upper_U'] is r['valid_upper_U'] is None
        b, e = r['baseline'], r['endpoint']
        differences = {k: e[k] - b[k] for k in b}
        conservation = abs(r['delta_U'] + sum(differences[k] for k in ('quality_loss_value_U', 'distance_cost_U', 'refrigeration_cost_U')))
        max_delta_error = max(max_delta_error, conservation)
        flat.append(dict(id=r['id'], case=r['case'], archive_seed=r['archive_seed'], status=r['status'],
            baseline_U=b['net_benefit_U'], endpoint_U=e['net_benefit_U'], delta_U=r['delta_U'],
            baseline_quality_loss_U=b['quality_loss_value_U'], endpoint_quality_loss_U=e['quality_loss_value_U'], delta_quality_loss_U=differences['quality_loss_value_U'],
            baseline_distance_cost_U=b['distance_cost_U'], endpoint_distance_cost_U=e['distance_cost_U'], delta_distance_cost_U=differences['distance_cost_U'],
            baseline_refrigeration_U=b['refrigeration_cost_U'], endpoint_refrigeration_U=e['refrigeration_cost_U'], delta_refrigeration_U=differences['refrigeration_cost_U'],
            baseline_vehicles=b['used_vehicles'], endpoint_vehicles=e['used_vehicles'],
            baseline_minimum_quality=b['minimum_quality'], endpoint_minimum_quality=e['minimum_quality'],
            build_s=r['build_seconds'], solver_call_s=r['solver_call_seconds'], solve_phase_s=r['solve_phase_seconds'], endpoint_audit_s=r['endpoint_phase_seconds'],
            model_rows=r['rows'], model_columns=r['columns'], nnz=r['nnz'],
            solver_nodes=solver['mip_node_count'], solver_gap_uncertified=solver['mip_gap'], valid_upper_U=None))
    counts = summary['counts']
    checks['audits_and_counts'] = state_count == counts['states_complete'] == counts['states_started'] == 16 and route_rows == counts['strict'] == counts['independent'] <= 1600 and counts['solver_calls'] == 8
    checks['audit_tolerance'] = max(max_route_error, max_amount_error, max_embedding_error, max_delta_error) <= 1e-7
    checks['phases'] = all(r['build_seconds'] < 30 and r['solve_phase_seconds'] < 120 and r['endpoint_phase_seconds'] < 30 for r in contexts) and completion['complete_wall_s'] < 1800 and tests['elapsed_s'] < 120 and completion['telemetry']['noncore_elapsed_s'] < 360
    log = (OUT / 'numeric.log').read_text()
    checks['exactly_eight_native_solves'] = log.count('BEGIN_HIGHS ') == log.count('END_HIGHS ') == log.count('Running HiGHS 1.8.0') == 8
    checks['no_failures'] = summary['failure'] is summary['launcher_failure'] is None and read(OUT / 'numeric_process.json')['watchdog'] is None
    case_rows = []
    for case in ('r101', 'r201', 'rc101', 'rc201'):
        rows = [r for r in flat if r['case'] == case]
        witnesses = sum(r['delta_U'] > 1 for r in rows)
        case_rows.append(dict(case=case, contexts=len(rows), witnesses_above_1U=witnesses, maximum_returned_delta_U=max(r['delta_U'] for r in rows), mean_returned_delta_U=math.fsum(r['delta_U'] for r in rows) / len(rows)))
    supported = sum(r['witnesses_above_1U'] > 0 for r in case_rows) >= 3
    assert supported == (summary['hypothesis'] == 'SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS')
    assert all(checks.values()), checks
    with (ROOT / 'context_results.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flat[0])); writer.writeheader(); writer.writerows(flat)
    with (ROOT / 'case_results.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(case_rows[0])); writer.writeheader(); writer.writerows(case_rows)
    transport_start = read(ROOT / 'transport_start.json')
    prep = read(ROOT / 'preparation_completion.json')['elapsed_s']
    recovery = []
    for line in (ROOT / 'transport_events.jsonl').read_text().splitlines():
        event = json.loads(line)
        recovery.append(event)
    totals = {name: math.fsum(r[key] for r in contexts) for name, key in (('build_s', 'build_seconds'), ('solve_phase_s', 'solve_phase_seconds'), ('native_solve_s', 'solver_call_seconds'), ('endpoint_audit_s', 'endpoint_phase_seconds'))}
    report = dict(batch='p05_5090', status='COMPLETE', primary='SUPPORTED_EXISTENCE_ON_LOCKED_CONTEXTS' if supported else 'UNKNOWN',
        completed_contexts=8, supporting_cases=sum(r['witnesses_above_1U'] > 0 for r in case_rows), required_supporting_cases=3,
        returned_endpoint_lower=sum(r['delta_U'] < -1e-7 for r in flat), returned_endpoint_equal=sum(abs(r['delta_U']) <= 1e-7 for r in flat), returned_endpoint_improved=sum(r['delta_U'] > 1e-7 for r in flat),
        checks=checks, counts=counts, total_route_requests=counts['strict']+counts['independent'],
        max_route_field_error=max_route_error, max_complete_amount_error=max_amount_error, max_B_embedding_error=max_embedding_error, max_cost_delta_conservation_error=max_delta_error,
        timing=dict(totals, preparation_s=prep, numeric_worker_s=summary['numeric_worker_wall_s'], launcher_wall_s=completion['complete_wall_s'], tests_process_s=read(OUT/'tests_process.json')['wall_s'], independent_route_recomputation_s=summary['timing_components']['independent_route_recomputation_s'], export_s=summary['timing_components']['export_s']),
        resource=resource, telemetry=completion['telemetry'], cases=case_rows, context_results=flat,
        archive=read(ROOT / 'result_bundle_identity.json'), valid_upper_U=None, exclusion='UNKNOWN',
        scope='eight purposively selected archived fold0/train stalled states; not validation or online performance',
        limitations=['No audited endpoint exceeded its same-source B.', 'No solver-certified upper bound was requested or obtained.', 'B was embedded for feasibility/objective checking, not passed to scipy.milp as an incumbent warm start.', 'Wide-domain results cannot distinguish top8 restriction from regret2 combination choices.', 'Original draft and raw renderer retain historical p04/local labels; actual deployed paths and environment are p05/server.'],
        historical_costs=dict(p01_launcher_s=2.070639, p02_launcher_s=.983899, p03_numeric_s=None, p03_note='Shell startup failure; no numeric worker or comparable execution clock', p04_transport_to_failure_s=.001974),
        weight_loads=0, forwards=0, training_updates=0, online_MASKCO_searches=0, validation_added=0, budget=[16,5,4,4], monitor='PAUSED', formal_tests=False)
    save('report_summary.json', report)
    main_rows = '\n'.join(f"|{r['case']}/{r['archive_seed']}|{r['baseline_U']:.6f}|{r['endpoint_U']:.6f}|{r['delta_U']:+.6f}|{r['baseline_vehicles']}→{r['endpoint_vehicles']}|{r['solver_call_s']:.3f}|" for r in flat)
    costs = '\n'.join(f"|{r['case']}/{r['archive_seed']}|{r['delta_quality_loss_U']:+.6f}|{r['delta_distance_cost_U']:+.6f}|{r['delta_refrigeration_U']:+.6f}|" for r in flat)
    scales = '\n'.join(f"|{r['case']}/{r['archive_seed']}|{r['model_rows']}|{r['model_columns']}|{r['nnz']}|{r['build_s']:.3f}|{r['endpoint_audit_s']:.3f}|" for r in flat)
    text = f'''# 固定骨架局部差距P1 — p05_5090

状态：**COMPLETE**，退出0，8/8上下文、16/16完整状态及规定独立审计完成。主要判据为**UNKNOWN**：四实例均没有获得相对同源B超过1U的见证，未满足至少3/4实例条件；所有未认证上界保持null。

## 逐上下文结果

每条只调用一次原生119秒MILP，唯一返回端点按冻结规范出库重新评分并独立审计。八次均正常达到求解时限，SciPy status=1、HiGHS status=13；这是完成的有限诊断，不是工程失败。七条返回端点低于B，一条与B相同；负端点原样保留，没有用B替换返回结果。

|实例/归档种子|同源B U|返回端点 U|端点−B U|车辆数|原生调用秒|
|---|---:|---:|---:|---|---:|
{main_rows}

归档种子仅标识源状态，不是新搜索重复。每实例的两条结果按“是否至少有一个>1U见证”判定，没有将八条作为独立空间样本，也没有用平均差替换原门槛。

## 成本分解

单位U；表中差值均为端点减同源B。ΔU=−Δ品质价值损失−Δ距离费−Δ制冷费，最大分解残差{max_delta_error:.3e}U。绝对成本、最小品质、车辆数及逐条时间见context_results.csv和原context_result.json。

|实例/归档种子|Δ品质损失U|Δ距离费U|Δ制冷费U|
|---|---:|---:|---:|
{costs}

## 实际资格与审计

部署7件文件与已审查载荷直接字节一致；仅经用户批准替换p05批次路径。远端实际job.sh读回一致、CR=0、BOM=false、末尾LF，实际文件bash -n通过。实际工作器OUT/P0、模型/评价器导入来源及八ID顺序预检通过。服务器启动器内10/10项无数据检查通过，测试子进程{read(OUT/'tests_process.json')['wall_s']:.3f}秒，未增加求解调用。

每条B均先真实严格评分、独立审计，再验证规范时刻可嵌入MILP及目标换算。八条嵌入最大误差{max_embedding_error:.3e}；16状态严格/独立金额最大差{max_amount_error:.3e}U，路线字段最大差{max_route_error:.3e}。共633严格路线请求、633独立路线复算，合计1266/3200；各分池633/1600，完整状态16/16，求解8/8。覆盖、容量、连续等待、时窗、完成品质、回仓、方向与金额由数值阶段原独立审计完成；本地仅核对下载证明与账本，没有重复路线评价。

|实例/归档种子|模型行|变量|非零项|建模/B审计秒|端点审计秒|
|---|---:|---:|---:|---:|---:|
{scales}

原始HiGHS日志为download/outputs/numeric.log，包含每条BEGIN_HIGHS/END_HIGHS；模型矩阵、有限M、变量/约束名、B嵌入及唯一端点在download/outputs/contexts/。全部8次求解阶段均小于120秒，建模与端点阶段均小于各30秒保护。

## 资源与时间

运行于5090服务器的CPU1，GPU禁用，完整自有作业树绑定同一逻辑CPU。数值线程环境均为1，HiGHS显式threads=1；SciPy提示将该选项原样传给HiGHS，原生日志确认为HiGHS1.8.0（222cce7）。监督器实际观测最高1个工作器OS线程，峰值树RSS {completion['telemetry']['peak_tree_RSS_bytes']/1024**2:.3f}MiB，小于4GiB。CPU型号字段为空，未推测具体型号。

一次资源准入通过：可用RAM {resource['available_RAM_bytes']/1024**3:.3f}GiB、磁盘{resource['free_disk_bytes']/1024**3:.3f}GiB。环境为Python3.10.19、NumPy2.2.6、SciPy1.15.3、psutil7.2.1，未安装或更改共享环境。

|阶段|实际秒数|
|---|---:|
|连接/上传/文件预检至启动前|{prep:.6f}|
|八条建模及B审计|{totals['build_s']:.6f}|
|八次原生求解调用|{totals['native_solve_s']:.6f}|
|八个求解阶段（含返回/保存）|{totals['solve_phase_s']:.6f}|
|八条端点阶段|{totals['endpoint_audit_s']:.6f}|
|数值工作器完整墙钟|{summary['numeric_worker_wall_s']:.6f}|
|启动器完整墙钟（含检查和子进程启动）|{completion['complete_wall_s']:.6f}|
|独立路线复算子项，已含审计阶段|{summary['timing_components']['independent_route_recomputation_s']:.6f}|

数值1800秒、非核心360秒保护均未触发。准备/回收与端到端实际时钟另见postprocessing_record.json；MILP内部线性运算不计作路线请求，633次请求不能代表全部计算成本。

p01启动器2.070639秒、p02启动器0.983899秒、p04运输失败前0.001974秒分别保留。p03是无数值工作器的Shell启动失败，没有可比数值墙钟；其运输成本原件仍在原目录，不填0、不并入本批求解时间。所有历史状态与原件保持。

## 证据边界与下一步

本批没有支持“至少3/4实例存在>1U固定骨架联合改进”的见证，也没有有效排除证据，结论保持UNKNOWN。已知B被用于可行性嵌入与目标一致性检查，没有作为MIP incumbent热启动传给scipy.milp；有限时间内返回劣于B的端点不能说明B局部最优，也不能归因于经济信号无效。

当前证据不足以选择扩大top8、改变regret2或新训练。宽局部域本来就不能独立区分短名单限制和贪心组合影响；本次也没有发现可供该归因的改善见证。本批完成后停止；没有追加求解、强界认证、修复或在线实验。

原DRAFT申请和原始自动报告保留历史p04/本地标签；实际p05执行身份以真实导入路径、execution.json、resource.json、started/run.exit及本报告为准。原始下载文件不改写。

## 交付与复查

145件远端原件完整回收，整包SHA256：`{report['archive']['sha256']}`，download_verification.json为PASS_ARCHIVE_SHA。report_summary.json为本地只读汇总；context_results.csv含逐上下文业务/模型/时间信息，case_results.csv含原主判据。raw目录、原生日志、端点和审计证明保留在download/。

本次实际执行命令（仅作记录，不要求重跑）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p05_transport.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p05_transport.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_skeleton_gap_p05_transport.py pull
```

复查只需读取本地report_summary.json、context_results.csv与download/outputs/summary.json；不再次调用上述启动或回收入口。analyze_records.py只使用标准库核对已下载原件，不导入模型、评价器或数值库，采用独占输出避免覆盖本次汇总。

METHOD_FINAL、12终点、基础16/5/4/4、冻结对比方法及全部旧STOP保持；权重加载、前向、训练、在线MASKCO搜索及新增validation均为0。正式测试关闭、监控PAUSED，无提交推送。
'''
    with (ROOT/'RESULTS.md').open('x',encoding='utf-8') as stream:
        stream.write(text)
    save('analysis_record.json',dict(analysis_elapsed_s=time.perf_counter()-started, additional_route_evaluations=0, solver_calls=0, forwards=0, training_updates=0, raw_records_unchanged=True, completed_utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    print(json.dumps(dict(status='COMPLETE',primary=report['primary'],checks=checks,counts=counts,max_route_error=max_route_error,max_amount_error=max_amount_error,max_embedding_error=max_embedding_error),ensure_ascii=False))


if __name__ == '__main__':
    main()
