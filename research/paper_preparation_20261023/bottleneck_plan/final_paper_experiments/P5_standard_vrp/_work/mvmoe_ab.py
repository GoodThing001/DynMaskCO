# -*- coding: utf-8 -*-
"""MVMoE VRPTW C101 口径消融（只读探查）：对比不同 scaler 下的 (K, D)。

scaler 候选：
  412.0  = 作者 Tester._solve_cvrptwlib 口径（depot_due/3，仓库时窗 [0,3]）
  100.0  = 坐标最大值（坐标回 [0,1] 原生域，作者合成训练域）
  1000.0 = 与 CVRP 同款 loc_scaler
所有口径数学上等价（速度=1、时间单位一致缩放），只影响模型感知尺度。
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

torch.set_num_threads(1)

P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P5)
sys.path.insert(0, HERE)

from standard_vrp.core.standard_evaluator import VRPTWInstance, evaluate_vrptw  # noqa: E402

import mvmoe  # noqa: E402

SEED = 2024
results = []

v = VRPTWInstance.parse_solomon(Path(P5 + "/solomon/instances/C101.vrp"))
n = v.dimension
coords = mvmoe._coords_of(v)
depot_due = float(v.depot_window[1])
model = mvmoe._get_model()

for scaler in [412.0, 100.0, 1000.0]:
    torch.manual_seed(SEED)
    depot_xy = torch.tensor(coords[0:1], dtype=torch.float32)[None] / scaler
    node_xy = torch.tensor(coords[1:], dtype=torch.float32)[None] / scaler
    node_demand = torch.tensor(
        [[v.demands[i] for i in range(1, n + 1)]], dtype=torch.float32) / float(v.capacity)
    service_time = torch.tensor(
        [[v.service[i] for i in range(1, n + 1)]], dtype=torch.float32) / scaler
    tw_start = torch.tensor(
        [[v.windows[i][0] for i in range(1, n + 1)]], dtype=torch.float32) / scaler
    tw_end = torch.tensor(
        [[v.windows[i][1] for i in range(1, n + 1)]], dtype=torch.float32) / scaler
    data = (depot_xy, node_xy, node_demand, service_time, tw_start, tw_end)

    from envs import VRPTWEnv  # 作者 envs 包（_ASSET 已由 mvmoe._get_model 加入 sys.path）

    env = VRPTWEnv(problem_size=n, pomo_size=n, loc_scaler=scaler,
                   device=torch.device('cpu'))
    env.depot_end = depot_due / scaler
    env.load_problems(1, problems=data, aug_factor=8)

    t0 = time.perf_counter()
    reward = mvmoe._rollout(env, model)
    reward = reward.reshape(8, n)
    best = int(reward.argmax())
    best_aug, best_pomo = divmod(best, n)
    seq = [int(t) for t in env.selected_node_list[best_aug, best_pomo].tolist()]
    routes = mvmoe._finish(seq, n)
    wall_s = time.perf_counter() - t0
    ok, K, d, w, loads = evaluate_vrptw(v, routes)
    results.append(dict(scaler=scaler, ok=bool(ok), K=K, D=d, wait=w, wall_s=wall_s))
    print("scaler=%.1f ok=%s K=%d D=%.4f wall=%.2fs" % (scaler, ok, K, d, wall_s),
          flush=True)

print(json.dumps(results, ensure_ascii=False, indent=2))
print("MVMOE_AB_DONE", flush=True)
