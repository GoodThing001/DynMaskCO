# -*- coding: utf-8 -*-
'''远端验证脚本：AM / POMO 在 X-n101-k25 上求解，standard_vrp 评价器重算。

用法（单核）：
  taskset -c 30 env PYTHONPATH=/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5 \
    /home/hzeng/envs/MASKCO_env/bin/python -B external01/verify_am_pomo.py am 68001 68002
'''
import importlib.util
import sys
import time

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
sys.path.insert(0, P5)

from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp  # noqa: E402


def load_method(name):
    '''按 P5 外部工作器同款方式动态加载方法模块（不触碰作者仓库代码）。'''
    spec = importlib.util.spec_from_file_location(
        name, P5 + '/external01/methods/%s.py' % name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    name = sys.argv[1]
    seeds = [int(s) for s in sys.argv[2:]] or [68001]
    with open(P5 + '/cvrplib/instances/X-n101-k25.vrp') as f:
        inst = CVRPInstance.parse_vrp(f.read())
    mod = load_method(name)

    results = []
    for seed in seeds:
        t0 = time.perf_counter()
        routes = mod.solve(inst, 'cvrp', seed)
        elapsed = time.perf_counter() - t0
        ok, dist, loads, k = evaluate_cvrp(inst, routes, rounded=True)
        covered = sorted({c for r in routes for c in r})
        results.append((seed, ok, dist, loads, k, elapsed, routes, covered))
        print('method=%s seed=%d' % (name, seed))
        print('ok=%s D=%.1f K=%d' % (ok, dist, k))
        print('loads=%s' % [round(float(l), 2) for l in loads])
        print('routes=%d lens=%s' % (len(routes), [len(r) for r in routes]))
        print('covered=%d/%d' % (len(covered), inst.dimension))
        print('elapsed_s=%.2f' % elapsed)

    # 多 seed 确定性说明：比较路线是否完全一致
    if len(results) > 1:
        same = all(r == results[0][6] for _, _, _, _, _, _, r, _ in results)
        print('routes_identical_across_seeds=%s' % same)


if __name__ == '__main__':
    main()
