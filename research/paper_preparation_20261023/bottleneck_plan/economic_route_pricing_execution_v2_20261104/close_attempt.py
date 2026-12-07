"""Record the one-shot local stop with measured activity cost."""
from __future__ import annotations

import csv
import datetime as dt
import json
import time
from pathlib import Path

from control import save_progress


HERE = Path(__file__).resolve().parent
activity_path = HERE / "activity.json"
activity = json.loads(activity_path.read_text(encoding="utf-8"))
if activity["status"] != "ENGINEERING" or activity["numeric_started"]:
    raise RuntimeError("local stop record is only for this unstarted engineering activity")

with (HERE / "matrix_380_DISABLED.csv").open(encoding="utf-8", newline="") as stream:
    matrix = list(csv.DictReader(stream))
if len(matrix) != 380:
    raise ValueError("frozen matrix row count differs")
with (HERE / "matrix_status_380.csv").open("w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=[*matrix[0], "execution_status"])
    writer.writeheader()
    for row in matrix:
        writer.writerow({**row, "execution_status": "NOT_STARTED"})

regression = {
    "first_round": {"command": "python -B -X utf8 test_v2.py",
                    "cases": 5, "passed": 4, "failed": 1, "exit_code": 1,
                    "failure": "pricing proxy test expected (2,1); actual and correct lowest proxy is (2,3)"},
    "second_round": {"command": "python -B -X utf8 -m unittest test_v2.InterfaceAcceptance.test_pricing_proxy_uses_closed_distance_units",
                     "cases": 1, "passed": 1, "failed": 0, "exit_code": 0},
    "covered": ["four-phase single-event Budget counts", "cell and global count limits",
                "artificial LP objective and reduced-cost sign", "strict versus independent audit mismatch",
                "entry.execute control callback chain", "stop before next artificial unit",
                "controller recovery nonzero", "decision NOT_COMPLETE",
                "atomic progress replacement", "local command timeout and exit code",
                "closed-distance proxy sorting"],
    "uncovered_required": ["entry.main from arbitrary working directory with absolute paths",
                           "real_worker failure cost artifact and independent event reconciliation",
                           "dispatch to remote entry to local artifact recovery"],
    "rounds_used": 2, "acceptance": "NOT_CLOSED",
}
save_progress(HERE / "targeted_regression_v2.json", regression)

elapsed = (time.monotonic_ns() - activity["started_monotonic_ns"]) / 1e9
activity.update({
    "status": "NOT_COMPLETE", "stop_phase": "LOCAL_ENGINEERING_ACCEPTANCE",
    "stop_rule": "REQUIRED_ENTRY_AND_RECOVERY_COVERAGE_INCOMPLETE_AFTER_TWO_REGRESSION_ROUNDS",
    "first_failure": {"type": "AcceptanceGap",
                      "message": "The two permitted regression rounds did not cover the actual dispatcher, arbitrary-cwd entry, or real-worker failure ledger."},
    "engineering_actual_s": elapsed,
    "new_activity_elapsed_s": elapsed,
    "cumulative_upper_charged_s": 3242.547 + elapsed,
    "remaining_total_protection_s": 39600 - 3242.547 - elapsed,
    "engineering_remaining_s": 3600 - elapsed,
    "matrix_started": 0, "matrix_not_started": 380,
    "remote_connections": 0, "remote_deployments": 0,
    "real_instances_read": 0, "weights_loaded": 0,
    "route_evaluations": 0, "active_scope_created": False,
    "numeric_launches": 0, "automatic_retries": 0,
    "recovery": "NOT_APPLICABLE_NO_REMOTE_WORKER",
    "business_decision": "NOT_EVALUATED",
    "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
})
save_progress(activity_path, activity)

report = f"""# 经济路线定价与集合划分 attempt02

**NOT_COMPLETE。380/380 项未启动；没有业务收益判定。** 本批在本地工程验收结束，未连接服务器、部署、读取真实实例或权重，也未建立 ACTIVE scope。旧准备包和旧失败接入保持原记录。

## 工程修订

新包静态接入了冻结 B/ALNS、严格评价、独立审计、定价、LP/MIP、累计计数和控制回收接口。Budget 的同名阶段汇总只计一次；搜索时钟统一使用 `perf_counter`，实例构造在搜索时钟外，B/ALNS 为完整60秒，G/P/Z为45秒前缀加固定15秒。定价代理使用闭合仓库距离费用 U 减覆盖对偶 U；Z仅去掉对偶项。LP为 `Ax=1, x>=0`，整数仍为0/1。严格费用与审计决定最终完整解，代理和受限池LP不作业务结论。

这份代码尚未获得实际入口验收。`dispatch.py` 和 `qualify_remote.py` 仅静态生成，未执行。`approved_plan_attempt02.json`、`scope_attempt02.json`、远端作业目录和本地回收目录均未创建。

## 定点回归与停止

首次运行 5 项，4 项通过；定价排序测试把人工图的最低代理路线预期写成 `(2,1)`，实际应为 `(2,3)`。按授权只修正该预期并在第二轮重跑该用例，1 项通过。详细记录见 `targeted_regression_v2.json`。

要求的任意工作目录 `entry.main`、真实工作器失败分账、部署到回收完整链路仍缺验收。两轮回归额度已用完，因此没有进入远端资格或数值启动。尚需在另一次明确授权下完成该验收与阶段限时闭合；本次授权不用于续接。

## 费用与矩阵

|项目|秒或状态|
|---|---:|
|历史准备保守上界|2,386；`preparation_actual_s=UNKNOWN`|
|历史失败接入实耗|856.547|
|本次工程活动实耗|{elapsed:.3f}|
|累计已扣|{3242.547+elapsed:.3f}|
|39,600秒总保护剩余|{39600-3242.547-elapsed:.3f}|
|本次3,600秒工程阶段剩余|{3600-elapsed:.3f}|
|远端资格、加载、在线、后处理、回收|均未启动|

`matrix_status_380.csv` 按原矩阵顺序逐行标为 `NOT_STARTED`。逐实例、逐几何收益及费用分解、机制记录、独立后处理审计和数值费用闭合均为 `UNKNOWN/NOT_EVALUATED`，没有用0替代。监控保持 PAUSED；正式测试、训练、987项和提交推送均未启动。

## 已知问题

资格、部署、加载/JIT、原件下载的实际时限和退出链尚未走通；当前代码不能作为获准数值入口。`real_worker` 的加载/JIT和后处理阶段目前在调用返回后检查阶段时长，缺少对阻塞调用的完整前置截断。这些缺口是本批停止原因的一部分。
"""
(HERE / "RESULTS.md").write_text(report, encoding="utf-8")
print(json.dumps({"status": activity["status"], "engineering_actual_s": round(elapsed, 3),
                  "cumulative_upper_charged_s": round(activity["cumulative_upper_charged_s"], 3),
                  "remaining_total_protection_s": round(activity["remaining_total_protection_s"], 3)}))
