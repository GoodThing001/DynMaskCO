# -*- coding: utf-8 -*-
"""seed=1 复跑（确定性检验：贪心解码应与 seed=0 结果一致）。"""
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

# 每个方法一个 tmux：cvrp + vrptw 各以 seed=1 复跑
cada_cmd = (
    envs + "; " + PY + " -B " + VERIFY + "/verify_runner.py --method cada --objective cvrp --seed 1 --out " +
    VERIFY + "/res_cada_cvrp_s1.json; " + PY + " -B " + VERIFY +
    "/verify_runner.py --method cada --objective vrptw --seed 1 --out " + VERIFY + "/res_cada_vrptw_s1.json")
rf_cmd = (
    envs + "; " + PY + " -B " + VERIFY + "/verify_runner.py --method routefinder --objective cvrp --seed 1 --out " +
    VERIFY + "/res_rf_cvrp_s1.json; " + PY + " -B " + VERIFY +
    "/verify_runner.py --method routefinder --objective vrptw --seed 1 --out " + VERIFY + "/res_rf_vrptw_s1.json")

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    for session, core, cmd in (("p5_seed1_cada", 30, cada_cmd),
                               ("p5_seed1_rf", 31, rf_cmd)):
        out = transport.remote_exec(client, "tmux new-session -d -s " + session + " " +
                                    shlex.quote("exec taskset -c %d bash -c %s" % (core, shlex.quote(cmd))))
        print(session, "->", out or "started")
finally:
    client.close()
print("SEED1_STARTED")
