"""Close the single attempt03 dispatch failure without relaunching it."""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from control import save_progress


here = Path(__file__).resolve().parent
activity_path = here / "execution_activity_attempt03.json"
activity = json.loads(activity_path.read_text(encoding="utf-8"))
if activity.get("status") != "NOT_COMPLETE" or activity.get("first_failure", {}).get("type") != "PermissionError":
    raise RuntimeError("attempt03 stop identity differs")
if (here / "execution_stop_closed.json").exists():
    raise FileExistsError("attempt03 stop already closed")

with (here / "matrix_380_DISABLED.csv").open(encoding="utf-8", newline="") as stream:
    rows = list(csv.DictReader(stream))
if len(rows) != 380:
    raise ValueError("frozen matrix row count differs")
with (here / "matrix_status_attempt03.csv").open("x", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=[*rows[0], "execution_status"])
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "execution_status": "NOT_STARTED"})

started = dt.datetime.fromisoformat(activity["started_utc"])
closed = dt.datetime.now(dt.timezone.utc)
upper = (closed-started).total_seconds()
if upper < activity["execution_elapsed_s"]:
    upper = activity["execution_elapsed_s"]
activity["dispatch_actual_s"] = activity["execution_elapsed_s"]
activity["post_dispatch_report_actual_s"] = "UNKNOWN"
activity["execution_and_reporting_upper_bound_s"] = round(upper, 3)
activity["cumulative_upper_charged_s"] = round(6807.359+upper, 3)
activity["remaining_total_s"] = round(39600-activity["cumulative_upper_charged_s"], 3)
activity["remote_connections"] = 0
activity["remote_deployments"] = 0
activity["remote_qualification"] = "PENDING"
activity["weights_loaded"] = 0
activity["real_instances_read"] = 0
activity["numeric_launches"] = 0
activity["matrix_started"] = 0
activity["matrix_not_started"] = 380
activity["active_scope_created"] = False
activity["worker_exit_code"] = None
activity["recovery"] = "NOT_APPLICABLE_NO_REMOTE_ARTIFACTS"
activity["closed_utc"] = closed.isoformat()

report = f"""# 经济路线定价 attempt03 单次执行停止

**NOT_COMPLETE；380/380项未启动，业务判定NOT_EVALUATED。** 已按获批命令调用调度入口一次，主进程退出码1。首次SSH连接在本机返回 `PermissionError: [WinError 10013] 以一种访问权限不允许的方式做了一个访问套接字的尝试。` 原因与阶段保存在 `execution_activity_attempt03.json`。

连接未建立，远端资格、人工往返、部署、scope创建、权重加载、真实实例读取、路线评价及数值工作器均为0或未开始。无远端原件，回收为NOT_APPLICABLE；不存在远端回收失败。没有调用第二次调度入口。

|费用|秒|
|---|---:|
|继承历史及attempt03工程扣账|6,807.359|
|本次调度命令实耗|{activity['dispatch_actual_s']:.3f}|
|启动至停止报告的保守覆盖上界|{upper:.3f}|
|累计按上界扣账|{6807.359+upper:.3f}|
|39,600秒总保护剩余|{39600-6807.359-upper:.3f}|

调度命令实耗和报告覆盖上界分开记录；报告开销的独立实测值为UNKNOWN，不将上界冒称实测。工程剩额35.188秒仍不可转入数值阶段。`matrix_status_attempt03.csv`逐行保存全部NOT_STARTED状态。逐实例/几何差额、品质/距离/制冷分解、新列机制、独立审计和数值费用均为UNKNOWN/NOT_EVALUATED。

原v3本地验收、attempt02及更早原件保持原身份。METHOD_FINAL、12份终点、16/5/4/4和旧STOP不变；正式测试关闭，监控PAUSED，无提交推送。
"""
(here / "EXECUTION_STOP.md").write_text(report, encoding="utf-8")
save_progress(activity_path, activity)
save_progress(here / "execution_stop_closed.json", {
    "status": "NOT_COMPLETE", "dispatch_exit_code": 1,
    "first_failure": activity["first_failure"],
    "dispatch_actual_s": activity["dispatch_actual_s"],
    "execution_and_reporting_upper_bound_s": activity["execution_and_reporting_upper_bound_s"],
    "cumulative_upper_charged_s": activity["cumulative_upper_charged_s"],
    "remaining_total_s": activity["remaining_total_s"],
    "matrix_started": 0, "recovery": activity["recovery"]})
print(json.dumps({"status": activity["status"], "dispatch_actual_s": activity["dispatch_actual_s"],
                  "upper_s": activity["execution_and_reporting_upper_bound_s"],
                  "remaining_total_s": activity["remaining_total_s"]}))
