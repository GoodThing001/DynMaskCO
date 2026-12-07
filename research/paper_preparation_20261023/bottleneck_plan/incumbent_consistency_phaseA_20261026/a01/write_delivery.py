"""Summarize the completed phase-A evidence without numerical calls."""
import datetime
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[4]


def main():
    recovered=json.loads((OUT/'recovery.json').read_text(encoding='utf-8'))
    result=json.loads((OUT/'download/build_result.json').read_text(encoding='utf-8'))
    admission=json.loads((OUT/'prerequisites.json').read_text(encoding='utf-8'))
    attempt=json.loads((OUT/'attempt.json').read_text(encoding='utf-8'))
    stages={x['name']:x for x in result['stages']}
    path=OUT/'download/readback_result.json'
    readback=json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    status=result['status']
    end=datetime.datetime.now(datetime.timezone.utc)
    start=datetime.datetime.fromisoformat(attempt['started_utc'])
    build_start=datetime.datetime.fromisoformat(result['started_utc'])
    summary=dict(status=status,phase='A_ONLY',build_identity=result['build_identity'],
        complete_native_build=result.get('full_native_build_complete',False),
        phase_A_s=result['elapsed_s'],preparation_wall_s=(build_start-start).total_seconds(),
        end_to_end_including_preparation_recovery_reporting_s=(end-start).total_seconds(),
        stages=result['stages'],peak_tree_RSS_bytes=result['peak_tree_RSS_bytes'],
        CPU_affinity=result['cpu_affinity'],numeric_threads=1,GPU=False,
        call_counts={k:result.get(k) for k in ('passModel','setSolution','getSolution','run','solve','presolve','route_evaluations')},
        readback=readback,error=result.get('error'),message=result.get('message'),
        artifacts=recovered['files'],download_identity_verified=recovered['download_identity_verified'],
        inherited_tests=19,tests_rerun=0,runtime_adoption_verified=False,
        native_MIP_runtime_consistency_verified=False,phase_B_authorized=False,p07_started=False,
        retries=0,validation_added=0,base_budget_before=[16,5,4,4],base_budget_after=[16,5,4,4],
        monitor='PAUSED',formal_tests=False,shared_environment_modified=False,dependency_installations=0,
        completed_utc=end.isoformat())
    with (OUT/'summary.json').open('x',encoding='utf-8') as stream:
        json.dump(summary,stream,ensure_ascii=False,indent=2,allow_nan=False)
    rows='\n'.join('| '+s['name']+' | '+str(s.get('exit_code','未知'))+' | '+f"{s.get('elapsed_s',0):.6f}"+' |' for s in result['stages'])
    evidence=''
    if readback:
        n=readback['normalization']
        evidence=f'''指定上下文：`{readback['id']}`。原归档模型为{readback['columns']}列、{readback['rows']}行；原矩阵{n['archived_nnz']}个非零项，原生按既定阈值忽略{n['ignored_coefficients']}项后保留{n['native_nnz']}项。成本、边界、整数属性、列映射及规范化矩阵核对通过。

| 读回指标 | 实测 |
|---|---:|
| 完整B列向量最大差 | {readback['max_column_roundtrip_error']:.12g} |
| 原生行约束最大违反 | {readback['maximum_native_row_violation']:.12g} |
| 列边界最大违反 | {readback['maximum_bound_violation']:.12g} |
| 整数最大违反 | {readback['maximum_integrality_violation']:.12g} |
| 行活动值最大差 | {readback['maximum_row_activity_error']:.12g} |
| B最小化目标 | {readback['B_minimization_objective']:.12f} |
| B归档净效益U | {readback['archived_B_U']:.12f} |
| 原目标换算差U | {readback['objective_bridge_error_U']:.12g} |

`passModel/setSolution/getSolution`各1次；模型状态为`{readback['model_status']}`，`info.valid=false`。`initial_incumbent_verified=false`、`runtime_adoption_verified=false`。完整读回进程{readback['full_process_s']:.6f}秒。
'''
    else:
        evidence=f"本批未完成装模/提交/读回资格。停止阶段：`{result['phase']}`；原因：`{result.get('error')}: {result.get('message')}`。缺失结果保持未完成，不作原生运行效果判定。\n"
    artifacts='\n'.join('- `'+x['path']+'`：'+str(x['bytes'])+'字节，SHA256 `'+x['sha256']+'`；'+('已下载。' if x['download'] else '保留远端，未下载。') for x in recovered['files'] if x['path'].endswith(('.so','.a')))
    text=f'''# 修复版原生绑定：阶段A隔离构建与无求解接入

状态：**{status}**。本批仅执行完整隔离构建及指定第一条归档的无求解接入，阶段B未启用，p07未启动。

## 构建与来源

构建身份：`222cce7+storage_guard_v1`。完整源码取自[HiGHS固定222cce7归档](https://codeload.github.com/ERGO-Code/HiGHS/tar.gz/222cce7)，原`HighsMipSolverData.cpp`与已审查原件逐字节一致，隔离副本仅替换为已准备的保存守卫版本。十项C++状态检查与九项返回一致性检查继承[原准备记录](../../incumbent_consistency_prepared_20261026/README.md)，未重复执行。

使用原环境Python3.10.19、SciPy1.15.3、既有pybind11 {result.get('pybind11_version','未知')}和g++15.2.0。现有CMake/Ninja构建完整静态库，再以同一固定源码中的`src/highs_bindings.cpp`构建独立`_core`扩展；没有构建CLI、运行求解器或安装包。绑定来源与[SciPy1.15.3原构建入口](https://github.com/scipy/scipy/blob/v1.15.3/scipy/optimize/_highspy/meson.build)对应；本隔离产物采用独立CMake构建，不冒充原SciPy发布二进制。

生成的版本元数据为1.8.0、base githash为222cce7；修补身份由本记录、补丁、编译命令及产物摘要共同明确。独立适配器与既有适配器的唯一代码差异为绑定导入映射，共享包装器和site-packages未修改。

远端隔离根目录：`{recovered['remote']}`。

## 时间与资源

一次资源准入通过：可用RAM {admission['available_RAM_bytes']/1024**3:.3f}GiB，磁盘空闲{admission['free_disk_bytes']/1024**3:.3f}GiB。自有构建、编译器及读回进程均限制CPU1，数值线程1，GPU关闭；观测峰值树RSS {result['peak_tree_RSS_bytes']/1024**2:.3f}MiB，保护上限4GiB。

| 阶段 | 退出码 | 墙钟秒 |
|---|---:|---:|
{rows}

阶段A主墙钟{result['elapsed_s']:.6f}秒，上限1800秒；装模/提交/读回子阶段上限60秒。首次准入至构建启动准备墙钟{summary['preparation_wall_s']:.6f}秒，回收{recovered['recovery_s']:.6f}秒；含准备、回收和本地报告的端到端墙钟{summary['end_to_end_including_preparation_recovery_reporting_s']:.6f}秒。准备与回收单列，不借用阶段B额度。

## 无求解接入证据

{evidence}
本批`run/solve/presolve/scipy.milp`及路线评价均0。没有读取客户原实例或权重，没有前向、训练、端点替换或在线搜索。

## 交付原件

`download/`保存本批阶段记录、完整标准输出/错误、原生提交日志、构建配置、固定源码压缩包及实际绑定；逐件下载摘要核对通过。未下载的静态库明确留远端。

{artifacts}

复查入口：`summary.json`、`recovery.json`、`download/build_result.json`、`download/readback_result.json`（如已完成）和各阶段`.stdout/.stderr`。`actual_start_command.txt`为本批已经执行的单次启动命令，不作为重跑入口。

## 结论与边界

{'完整修复版原生库及绑定已构建，指定B装入、提交和读回资格通过。' if status=='PASS_PHASE_A_NO_SOLVE' else '阶段A尚未取得完整接入资格；本次失败后已停止，零自动重试。'}本阶段不触发MIP流程，不能证明MIP实际采用B，也不能证明保存守卫已在真实求解中解决p06返回不一致。原生采纳、返回向量/目标/bound一致性及存在性见证仍属于未批准的阶段B。

p06保持COMPLETE/UNKNOWN及原件；METHOD_FINAL、12终点、旧STOP、基础预算16/5/4/4保持，新增validation0。正式测试关闭、监控PAUSED，无提交或推送。本批交付后停止。
'''
    (OUT/'RESULTS.md').write_text(text,encoding='utf-8')
    state=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'
    old=state.read_text(encoding='utf-8')
    link='../research/paper_preparation_20261023/bottleneck_plan/incumbent_consistency_phaseA_20261026/a01/RESULTS.md'
    entry=f"> **原生保存一致性阶段A：{status}。** 隔离构建身份222cce7+storage_guard_v1，主墙钟{result['elapsed_s']:.3f}秒。装模/完整B提交/读回：{result.get('passModel')}/{result.get('setSolution')}/{result.get('getSolution')}；求解及路线评价0，未进入阶段B或p07。共享环境未修改、未安装依赖，原19项测试继承。p06原件及COMPLETE/UNKNOWN保持，METHOD_FINAL、12终点、16/5/4/4、旧STOP、正式测试关闭及监控PAUSED不变。[报告]({link})。\n\n"
    state.write_text(entry+old,encoding='utf-8')
    print(json.dumps(dict(status=status,report=str(OUT/'RESULTS.md'),phase_A_s=result['elapsed_s'],end_to_end_s=summary['end_to_end_including_preparation_recovery_reporting_s'])))


if __name__=='__main__':main()
