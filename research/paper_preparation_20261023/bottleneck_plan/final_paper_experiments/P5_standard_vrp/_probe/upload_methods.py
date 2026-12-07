# -*- coding: utf-8 -*-
"""上传 CaDA/RouteFinder 适配模块到远端 external01/methods 与验证目录（SFTP）。"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

LOCAL = ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp"
REMOTE_METHODS = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
REMOTE_VERIFY = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf"

plan = []  # (local_path, remote_path)
for p in sorted((LOCAL / "methods").rglob("*.py")):
    rel = p.relative_to(LOCAL / "methods").as_posix()
    # 只上传本任务的文件（父 agent 在并行维护 am/pomo/car/deepaco/mvmoe/rrnco 等，
    # 避免覆盖它们远端的版本）
    if rel.split("/")[0] in ("cada.py", "routefinder.py", "_mtvrp_common.py",
                             "_vendor"):
        plan.append((p, REMOTE_METHODS + "/" + rel))
for name in ("verify_runner.py", "smoke_test.py"):
    plan.append((LOCAL / "_probe" / name, REMOTE_VERIFY + "/" + name))

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    import posixpath
    with client.open_sftp() as sftp:
        # 确保远端目录树存在
        dirs = sorted({posixpath.dirname(dst) for _src, dst in plan})
        for d in dirs:
            parts = d.split("/")
            cur = ""
            for part in parts:
                if not part:
                    continue
                cur += "/" + part
                try:
                    sftp.stat(cur)
                except FileNotFoundError:
                    sftp.mkdir(cur)
        for src, dst in plan:
            sftp.put(str(src), dst)
            print("uploaded", src.relative_to(LOCAL), "->", dst)
finally:
    client.close()
print("UPLOAD_DONE", len(plan), "files")
