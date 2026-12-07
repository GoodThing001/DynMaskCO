# -*- coding: utf-8 -*-
"""上传并启动正式验证作业（tmux，单核 30/31）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

LOCAL = ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe"
VERIFY = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf"

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    with client.open_sftp() as sftp:
        for name in ("job_cada.sh", "job_rf.sh"):
            sftp.put(str(LOCAL / name), VERIFY + "/" + name)
    # 两个 tmux 会话：cada 在核 30、routefinder 在核 31（任务指定空闲核）
    for session, core, job in (("p5_verify_cada", 30, "job_cada.sh"),
                               ("p5_verify_rf", 31, "job_rf.sh")):
        cmd = "exec taskset -c %d bash %s/%s" % (core, VERIFY, job)
        out = transport.remote_exec(client, "tmux new-session -d -s " + session + " " + shlex.quote(cmd))
        print(session, "->", out or "started")
finally:
    client.close()
print("VERIFY_STARTED")
