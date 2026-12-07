# -*- coding: utf-8 -*-
"""RRNCO 远端验证：C101（VRPTW，OK 预期）与 X-n101-k25（CVRP，UNSUPPORTED 预期）。

运行方式（远端单核）：
  taskset -c 31 /home/hzeng/envs/cc_compare/bin/python -B verify_rrnco.py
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

import rrnco  # noqa: E402

SEED = 2024
results = []

# ---- VRPTW: C101 ----------------------------------------------------------
print(">> RRNCO VRPTW C101 start", flush=True)
t0 = time.perf_counter()
try:
    v = VRPTWInstance.parse_solomon(Path(P5 + "/solomon/instances/C101.vrp"))
    routes = rrnco.solve(v, "vrptw", SEED)
    wall_s = time.perf_counter() - t0
    ok, K, d, w, loads = evaluate_vrptw(v, routes)
    results.append(dict(method="RRNCO", task="vrptw", case="C101",
                        status="OK" if ok else "INFEASIBLE",
                        K=K, D=d, wait=w, n_routes=len(routes),
                        loads=loads, wall_s=wall_s))
    print(">> RRNCO VRPTW C101 done: ok=%s K=%d D=%.6f wait=%.6f wall=%.2fs"
          % (ok, K, d, w, wall_s), flush=True)
except Exception as e:  # noqa: BLE001
    results.append(dict(method="RRNCO", task="vrptw", case="C101",
                        status="FAILED", error=type(e).__name__ + ": " + str(e),
                        wall_s=time.perf_counter() - t0))
    print(">> RRNCO VRPTW C101 FAILED:", type(e).__name__, str(e)[:500], flush=True)

# ---- CVRP: X-n101-k25（预期 UNSUPPORTED：作者无 rcvrp 权重） ----------------
print(">> RRNCO CVRP X-n101-k25 start", flush=True)
t0 = time.perf_counter()
try:
    with open(P5 + "/cvrplib/instances/X-n101-k25.vrp", encoding="utf-8") as f:
        c = CVRPInstance.parse_vrp(f.read())
    routes = rrnco.solve(c, "cvrp", SEED)
    ok, d, loads, K = evaluate_cvrp(c, routes, rounded=True)
    results.append(dict(method="RRNCO", task="cvrp", case="X-n101-k25",
                        status="OK" if ok else "INFEASIBLE", K=K, D=d,
                        wall_s=time.perf_counter() - t0))
except NotImplementedError as e:
    results.append(dict(method="RRNCO", task="cvrp", case="X-n101-k25",
                        status="UNSUPPORTED", reason=str(e),
                        wall_s=time.perf_counter() - t0))
    print(">> RRNCO CVRP X-n101-k25 UNSUPPORTED:", str(e)[:300], flush=True)
except Exception as e:  # noqa: BLE001
    results.append(dict(method="RRNCO", task="cvrp", case="X-n101-k25",
                        status="FAILED", error=type(e).__name__ + ": " + str(e),
                        wall_s=time.perf_counter() - t0))
    print(">> RRNCO CVRP X-n101-k25 FAILED:", type(e).__name__, str(e)[:500], flush=True)

print(json.dumps(results, ensure_ascii=False, indent=2))
print("RRNCO_VERIFY_DONE", flush=True)
