"""Summarize run02 original artifacts without any numerical model or route calls."""
import csv
import datetime
import json
from pathlib import Path

E = Path(__file__).resolve().parents[1]
LOCAL = E / 'results/static_delivery/economic_action_readout_20261025/run02'
PRIOR = LOCAL.parent / 'run01'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def table(path, rows):
    with path.open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def main():
    plan = read(LOCAL / 'execution.json'); completion = read(LOCAL / 'outputs/completion.json')
    if completion['status'] != 'NOT_COMPLETE' or completion['completed_heads'] or completion['completed_cells']:
        raise ValueError('this closeout describes only the observed pre-fitting failure')
    destination = LOCAL / 'analysis'; destination.mkdir(exist_ok=False)
    download = read(LOCAL / 'download_verification.json')
    roots = read(LOCAL / 'root_download_verification.json')
    source = read(LOCAL / 'postrun_identity.json')
    resource = read(LOCAL / 'outputs/resource_admission.json')
    prior = read(PRIOR / 'analysis/failure_closeout.json')
    expected_execution = plan['cache_reuse']['files']['execution.json']
    if roots['actual_execution_sha'] != expected_execution:
        raise ValueError('actual original execution identity differs')
    if (download['status'], roots['status'], source['status']) != (
            'PASS_SHA', 'PASS_ROOT_SHA_STOPPED_PROCESSES', 'PASS'):
        raise ValueError('recovery evidence incomplete')
    updates = sum(len(p.read_text().splitlines()) for p in (LOCAL / 'outputs/P1/heads').glob('*/training.jsonl'))
    if updates != 0 or completion['full_offline_forwards'] != 0:
        raise ValueError('the observed no-new-update/forward record differs')
    stamp = lambda name: datetime.datetime.fromisoformat((LOCAL / name).read_text().strip().replace('Z', '+00:00'))
    shell = (stamp('finished_utc.txt') - stamp('started_utc.txt')).total_seconds()
    summary = dict(status='NOT_COMPLETE', reason=completion['error'], main_exit_code=1,
        method_decision='NOT_COMPLETE', engineering_failure=True, scientific_failure=False,
        regression=read(LOCAL / 'regression.json'), preflight=read(LOCAL / 'preflight.json'),
        cache_local_source_verified=read(LOCAL / 'cache_source_verification.json')['status'],
        remote_cache_provenance_complete=False, source_cache_contexts=16,
        wrong_execution_path=plan['cache_reuse']['path'] + '/execution.json',
        actual_execution_path=roots['actual_execution_path'], actual_execution_sha=roots['actual_execution_sha'],
        new_backbone_forwards=0, new_embedding_extractions=0, new_head_updates=0,
        completed_final_heads=0, P1_gate_decision='NOT_COMPLETE',
        new_route_evaluations=0, new_labels=0, completed_P2_units=0, P2_primary_delta_U=None,
        inherited_run01=dict(status='NOT_COMPLETE', full_forwards=16, head_updates=1,
            shell_wall_seconds=prior['actual_shell_wall_seconds'], extraction_seconds=prior['extraction_stage_seconds'],
            failure_record_seconds=prior['actual_failure_record_elapsed_seconds'], end_frozen_audit_completed=False),
        cumulative_actual_head_updates=1, requested_new_head_updates=3600,
        would_have_been_cumulative_updates_if_complete=3601,
        run02=dict(failure_record_seconds=completion['seconds'], shell_wall_seconds=shell,
            resource=resource, output_files_sha_verified=download['files'], root_files_sha_verified=roots['root_files'],
            payload_files_unchanged=source['payload_files'], own_worker_pids=roots['own_worker_pids'],
            own_tmux_present=roots['tmux_present'], retry=False),
        base_budget=[16, 5, 4, 4], validation_added=0, monitor='PAUSED', formal_test='CLOSED',
        METHOD_FINAL_replaced=False, old_12_endpoints_unchanged=True, existing_STOPs_unchanged=True)
    heads = [dict(id=h['id'], train_group=h['label_training_group'], evaluate_group=h['evaluation_group'],
        status='NOT_STARTED', requested_updates=600, actual_updates=0, final_parameter_path=None,
        heldout_regret_U=None) for h in plan['prepared_heads']]
    units = [dict(id=c['id'], case=c['case'], arm=c['arm'], search_seed=c['seed'], regime=c['regime'],
        status='NOT_STARTED', U=None, quality_loss_U=None, distance_U=None, refrigeration_U=None,
        reconstructions=None, backbone_forwards=None) for c in plan['cells']]
    metrics = [dict(case=c, arm=a, status='NOT_COMPLETE', action_regret_U=None,
        no_feasible_shortlist=None, best_coverage_at8=None) for c in ('r101', 'r201', 'rc101', 'rc201') for a in ('B', 'Q', 'T', 'S')]
    save(destination / 'summary.json', summary)
    table(destination / 'head_summary.csv', heads)
    table(destination / 'per_unit.csv', units)
    table(destination / 'P1_heldout.csv', metrics)
    report = f'''# 冻结主干经济动作读出run02

状态：**NOT_COMPLETE**，主退出1；P1收益判定未完成，P2未启动。

## 工程修复与运行结果

head_update统一使用head_elapsed_s，整批elapsed_s由真实progress记录器维护。新增唯一无数据回归用例实际走过head_update事件函数、真实记录器和日志输出，同时核对两个时间字段。本地1/1通过，实际载荷远端限定预检1/1通过；原P0及六项未受影响集成测试仅继承记录，没有重跑。

run02的缓存入口错误地读取run01/execution.json，原远端配置实际位于run01/workspace/execution.json。其实际SHA与本地锁定原配置一致；不是缓存缺失或数值不匹配。这个路径映射错误由本次缓存集成引入。主作业在缓存来源核对阶段停止，未进入六头拟合。资源准入通过，未触发时间或数值额度保护。

|项目|run02实际|原申请|
|---|---:|---:|
|新增完整主干前向/嵌入抽取|0|0|
|头部Adam更新|0|3600|
|600步终点|0|6|
|P2求解|0|64（P1通过才启用）|
|新增路线评价/标签|0|P1为0|

原16份缓存的本地摘要、映射、WM源状态CE、f0_r0/seed2000/final1440和原身份检查记录核对通过。远端来源核对因配置路径失败而未完成，不能写成远端缓存准入通过。没有重抽取、重新评价或采集标签，也没有恢复run01旧一步优化器状态。

六头参数与逐实例留组指标均未生成；缺失保持null/空值，见analysis/head_summary.csv及analysis/P1_heldout.csv。64项均NOT_STARTED，见analysis/per_unit.csv。P1的25%遗憾、逐实例、Q/S消融、可行top8和完整性门槛均未完成一次性判定；不将工程失败解释成研究假设无效，不进入P2。

## 成本分账与资源

|批次|真实主干抽取|实际头部更新|最终头|P2单元|shell墙钟|
|---|---:|---:|---:|---:|---:|
|run01历史失败|16|1|0|0|{prior['actual_shell_wall_seconds']:.0f}s|
|run02本批失败|0|0|0|0|{shell:.0f}s|

run01历史抽取阶段{prior['extraction_stage_seconds']:.6f}s，首头唯一更新记录包含编译；run02失败记录时点{completion['seconds']:.6f}s，shell墙钟按秒级UTC计算、包含启动与收尾，二者不是可相加的独立分项。两批累计实际更新仍为1；3601仅为本批完整完成时的预期累计值。run01原NOT_COMPLETE、日志、缓存、载荷、成本和未完成的末端冻结核对全部保留，未补称通过。

run02使用CPU3／线程1，{resource['cpu_model']}；共享{resource['gpu_name']} GPU{resource['gpu_index']}，UUID {resource['gpu_uuid']}。一次准入空余显存{resource['gpu_free_mib']:.0f}MiB、RAM {resource['available_ram_gib']:.3f}GiB、磁盘{resource['free_disk_gib']:.3f}GiB。采样为短作业资源观测，不代表训练峰值或任务独占能耗。部署、回收时间戳保存在transport_events.jsonl；具体载荷和实际命令在上传前锁定于payload_manifest.json、locked_commands.json。

63件载荷上传并逐件核对；结束后身份一致。5件输出与7件根文件下载SHA通过，原退出码及failure.log保留。自有工作器0个，tmux已退出；未停止其他任务。

## 交付与边界

本批按零自动重试规则停止，未在失败后修改或重新上传实际载荷。原日志错误修复的回归结果通过，但缓存数值执行未完成；没有动作监督业务收益证据。后续执行需要另行授权。

METHOD_FINAL、12份终点、预算16/5/4/4及既有STOP保持，validation新增0；监控PAUSED，第二训练根、ALNS/DeepACO比较和正式测试未开启，无提交或推送。

已执行命令：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py prepare
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run02.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout_run02.py
```

execute仅执行过一次，不可重跑。完整缺项和失败身份见analysis/summary.json及outputs/completion.json。
'''
    with (LOCAL / 'RESULTS.md').open('x', encoding='utf-8') as stream:
        stream.write(report)
    print(json.dumps(dict(status=summary['status'], actual_new_updates=0,
        cumulative_actual_updates=1, P2_cells=0, output=str(LOCAL)), ensure_ascii=False))


if __name__ == '__main__':
    main()
