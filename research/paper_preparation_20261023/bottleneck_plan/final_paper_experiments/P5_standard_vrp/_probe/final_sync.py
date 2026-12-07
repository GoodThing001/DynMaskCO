# -*- coding: utf-8 -*-
"""最终同步：上传全部本任务文件 + 复跑一次确认终态 + 下载结果留档。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

LOCAL = ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp"
REMOTE_METHODS = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
VERIFY = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf"
P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    import posixpath
    with client.open_sftp() as sftp:
        plan = []
        for p in sorted((LOCAL / "methods").rglob("*.py")):
            rel = p.relative_to(LOCAL / "methods").as_posix()
            if rel.split("/")[0] in ("cada.py", "routefinder.py", "_mtvrp_common.py", "_vendor"):
                plan.append((p, REMOTE_METHODS + "/" + rel))
        for name in ("verify_runner.py", "smoke_test.py"):
            plan.append((LOCAL / "_probe" / name, VERIFY + "/" + name))
        for d in sorted({posixpath.dirname(dst) for _s, dst in plan}):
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
        print("synced", len(plan), "files")

    # 终态复跑一次（RF vrptw，约 40s，直接 exec）
    cmd = ("exec taskset -c 31 env PYTHONPATH=" + P5 +
           " PYTHONIOENCODING=utf-8 OMP_NUM_THREADS=1 /home/hzeng/envs/MASKCO_env/bin/python -B " +
           VERIFY + "/verify_runner.py --method routefinder --objective vrptw --seed 0 --out " +
           VERIFY + "/res_rf_vrptw_final.json")
    out = transport.remote_exec(client, cmd)
    print(out)

    # 下载全部结果 JSON + 冒烟日志到本地留档
    results_dir = LOCAL / "_probe" / "results"
    results_dir.mkdir(exist_ok=True)
    names = []
    for n in ("res_cada_cvrp", "res_cada_vrptw", "res_rf_cvrp", "res_rf_vrptw",
              "res_cada_cvrp_s1", "res_cada_vrptw_s1", "res_rf_cvrp_s1",
              "res_rf_vrptw_s1", "res_rf_vrptw_final"):
        names.append(n + ".json")
    names += ["smoke_cada.log", "smoke_rf.log"]
    with client.open_sftp() as sftp:
        for n in names:
            try:
                sftp.get(VERIFY + "/" + n, str(results_dir / n))
                print("downloaded", n)
            except FileNotFoundError:
                print("missing", n)
finally:
    client.close()
print("FINAL_SYNC_DONE")
