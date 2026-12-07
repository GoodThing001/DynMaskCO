# -*- coding: utf-8 -*-
"""MVMoE 远端验证：C101（VRPTW）与 X-n101-k25（CVRP），standard_vrp 独立评价器复算。

运行方式（远端单核）：
  taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B verify_mvmoe.py
"""
import json
import os
import sys
import time
from pathlib import Path

import torch

torch.set_num_threads(1)  # 单核验证

P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P5)
sys.path.insert(0, HERE)

from standard_vrp.core.standard_evaluator import (  # noqa: E402
    CVRPInstance, VRPTWInstance, evaluate_cvrp, evaluate_vrptw)

import mvmoe  # noqa: E402

SEED = 2024
results = []

# ---- VRPTW: C101 ----------------------------------------------------------
print(">> MVMoE VRPTW C101 start", flush=True)
t0 = time.perf_counter()
try:
    v = VRPTWInstance.parse_solomon(Path(P5 + "/solomon/instances/C101.vrp"))
    routes = mvmoe.solve(v, "vrptw", SEED)
    wall_s = time.perf_counter() - t0
    ok, K, d, w, loads = evaluate_vrptw(v, routes)
    results.append(dict(method="MVMoE", task="vrptw", case="C101",
                        status="OK" if ok else "INFEASIBLE",
                        K=K, D=d, wait=w, n_routes=len(routes),
                        loads=loads, wall_s=wall_s))
    print(">> MVMoE VRPTW C101 done: ok=%s K=%d D=%.6f wait=%.6f wall=%.2fs"
          % (ok, K, d, w, wall_s), flush=True)
except Exception as e:  # noqa: BLE001
    results.append(dict(method="MVMoE", task="vrptw", case="C101",
                        status="FAILED", error=type(e).__name__ + ": " + str(e),
                        wall_s=time.perf_counter() - t0))
    print(">> MVMoE VRPTW C101 FAILED:", type(e).__name__, str(e)[:500], flush=True)

# ---- CVRP: X-n101-k25 -----------------------------------------------------
print(">> MVMoE CVRP X-n101-k25 start", flush=True)
t0 = time.perf_counter()
try:
    with open(P5 + "/cvrplib/instances/X-n101-k25.vrp", encoding="utf-8") as f:
        c = CVRPInstance.parse_vrp(f.read())
    routes = mvmoe.solve(c, "cvrp", SEED)
    wall_s = time.perf_counter() - t0
    ok, d, loads, K = evaluate_cvrp(c, routes, rounded=True)
    results.append(dict(method="MVMoE", task="cvrp", case="X-n101-k25",
                        status="OK" if ok else "INFEASIBLE",
                        K=K, D=d, n_routes=len(routes), loads=loads, wall_s=wall_s))
    print(">> MVMoE CVRP X-n101-k25 done: ok=%s K=%d D=%.1f wall=%.2fs"
          % (ok, K, d, wall_s), flush=True)
except Exception as e:  # noqa: BLE001
    results.append(dict(method="MVMoE", task="cvrp", case="X-n101-k25",
                        status="FAILED", error=type(e).__name__ + ": " + str(e),
                        wall_s=time.perf_counter() - t0))
    print(">> MVMoE CVRP X-n101-k25 FAILED:", type(e).__name__, str(e)[:500], flush=True)

print(json.dumps(results, ensure_ascii=False, indent=2))
print("MVMOE_VERIFY_DONE", flush=True)
