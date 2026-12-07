# -*- coding: utf-8 -*-
"""远端环境探测脚本（在远端执行）：
检查 MASKCO_env 依赖、作者仓库/权重、standard_vrp 接口与实例解析、空闲核。
只读探测，不启动任何批次。"""
import json, os, sys, traceback

REPORT = {}

def check_import(name, sub=None):
    """尝试导入第三方包并返回状态字符串。"""
    try:
        if sub:
            mod = __import__(name, fromlist=[sub])
            getattr(mod, sub)
        else:
            __import__(name)
        return 'OK'
    except Exception as e:
        return type(e).__name__ + ': ' + str(e)[:200]

REPORT['python'] = sys.version
REPORT['imports'] = {
    'torch': check_import('torch'),
    'numpy': check_import('numpy'),
    'torch_geometric': check_import('torch_geometric'),
    'torch_geometric.nn': check_import('torch_geometric.nn'),
    'sklearn': check_import('sklearn'),
    'sklearn.utils.class_weight': check_import('sklearn.utils.class_weight'),
    'tqdm': check_import('tqdm'),
    'matplotlib': check_import('matplotlib'),
    'matplotlib.pyplot': check_import('matplotlib.pyplot'),
    'scipy': check_import('scipy'),
    'scipy.stats': check_import('scipy.stats'),
    'pandas': check_import('pandas'),
}
try:
    import torch
    REPORT['torch_version'] = torch.__version__
    REPORT['torch_threads'] = torch.get_num_threads()
    REPORT['cuda_available'] = torch.cuda.is_available()
except Exception as e:
    REPORT['torch_version'] = 'ERR ' + str(e)[:200]

# 关键路径存在性（只读检查）
paths = {
    'deepaco_code': '/home/hzeng/project/MASKCO-Main/CC_Compare/models/DeepACO/cvrp',
    'deepaco_ckpt': '/home/hzeng/project/MASKCO-Main/CC_Compare/checkpoints/DeepACO/cvrp/cvrp100.pt',
    'car_code': '/home/hzeng/project/MASKCO-Main/CC_Compare/models/CaR',
    'car_ckpt': '/home/hzeng/project/MASKCO-Main/CC_Compare/checkpoints/CaR/CVRP/CaR-POMO_100/checkpoint.pt',
    'standard_vrp': '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/standard_vrp',
    'instance': '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/cvrplib/instances/X-n101-k25.vrp',
    'methods_dir': '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods',
}
REPORT['paths'] = {k: (os.path.exists(v), v) for k, v in paths.items()}
try:
    REPORT['deepaco_dir_listing'] = sorted(os.listdir(paths['deepaco_code']))
except Exception as e:
    REPORT['deepaco_dir_listing'] = 'ERR ' + str(e)[:200]
try:
    REPORT['car_dir_listing'] = sorted(os.listdir(paths['car_code']))
except Exception as e:
    REPORT['car_dir_listing'] = 'ERR ' + str(e)[:200]

# 在线 CPU 范围（只读，确认 30/31 可用；绝不使用 0-25）
try:
    REPORT['cpu_online'] = open('/sys/devices/system/cpu/online').read().strip()
except Exception as e:
    REPORT['cpu_online'] = 'ERR ' + str(e)
REPORT['taskset30_ok'] = (os.system('taskset -c 30 /bin/true') == 0)
REPORT['taskset31_ok'] = (os.system('taskset -c 31 /bin/true') == 0)

# standard_vrp 接口与实例解析
try:
    sys.path.insert(0, '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5')
    from standard_vrp.core.standard_evaluator import CVRPInstance, evaluate_cvrp
    text = open(paths['instance']).read()
    inst = CVRPInstance.parse_vrp(text)
    REPORT['instance'] = {
        'dimension': inst.dimension,
        'capacity': inst.capacity,
        'n_coords': len(inst.coords),
        'n_demands': len(inst.demands),
        'depot': inst.coords.get(0),
        'c1': inst.coords.get(1),
        'd1': inst.demands.get(1),
        'demand_max': max(inst.demands.values()),
        'edge_0_1_rounded': inst.edge_distance(0, 1, True),
    }
    REPORT['evaluator_import'] = 'OK'
except Exception:
    REPORT['evaluator_import'] = traceback.format_exc()

# DeepACO 权重结构（确认键与形状，只读加载）
try:
    import torch as _t
    ck = _t.load(paths['deepaco_ckpt'], map_location='cpu', weights_only=False)
    REPORT['deepaco_ckpt_keys'] = {k: tuple(v.shape) for k, v in ck.items() if hasattr(v, 'shape')}
except Exception as e:
    REPORT['deepaco_ckpt_keys'] = 'ERR ' + str(e)[:500]

# CaR 权重结构（确认 model_state_dict 与编码器输入维度，只读加载）
try:
    import torch as _t
    ck = _t.load(paths['car_ckpt'], map_location='cpu', weights_only=False)
    if isinstance(ck, dict):
        if 'model_state_dict' in ck:
            sd = ck['model_state_dict']
            REPORT['car_ckpt_model_nkeys'] = len(sd)
            REPORT['car_ckpt_model_keys_sample'] = list(sd.keys())[:10]
            REPORT['car_ckpt_other_keys'] = [k for k in ck.keys() if k != 'model_state_dict']
            for k in sd:
                if 'embedding_depot.weight' in k or 'embedding_node.weight' in k or 'Wq_last.weight' in k:
                    REPORT['shape:' + k] = tuple(sd[k].shape)
        else:
            REPORT['car_ckpt_model_keys_sample'] = list(ck.keys())[:10]
    else:
        REPORT['car_ckpt_type'] = type(ck).__name__
except Exception as e:
    REPORT['car_ckpt'] = 'ERR ' + str(e)[:500]

print(json.dumps(REPORT, ensure_ascii=False, indent=1, default=str))
