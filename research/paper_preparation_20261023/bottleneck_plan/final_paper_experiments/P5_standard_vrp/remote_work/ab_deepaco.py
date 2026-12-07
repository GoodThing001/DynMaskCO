# -*- coding: utf-8 -*-
"""DeepACO 需求特征口径 A/B 诊断（远端单核执行）。

对比同一实例、同一种子（68001）下：
  A: 需求特征=真实原始值（当前适配口径）
  B: 需求特征 min-max 到 [1,9]（与作者训练 demand∈1..9 整数域一致）
  C: 需求特征 = demand/capacity*50（映射到作者容量50口径）
  D: 无模型启发式 1/dist（经典 ACO 基线，检验 ACO 本身的构造能力）
  E: 口径 B + 总迭代 T=1000（检验迭代数是否瓶颈）
所有配置容量掩码均用真实需求/容量，路线由 evaluate_cvrp 重算。
"""
import importlib.util
import json
import os
import sys
import time

import numpy as np
import torch

sys.path.insert(0, '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5')
from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp  # noqa: E402

AUTHOR_DIR = '/home/hzeng/project/MASKCO-Main/CC_Compare/models/DeepACO/cvrp'
CKPT = ('/home/hzeng/project/MASKCO-Main/CC_Compare/checkpoints/DeepACO/'
        'cvrp/cvrp100.pt')
INST_PATH = ('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/'
             'cvrplib/instances/X-n101-k25.vrp')
SEED = 68001
T_ACO_DIFF = [1, 9, 10, 10, 10, 10, 50]  # 作者 test.py t_aco=[1,10,20,30,40,50,100]


def load_module(name, path):
    """以自定义模块名加载作者 .py（只读执行）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def seq_to_routes(path, n):
    routes, cur = [], []
    for x in path:
        x = int(x)
        if x == 0:
            if cur:
                routes.append(tuple(cur))
                cur = []
        elif 1 <= x <= n:
            cur.append(x)
    if cur:
        routes.append(tuple(cur))
    return tuple(routes)


def main():
    torch.set_num_threads(1)
    net_mod = load_module('ab_net', os.path.join(AUTHOR_DIR, 'net.py'))
    aco_mod = load_module('ab_aco', os.path.join(AUTHOR_DIR, 'aco.py'))
    utils_mod = load_module('ab_utils', os.path.join(AUTHOR_DIR, 'utils.py'))

    inst = CVRPInstance.parse_vrp(open(INST_PATH).read())
    n = inst.dimension
    # 坐标 min-max → [0,1]（与适配模块一致）
    coords = np.array([inst.coords[i] for i in range(n + 1)], dtype=np.float64)
    lo = coords.min(axis=0)
    span = np.maximum(coords.max(axis=0) - lo, 1e-12)
    scaled = (coords - lo) / span
    coords_t = torch.tensor(scaled, dtype=torch.float32)
    distances = utils_mod.gen_distance_matrix(coords_t)

    # 真实需求（ACO 容量掩码用，所有配置一致）
    real_dem = torch.tensor(
        [0.0] + [float(inst.demands[i]) for i in range(1, n + 1)],
        dtype=torch.float32)
    cap = float(inst.capacity)
    d_min = float(real_dem[1:].min())
    d_max = float(real_dem[1:].max())

    net = net_mod.Net()
    net.load_state_dict(torch.load(CKPT, map_location='cpu', weights_only=False))
    net.eval()

    def heu_from_dem(d_feat):
        with torch.no_grad():
            pyg = utils_mod.gen_pyg_data(d_feat, distances, 'cpu')
            heu = net(pyg)
        return heu.reshape(n + 1, n + 1) + 1e-10

    def run_aco(heuristic, t_aco_diff):
        torch.manual_seed(SEED)   # 每个配置同一种子，公平对比
        np.random.seed(SEED)
        aco = aco_mod.ACO(distances=distances, demand=real_dem, n_ants=20,
                          heuristic=heuristic, device='cpu', capacity=cap)
        for t in t_aco_diff:
            aco.run(t)
        path = [int(x) for x in aco.shortest_path.tolist()]
        routes = seq_to_routes(path, n)
        ok, dist, loads, K = evaluate_cvrp(inst, routes, rounded=True)
        return dict(ok=ok, dist=dist, K=K,
                    internal_cost=float(aco.lowest_cost))

    results = {}
    t0 = time.time()
    results['D_no_model_1overdist_T100'] = run_aco(None, T_ACO_DIFF)
    results['D_no_model_1overdist_T100']['elapsed_s'] = round(time.time() - t0, 2)

    variants = {
        'A_raw_demand': real_dem.clone(),
        'B_minmax_1_9': torch.cat([
            real_dem[:1],
            1.0 + 8.0 * (real_dem[1:] - d_min) / max(d_max - d_min, 1e-12)]),
        'C_dem_over_cap_times50': torch.cat([
            real_dem[:1], real_dem[1:] / cap * 50.0]),
    }
    for name, d_feat in variants.items():
        heu = heu_from_dem(d_feat)
        t0 = time.time()
        results[name + '_T100'] = run_aco(heu, T_ACO_DIFF)
        results[name + '_T100']['elapsed_s'] = round(time.time() - t0, 2)
        print('[ab] %s done' % name, flush=True)

    # E：口径 B + T=1000（检验迭代数是否瓶颈；作者默认 T=100，仅供诊断）
    heu_b = heu_from_dem(variants['B_minmax_1_9'])
    t0 = time.time()
    results['E_B_minmax_1_9_T1000'] = run_aco(heu_b, [100] * 10)
    results['E_B_minmax_1_9_T1000']['elapsed_s'] = round(time.time() - t0, 2)

    print('[ab] RESULT ' + json.dumps(results, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
