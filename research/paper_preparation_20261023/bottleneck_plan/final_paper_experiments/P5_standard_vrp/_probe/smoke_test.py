# -*- coding: utf-8 -*-
"""CaDA / RouteFinder 冒烟测试：合成 CVRP30/VRPTW30 走完整解码路径。

目的：在正式 100 客户验证前用最小成本跑通「输入构造→重置→8 增广→解码→切分→评价」，
快速暴露垫片/接线错误。模型对规模 shape-agnostic（注意力结构），n=30 前向数值正常。
冒烟直接调用方法模块内部管线（绕过 solve 的 n=100 支持矩阵门）。
"""
import json
import os
import sys
import time
import traceback

P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
METHODS = P5 + "/external01/methods"
if P5 not in sys.path:
    sys.path.insert(0, P5)
if METHODS not in sys.path:
    sys.path.insert(0, METHODS)

from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp, VRPTWInstance, evaluate_vrptw  # noqa: E402

import importlib.util  # noqa: E402


def load_method(name):
    path = os.path.join(METHODS, name + ".py")
    spec = importlib.util.spec_from_file_location("p5_smoke_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_cvrp(n, seed):
    """合成 CVRP：n 客户 + 仓库（[0,1] 内均匀），容量 = 30 + n//5（作者口径）。"""
    import numpy as np
    rng = np.random.default_rng(seed)
    coords = rng.uniform(0.0, 1.0, (n + 1, 2))
    capacity = 30 + n // 5
    demands = {0: 0.0}
    for i in range(1, n + 1):
        demands[i] = float(rng.integers(1, 10))
    return CVRPInstance("smoke", n, float(capacity),
                        {i: (float(coords[i, 0]), float(coords[i, 1])) for i in range(n + 1)},
                        demands)


def make_vrptw(n, seed):
    """合成 VRPTW：与 CVRP 同坐标，TW 全开（保证可行），服务时间 0。"""
    import numpy as np
    rng = np.random.default_rng(seed)
    coords = rng.uniform(0.0, 1.0, (n + 1, 2))
    capacity = 30 + n // 5
    demands = {0: 0.0}
    for i in range(1, n + 1):
        demands[i] = float(rng.integers(1, 10))
    windows = {i: (0.0, 1000.0) for i in range(n + 1)}
    service = {i: 0.0 for i in range(n + 1)}
    return VRPTWInstance("smoke", n, float(capacity),
                         {i: (float(coords[i, 0]), float(coords[i, 1])) for i in range(n + 1)},
                         demands, windows, service, (0.0, 1000.0))


def run_internal(name, objective, n, seed):
    """绕过 solve 支持矩阵门，直接跑方法内部管线。"""
    import torch
    from _mtvrp_common import (MiniMTVRPEnv, actions_to_routes, augment_td_8,
                               build_mtvrp_td)

    inst = make_cvrp(n, seed) if objective == "cvrp" else make_vrptw(n, seed)
    mod = load_method(name)
    td = build_mtvrp_td(inst, objective)
    if name == "cada":
        model, env = mod._load()
        td = env.reset(td)
        has_tw = 1.0 if objective == "vrptw" else 0.0
        td["p_s_tag"] = torch.tensor(
            [[1.0, 0.0, has_tw, 0.0, 0.0, (n + 1) / 2000.0]], dtype=torch.float32)
        td_aug = augment_td_8(td)
        with torch.no_grad():
            actions, rewards = mod._decode_all(model, env, td_aug)
        best = int(rewards.argmax())
        routes = actions_to_routes(actions[best].tolist(), n)
    else:
        policy, env = mod._load()
        td = env.reset(td)
        td_aug = augment_td_8(td)
        with torch.inference_mode():
            out = policy(td_aug, env, phase="test", decode_type="greedy",
                         return_actions=True, num_starts=n)
        best = int(out["reward"].argmax())
        routes = actions_to_routes(out["actions"][best].tolist(), n)
    return inst, routes


def run_one(name, objective, seed):
    out = dict(method=name, objective=objective, status="PENDING")
    t0 = time.time()
    try:
        inst, routes = run_internal(name, objective, 30, seed)
        if objective == "cvrp":
            ok, dist, loads, K = evaluate_cvrp(inst, routes, rounded=False)
            out.update(ok=bool(ok), K=K, distance=float(dist), n_routes=len(routes))
        else:
            ok, K, dist, wait, loads = evaluate_vrptw(inst, routes)
            out.update(ok=bool(ok), K=K, distance=float(dist), n_routes=len(routes))
        out["status"] = "OK" if ok else "FAILED_INFEASIBLE"
    except BaseException as exc:
        out["status"] = "FAILED"
        out["error"] = type(exc).__name__ + ": " + str(exc)
        out["traceback"] = traceback.format_exc()
    out["elapsed_s"] = round(time.time() - t0, 3)
    return out


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "cada"
    results = [
        run_one(which, "cvrp", 0),
        run_one(which, "vrptw", 0),
    ]
    print(json.dumps(results, ensure_ascii=False, indent=2))
