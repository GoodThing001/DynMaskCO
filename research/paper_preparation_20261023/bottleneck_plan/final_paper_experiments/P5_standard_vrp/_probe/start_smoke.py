# -*- coding: utf-8 -*-
"""远端启动冒烟测试（tmux，单核 30/31，只跑本任务脚本）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

VERIFY = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf"
PY = "/home/hzeng/envs/MASKCO_env/bin/python"
P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"

envs = ("export PYTHONPATH=" + P5 +
        " PYTHONIOENCODING=utf-8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "
        "MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1")

commands = {
    "p5_smoke_cada": ("exec taskset -c 30 " + PY + " -B " + VERIFY +
                      "/smoke_test.py cada > " + VERIFY + "/smoke_cada.log 2>&1"),
    "p5_smoke_rf": ("exec taskset -c 31 " + PY + " -B " + VERIFY +
                    "/smoke_test.py routefinder > " + VERIFY + "/smoke_rf.log 2>&1"),
}

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    for session, cmd in commands.items():
        full = envs + "; " + cmd
        out = transport.remote_exec(client, "tmux new-session -d -s " + session + " " + shlex.quote(full))
        print(session, "->", out or "started")
finally:
    client.close()
print("SMOKE_STARTED")
