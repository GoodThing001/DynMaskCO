# -*- coding: utf-8 -*-
"""远端单实例验证脚本（在远端执行）：对 X-n101-k25 调 solve 并 evaluate_cvrp。

由本地 runner 用 taskset -c 30/31 单核启动；torch 线程数已在模块内与脚本内
双重限制为 1。用法：verify_method.py <deepaco|car>
"""
import json
import sys
import time
import traceback

import torch

sys.path.insert(0, '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5')
from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp  # noqa: E402
import importlib.util  # noqa: E402

INST_PATH = ('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/'
             'cvrplib/instances/X-n101-k25.vrp')
METHODS_DIR = ('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/'
               'external01/methods')
SEED = 68001
BKS = 27591


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'deepaco'
    torch.set_num_threads(1)  # 单核验证
    print('[verify] start method=%s seed=%d' % (name, SEED), flush=True)

    spec = importlib.util.spec_from_file_location(name,
                                                  METHODS_DIR + '/' + name + '.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    inst = CVRPInstance.parse_vrp(open(INST_PATH).read())
    print('[verify] instance dim=%d cap=%s demand_max=%s' %
          (inst.dimension, inst.capacity, max(inst.demands.values())), flush=True)

    t0 = time.time()
    try:
        routes = m.solve(inst, 'cvrp', SEED)
    except BaseException:
        print('[verify] SOLVE_FAILED', flush=True)
        traceback.print_exc()
        sys.exit(3)
    dt = time.time() - t0
    print('[verify] solved in %.2fs, routes=%d' % (dt, len(routes)), flush=True)

    flat = sorted(c for r in routes for c in r)
    try:
        ok, dist, loads, K = evaluate_cvrp(inst, routes, rounded=True)
    except BaseException:
        print('[verify] EVALUATE_FAILED', flush=True)
        traceback.print_exc()
        sys.exit(5)

    report = dict(name=name, ok=ok, dist=dist, K=K,
                  loads=[float(x) for x in loads],
                  n_routes=len(routes),
                  covered=(flat == list(range(1, inst.dimension + 1))),
                  elapsed_s=round(dt, 2), seed=SEED, bks=BKS,
                  gap_pct=round(100.0 * (dist - BKS) / BKS, 2))
    print('[verify] RESULT ' + json.dumps(report, ensure_ascii=False), flush=True)
    print('[verify] DONE method=%s' % name, flush=True)


if __name__ == '__main__':
    main()
