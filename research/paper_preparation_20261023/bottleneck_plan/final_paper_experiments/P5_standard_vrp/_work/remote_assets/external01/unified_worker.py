# -*- coding: utf-8 -*-
"""远端 P5 外部方法工作器（单端点）：PyVRP 原生求解 + 作者权重模型批次。

方法语义（P5_预登记 §9 支持矩阵）：
  PyVRP      pyvrp.Model 原生求解（CVRP 距离矩阵取整口径 / VRPTW 时间矩阵缩放口径），
             MaxRuntime(58) 硬截止 + 种子；在线墙钟 ≤60s；
  AM/POMO/DeepACO/CaR/MVMoE/CaDA/RouteFinder/RRNCO  作者推理（后续批次接入，
             本文件暂只实现 PyVRP；其余方法启动即报未实现，防止误跑）。
所有终点均用 standard_vrp 独立评价器重算（1e-6），共同初解 = 最近邻见证。
"""
import json
import os
import sys
import time
from pathlib import Path

P5 = Path("/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(P5))

from standard_vrp.core.standard_evaluator import (CVRPInstance, VRPTWInstance,
                                                  evaluate_cvrp, evaluate_vrptw)


def load_instance(name, objective):
    if objective == "cvrp":
        return CVRPInstance.parse_vrp((P5 / "cvrplib/instances" / (name + ".vrp")).read_text(encoding="utf-8"))
    return VRPTWInstance.parse_solomon(P5 / "solomon/instances" / (name + ".vrp"))


def check(row, method, block, affinity, initial=None):
    if row["case"] != block["case"] or row["seed"] != block["seed"] or row["method"] != method:
        raise ValueError("P5 cell identity mismatch")
    if row["status"] != "AUDITED":
        raise ValueError("P5 infeasible/unaudited endpoint")
    if len(affinity) != 1:
        raise ValueError("single core required")
    if not 0 <= row["online_s"] <= 60:
        raise ValueError("online budget exceeded: %.2f" % row["online_s"])
    return True


def solve_pyvrp(inst, objective, seed):
    """PyVRP 0.11.3 原生求解（显式 Depot/Client/VehicleType/ProblemData 构造，与 P4 同版）。

    CVRP：EUC_2D 逐边取整距离矩阵；VRPTW：距离/时间矩阵 ×100 缩放取整（搜索导向），
    终点距离由 standard_vrp 独立评价器（双精度）重算为准。
    """
    import pyvrp
    from pyvrp.stop import MaxRuntime
    n = inst.dimension
    dist = [[0] * (n + 1) for _ in range(n + 1)]
    for i in range(0, n + 1):
        for j in range(0, n + 1):
            if i != j:
                dist[i][j] = int(inst.edge_distance(i, j, rounded=(objective == "cvrp")))
    depot = pyvrp.Depot(x=int(round(inst.coords[0][0] * 1000)),
                        y=int(round(inst.coords[0][1] * 1000)))
    if objective == "cvrp":
        clients = [pyvrp.Client(x=int(round(inst.coords[i][0] * 1000)),
                                y=int(round(inst.coords[i][1] * 1000)),
                                delivery=[int(round(inst.demands[i]))])
                   for i in range(1, n + 1)]
        vehicle = pyvrp.VehicleType(num_available=n, capacity=[int(round(inst.capacity))])
        data = pyvrp.ProblemData(clients, [depot], [vehicle], [dist], [dist])
    else:
        scale = 100
        dur = [[int(round(inst.edge_distance(i, j) * scale)) if i != j else 0
                for j in range(0, n + 1)] for i in range(0, n + 1)]
        depot = pyvrp.Depot(x=int(round(inst.coords[0][0] * 1000)),
                            y=int(round(inst.coords[0][1] * 1000)),
                            tw_early=int(round(inst.depot_window[0] * scale)),
                            tw_late=int(round(inst.depot_window[1] * scale)))
        clients = [pyvrp.Client(x=int(round(inst.coords[i][0] * 1000)),
                                y=int(round(inst.coords[i][1] * 1000)),
                                delivery=[int(round(inst.demands[i]))],
                                tw_early=int(round(inst.windows[i][0] * scale)),
                                tw_late=int(round(inst.windows[i][1] * scale)),
                                service_duration=int(round(inst.service[i] * scale)))
                   for i in range(1, n + 1)]
        vehicle = pyvrp.VehicleType(num_available=n, capacity=[int(round(inst.capacity))],
                                    tw_early=int(round(inst.depot_window[0] * scale)),
                                    tw_late=int(round(inst.depot_window[1] * scale)))
        data = pyvrp.ProblemData(clients, [depot], [vehicle], [dur], [dur])
    model = pyvrp.Model.from_data(data)
    res = model.solve(stop=MaxRuntime(58), seed=seed, display=False)
    # visits() 返回位置序号（0=仓库，1..n=客户），与本模块客户 id 口径一致
    return tuple(tuple(int(v) for v in route.visits()) for route in res.best.routes())


def main(idx, method):
    cfg = json.loads((HERE / "phase.json").read_text(encoding="utf-8"))
    block = cfg["blocks"][int(idx)]
    if method not in block["methods"] or cfg["seconds"] != 60:
        raise ValueError("Unregistered P5 external method or wall time")
    if method != "PyVRP":
        raise NotImplementedError("external method not yet integrated: " + method)
    name, seed, objective = block["case"], block["seed"], block["objective"]
    inst = load_instance(name, objective)
    from standard_vrp.solver.standard_pool_search import nn_witness
    initial = nn_witness(inst)
    t0 = time.perf_counter()
    routes = solve_pyvrp(inst, objective, seed)
    online_s = time.perf_counter() - t0
    if objective == "cvrp":
        ok, d, loads, k = evaluate_cvrp(inst, routes, rounded=True)
        ok0, d0, _, _ = evaluate_cvrp(inst, initial, rounded=True)
        row = dict(case=name, seed=seed, method=method, objective="cvrp",
                   status="AUDITED" if ok else "INFEASIBLE", vehicles=k, distance=d,
                   routes=routes, initial_routes=initial, initial_U=d0,
                   online_s=online_s, epochs=None)
    else:
        ok, k, d, w, loads = evaluate_vrptw(inst, routes)
        ok0, k0, d0, _, _ = evaluate_vrptw(inst, initial)
        row = dict(case=name, seed=seed, method=method, objective="vrptw",
                   status="AUDITED" if ok else "INFEASIBLE", vehicles=k, distance=d, wait=w,
                   routes=routes, initial_routes=initial,
                   initial_U=dict(vehicles=k0, distance=d0),
                   online_s=online_s, epochs=None)
    check(row, method, block, sorted(os.sched_getaffinity(0)))
    (HERE / "out").mkdir(exist_ok=True)
    with (HERE / "out" / f"{idx}_{method}.json").open("x") as f:
        json.dump(row, f, allow_nan=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
