# -*- coding: utf-8 -*-
'''远端归一化口径消融：对 AM/POMO 分别试 3 种坐标归一化，打印 X-n101-k25 的 D/K。

口径：
  minmax_axis : 逐轴 min-max → [0,1]（当前适配器口径）
  div1000     : 坐标直接 /1000（X 实例坐标本就在 [1,1000]，POMO 论文 CVRPLIB 复现常用）
  uniform     : 两轴同一缩放系数 min-max（保几何相似）
目的：确认哪个口径落在作者预期区间（AM 29k-31k / POMO 27.5k-28.5k），
跑完删除本脚本（临时探查，不进入正式适配器）。
'''
import importlib.util
import os
import sys
import tempfile
import time

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
sys.path.insert(0, P5)

from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, P5 + '/external01/methods/%s.py' % name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_coords(inst, norm):
    import numpy as np
    n = inst.dimension
    xs = [inst.coords[i][0] for i in range(n + 1)]
    ys = [inst.coords[i][1] for i in range(n + 1)]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    dx0, dy0 = inst.coords[0]
    coords = np.zeros((n + 1, 2), dtype=np.float32)
    for i in range(n + 1):
        x, y = inst.coords[i]
        if norm == 'minmax_axis':
            cx = (x - xmin) / max(xmax - xmin, 1e-9)
            cy = (y - ymin) / max(ymax - ymin, 1e-9)
        elif norm == 'div1000':
            cx, cy = x / 1000.0, y / 1000.0
        elif norm == 'uniform':
            s = max(xmax - xmin, ymax - ymin, 1e-9)
            cx, cy = (x - xmin) / s, (y - ymin) / s
        elif norm == 'relative':
            # 相对仓库坐标，逐轴 min-max（depot 置 0.5,0.5）
            relx = x - dx0
            rely = y - dy0
            rxmin = min(v - dx0 for v in xs)
            rxmax = max(v - dx0 for v in xs)
            rymin = min(v - dy0 for v in ys)
            rymax = max(v - dy0 for v in ys)
            if i == 0:
                cx, cy = 0.5, 0.5
            else:
                cx = (relx - rxmin) / max(rxmax - rxmin, 1e-9)
                cy = (rely - rymin) / max(rymax - rymin, 1e-9)
        else:
            raise ValueError(norm)
        coords[i] = (cx, cy)
    return coords


def run_pomo(pomo, inst, norm, seed):
    import numpy as np
    import torch
    torch.manual_seed(seed)
    model = pomo._get_model()
    n = inst.dimension
    coords = make_coords(inst, norm)
    demand = np.array([inst.demands[i] / float(inst.capacity)
                       for i in range(1, n + 1)], dtype=np.float32)
    data = {'depot_xy': torch.from_numpy(coords[0:1])[None],
            'node_xy': torch.from_numpy(coords[1:])[None],
            'node_demand': torch.from_numpy(demand)[None]}
    fd, tmp = tempfile.mkstemp(prefix='norm_ab_', suffix='.pt')
    os.close(fd)
    torch.save(data, tmp)
    try:
        from CVRPEnv import CVRPEnv
        env = CVRPEnv(problem_size=100, pomo_size=100)
        env.use_saved_problems(tmp, torch.device('cpu'))
        env.load_problems(batch_size=1, aug_factor=8)
        with torch.no_grad():
            rs, _, _ = env.reset()
            model.pre_forward(rs)
            st, rw, done = env.pre_step()
            while not done:
                sel, _ = model(st)
                st, rw, done = env.step(sel)
        aug = rw.reshape(8, 1, 100)
        mp, _ = aug.max(2)
        ba = int(mp[:, 0].argmax())
        bp = int(rw[ba].argmax())
        seq = [int(t) for t in env.selected_node_list[ba, bp].tolist()]
        while seq and seq[-1] == 0:
            seq.pop()
        routes = pomo._seq_to_routes(seq, n)
        covered = set()
        for r in routes:
            covered.update(r)
        for c in range(1, n + 1):
            if c not in covered:
                routes.append((c,))
        return tuple(routes)
    finally:
        os.remove(tmp)


def run_am(am, inst, norm, seed):
    import numpy as np
    import torch
    torch.manual_seed(seed)
    model = am._get_model()
    n = inst.dimension
    coords = make_coords(inst, norm)
    demand = np.array([inst.demands[i] / float(inst.capacity)
                       for i in range(1, n + 1)], dtype=np.float32)
    batch = {'loc': torch.from_numpy(coords[1:])[None],
             'demand': torch.from_numpy(demand)[None],
             'depot': torch.from_numpy(coords[0])[None]}
    with torch.no_grad():
        _c, _l, pi = model(batch, return_pi=True)
    seq = [int(t) for t in pi[0].tolist()]
    while seq and seq[-1] == 0:
        seq.pop()
    routes = am._seq_to_routes(seq, n)
    covered = set()
    for r in routes:
        covered.update(r)
    for c in range(1, n + 1):
        if c not in covered:
            routes.append((c,))
    return tuple(routes)


def main():
    with open(P5 + '/cvrplib/instances/X-n101-k25.vrp') as f:
        inst = CVRPInstance.parse_vrp(f.read())
    xs = [inst.coords[i][0] for i in range(inst.dimension + 1)]
    ys = [inst.coords[i][1] for i in range(inst.dimension + 1)]
    print('coord x:[%g,%g] y:[%g,%g]' % (min(xs), max(xs), min(ys), max(ys)))

    am = load('am')
    for norm in ('minmax_axis', 'div1000', 'uniform', 'relative'):
        t0 = time.perf_counter()
        routes = run_am(am, inst, norm, 68001)
        ok, d, _, k = evaluate_cvrp(inst, routes, rounded=True)
        print('AM   norm=%-12s ok=%s D=%.1f K=%d  %.1fs' % (norm, ok, d, k, time.perf_counter() - t0))

    pomo = load('pomo')
    for norm in ('minmax_axis', 'div1000', 'uniform', 'relative'):
        t0 = time.perf_counter()
        routes = run_pomo(pomo, inst, norm, 68001)
        ok, d, _, k = evaluate_cvrp(inst, routes, rounded=True)
        print('POMO norm=%-12s ok=%s D=%.1f K=%d  %.1fs' % (norm, ok, d, k, time.perf_counter() - t0))


if __name__ == '__main__':
    main()
