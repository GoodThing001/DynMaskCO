"""Close the attempt03 local engineering ledger and disabled handoff."""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

from control import save_progress
from dispatch import (AUTHORIZATION, HERE, LOCAL_OUT, REMOTE_OUT, REMOTE_PACKAGE,
                      REMOTE_ROOT, REMOTE_EXT, CATALOG)
from entry import ROOT, EXT


activity_path = HERE/"activity.json"
activity = json.loads(activity_path.read_text(encoding="utf-8"))
if activity["status"] not in ("ENGINEERING", "LOCAL_ACCEPTANCE"):
    raise RuntimeError("attempt03 engineering ledger cannot be closed")
if LOCAL_OUT.exists():
    raise RuntimeError("formal attempt03 numerical output must not exist")
elapsed = (time.monotonic_ns()-activity["started_monotonic_ns"])/1e9
if elapsed > 2062.047:
    activity["status"] = "NOT_COMPLETE"
    activity["stop_reason"] = "ENGINEERING_STAGE_LIMIT"
    save_progress(activity_path, activity)
    raise RuntimeError("attempt03 engineering protection exhausted")

test_names = sorted(line.split("def ",1)[1].split("(",1)[0]
    for line in (HERE/"test_local_acceptance.py").read_text(encoding="utf-8").splitlines()
    if line.startswith("    def test_"))
acceptance = {
    "status": "LOCAL_ACCEPTANCE", "case_count": len(test_names),
    "passed": test_names,
    "initial_fixture_issue": "External system temp directory denied chdir; affected entry test passed from the allowed project-external temporary root.",
    "verification": [
        "entry.main disabled and enabled artificial boundary from outside project cwd",
        "entry preflight failure persisted with original exception and exit code",
        "RealBindings load, cell, overhead, and post-audit failure ledgers",
        "controller stops before next artificial unit",
        "dispatch preflight, connect, launch, nonzero exit, timeout, pack failure, and complete recovery",
        "POSIX remote paths and checkpoint.json artifact permission",
        "final worker progress then one pack, download verification, and no overwrite",
        "bounded blocking call, owned worker exit/timeout, budget arithmetic, shared recovery deadline"],
    "remote_dependencies": "PENDING", "remote_resources": "PENDING",
    "remote_checkpoint_readability": "PENDING", "remote_transport_roundtrip": "PENDING",
    "real_instances_read": 0, "weights_loaded": 0, "remote_connections": 0,
    "numeric_launches": 0, "active_scope_files_created": 0,
}
save_progress(HERE/"LOCAL_ACCEPTANCE.json", acceptance)

disabled = {
    "status": "PREPARED_NOT_AUTHORIZED", "enabled": False, "authorization": "NOT_AUTHORIZED",
    "approval_file": str(HERE/"authorization_attempt03_PENDING.json"),
    "root": str(ROOT), "extension": str(EXT), "package": str(HERE),
    "entry": str(HERE/"dispatch.py"),
    "matrix": str(HERE/"matrix_380_DISABLED.csv"),
    "recipe": str(HERE/"recipe_DISABLED.json"),
    "remote_root": REMOTE_ROOT.as_posix(), "remote_extension": REMOTE_EXT.as_posix(),
    "remote_package": REMOTE_PACKAGE.as_posix(), "remote_output": REMOTE_OUT.as_posix(),
    "local_recovery": str(LOCAL_OUT),
    "checkpoint_catalog": str(CATALOG),
    "checkpoint_directory": "/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint",
    "checkpoint_scope_artifact": "/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_adapt_repeat_20261022/repeat02/outputs/panel/training/f0_r0/checkpoint/checkpoint.json",
    "checkpoint_id": "f0_r0", "train_seed": 2000, "steps": 1440,
    "cases": 38, "fold": 0, "role": "train", "search_seeds": [8100,8101],
    "arms": ["B60","G","P","Z","ALNS60"], "units": 380,
    "historical_debit_s": 4780.500, "historical_preparation_actual_s": "UNKNOWN",
    "historical_preparation_upper_s": 2386,
    "engineering_actual_s": "FROM_ACTIVITY_JSON",
    "unspent_engineering_s": "FROM_ACTIVITY_JSON",
    "overall_limit_s": 39600,
    "stage_limits_s": {"qualification_and_integration":900,"load_JIT":1800,
        "online_nominal":22800,"matrix_outside_search":1200,
        "post_audit_and_cost":1800,"pack_download_report":1800},
    "global_protection_spare_s": 2457.453,
    "remote_qualification": "PENDING",
    "active_scope": "NOT_CREATED",
}
save_progress(HERE/"execution_DISABLED.json", disabled)

command = f"python -B -X utf8 \"{HERE/'dispatch.py'}\" --authorize {AUTHORIZATION} --approval-file \"{HERE/'authorization_attempt03_PENDING.json'}\" --engineering-ledger \"{activity_path}\""
handoff = f"""# attempt03 连续执行命令：DISABLED

本轮无数值启动授权。下列批准文件目前不存在；只有用户随后明确批准 attempt03 单次执行，才可建立该文件并运行这一条命令。不得运行 execution_DISABLED.json 或直接调用 entry.py/run_cell。

{command}

绝对入口：{HERE/'dispatch.py'}
唯一远端数值入口：{REMOTE_PACKAGE/'entry.py'}
远端新输出：{REMOTE_OUT}
本地回收：{LOCAL_OUT}
固定检查点：{disabled['checkpoint_directory']}
许可 artifact.path：{disabled['checkpoint_scope_artifact']}

启动后由同一调度器连续完成：一次远端资格及人工传输往返（计入900秒）→依赖/资源/fold0原数据/原检查点元数据和许可核对→单次启动entry.py→按原序380项→独立后处理审计→逐记录费用闭合→确认本批工作器退出→一次打包、本地下载核对与报告→唯一业务判定。资格失败不读取权重或搜索，不排队、不降门槛。远端依赖、资源和实际传输当前均为PENDING。

矩阵为38例fold0/train×种子8100/8101×B60/G/P/Z/ALNS60。f0_r0训练种子2000、1440步。每臂独立60秒；G/P/Z原B前缀45秒、扩展15秒。邻居12、束宽32、最长5客、两轮，每轮2000扩展/96精确请求/24新列。单元与全局调用上限沿用原BUDGET_DRAFT；独立任务、缓存、时钟和随机流，不共享前缀。

总保护39600秒，先扣历史4780.500秒和本次工程实际耗时。未来阶段900/1800/22800/1200/1800/1800秒分别限额，打包、下载、核对、报告共用最后1800秒。保护余量2457.453秒不能换新单元、延长60秒、重试或扩额。跨机器只传剩余秒数，各自建立本机截止，不比较monotonic值。

完整380项且审计、费用及回收闭合后，按每例两种子平均、R/RC内实例等权、两几何等权判定：G−B≥25 U且R/RC均正、至少20/38例改善、最差≥−25 U；G−P/G−Z均正；G−ALNS≥25 U且R/RC均正。完整未通过为STOP_FIXED_RECIPE；工程、缺项、审计、费用或回收失败为NOT_COMPLETE，原失败和回收失败分列。数值启动后零自动重试、零修复重启、零扩额。

METHOD_FINAL、12终点、16/5/4/4及旧STOP保持。正式测试与监控关闭；不提交或推送。
"""
(HERE/"CONTINUE_DISABLED.txt").write_text(handoff, encoding="utf-8")

elapsed = (time.monotonic_ns()-activity["started_monotonic_ns"])/1e9
if elapsed > 2062.047:
    activity["status"] = "NOT_COMPLETE"
    activity["stop_reason"] = "ENGINEERING_STAGE_LIMIT"
    save_progress(activity_path, activity)
    raise RuntimeError("attempt03 engineering protection exhausted")
disabled["engineering_actual_s"] = round(elapsed,3)
disabled["unspent_engineering_s"] = round(2062.047-elapsed,3)
disabled["cumulative_upper_charged_s"] = round(4780.500+elapsed,3)
disabled["remaining_total_s"] = round(39600-4780.500-elapsed,3)
save_progress(HERE/"execution_DISABLED.json", disabled)
activity.update({"status":"LOCAL_ACCEPTANCE", "engineering_actual_s":round(elapsed,3),
    "engineering_remaining_s":round(2062.047-elapsed,3),
    "unspent_engineering_s":round(2062.047-elapsed,3),
    "cumulative_upper_charged_s":round(4780.500+elapsed,3),
    "remaining_total_s":round(39600-4780.500-elapsed,3),
    "remote_qualification":"PENDING","active_scope_created":False,
    "numeric_launches":0,"matrix_started":0,"matrix_not_started":380,
    "closed_utc":dt.datetime.now(dt.timezone.utc).isoformat()})
report = f"""# 经济路线定价 attempt03 工程交付

**PREPARED_NOT_AUTHORIZED / LOCAL_ACCEPTANCE。** 固定380项全部未启动；无服务器连接、真实实例/权重读取或ACTIVE scope。正式数值结果目录未创建。旧attempt02及更早记录保持原状态。

本包的[实际本地入口](dispatch.py)将POSIX远端地址、检查点文件许可、一次性工作器退出证明、最终落盘后打包及本地核对接到同一链。原计数、60秒搜索、货币单位定价代理、LP/整数定义及决策门槛保持。真实服务器资格仍为PENDING。

[LOCAL_ACCEPTANCE.json](LOCAL_ACCEPTANCE.json)逐项记录{len(test_names)}个无数据验收用例。测试边界替换了昂贵计算与SSH/SFTP；实际entry.main、RealBindings失败子账、调度失败/恢复、最终状态打包、阶段截止和预算算术均通过人工夹具。本地通过不代表远端依赖、资源、检查点可读性或传输已验证。

|费用项目|秒|
|---|---:|
|历史准备保守上界；实耗UNKNOWN|2386.000|
|历史失败接入|856.547|
|attempt02工程|1537.953|
|本次attempt03工程实耗|{elapsed:.3f}|
|累计已扣|{4780.500+elapsed:.3f}|
|39,600秒总保护剩余|{39600-4780.500-elapsed:.3f}|
|本次2,062.047秒工程剩余|{2062.047-elapsed:.3f}|

[execution_DISABLED.json](execution_DISABLED.json)及原序380行矩阵仍禁用。[CONTINUE_DISABLED.txt](CONTINUE_DISABLED.txt)写明另获明确授权后的唯一连续命令；所需批准文件当前不存在。业务判定NOT_EVALUATED，品质/距离/制冷分解及数值费用UNKNOWN。METHOD_FINAL、12终点、16/5/4/4与旧STOP保持，监控PAUSED，正式测试关闭，无提交推送。
"""
(HERE/"RESULTS.md").write_text(report, encoding="utf-8")
save_progress(activity_path, activity)
print(json.dumps({"status":activity["status"],"engineering_actual_s":activity["engineering_actual_s"],
                  "cumulative_upper_charged_s":activity["cumulative_upper_charged_s"],
                  "remaining_total_s":activity["remaining_total_s"],"local_cases":len(test_names)}))
