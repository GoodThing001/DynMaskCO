# -*- coding: utf-8 -*-
"""P5 外部方法验证执行器（单实例）：CaDA / RouteFinder 在 C101(VRPTW) 与
X-n101-k25(CVRP) 上运行并用 standard_vrp 独立评价器复算。

用法（远端单核 taskset -c 30/31，PYTHONPATH 指向 _maskco_final_paper_p5）：
  python -B verify_runner.py --method cada --objective vrptw --seed 0 --out result.json
"""
import argparse
import importlib.util
import json
import os
import sys
import time
import traceback
from pathlib import Path

P5 = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
METHODS = P5 + "/external01/methods"
if P5 not in sys.path:
    sys.path.insert(0, P5)
if METHODS not in sys.path:
    sys.path.insert(0, METHODS)

from standard_vrp.core.standard_evaluator import (  # noqa: E402
    CVRPInstance, VRPTWInstance, evaluate_cvrp, evaluate_vrptw)


def load_method(name):
    """按文件路径加载 methods/<name>.py（方法目录无 __init__.py，不新增包结构）。"""
    path = os.path.join(METHODS, name + ".py")
    spec = importlib.util.spec_from_file_location("p5_method_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["cada", "routefinder"], required=True)
    ap.add_argument("--objective", choices=["cvrp", "vrptw"], required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    result = dict(method=args.method, objective=args.objective, seed=args.seed,
                  status="PENDING", ok=None, error=None, elapsed_s=None,
                  n_routes=None, n_customers=None, affinity=None)
    elapsed = None
    try:
        # ---- 加载实例（远端标准实例路径） -----------------------------------
        if args.objective == "cvrp":
            inst = CVRPInstance.parse_vrp(
                Path(P5 + "/cvrplib/instances/X-n101-k25.vrp").read_text(encoding="utf-8"))
        else:
            inst = VRPTWInstance.parse_solomon(
                Path(P5 + "/solomon/instances/C101.vrp"))

        mod = load_method(args.method)
        t0 = time.perf_counter()
        routes = mod.solve(inst, args.objective, args.seed)
        elapsed = time.perf_counter() - t0

        result["n_routes"] = len(routes)
        result["n_customers"] = inst.dimension

        # ---- 我方评价器独立复算（不信任方法自报） ---------------------------
        if args.objective == "cvrp":
            ok, dist, loads, K = evaluate_cvrp(inst, routes, rounded=True)
            _ok2, dist_raw, _l2, _k2 = evaluate_cvrp(inst, routes, rounded=False)
            result.update(dict(ok=bool(ok), K=K, distance_rounded=float(dist),
                               distance_raw=float(dist_raw),
                               loads=[round(float(x), 6) for x in loads],
                               capacity=float(inst.capacity)))
        else:
            ok, K, dist, wait, loads = evaluate_vrptw(inst, routes)
            result.update(dict(ok=bool(ok), K=K, distance=float(dist),
                               wait=float(wait),
                               loads=[round(float(x), 6) for x in loads],
                               capacity=float(inst.capacity)))
        result["status"] = "OK" if ok else "FAILED_INFEASIBLE"
    except NotImplementedError as exc:
        result["status"] = "UNSUPPORTED"
        result["error"] = str(exc)
    except BaseException as exc:
        result["status"] = "FAILED"
        result["error"] = type(exc).__name__ + ": " + str(exc)
        result["traceback"] = traceback.format_exc()
    result["elapsed_s"] = None if elapsed is None else round(elapsed, 3)
    # ---- 单核证据 -----------------------------------------------------------
    try:
        result["affinity"] = sorted(os.sched_getaffinity(0))
    except Exception:
        result["affinity"] = None

    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
