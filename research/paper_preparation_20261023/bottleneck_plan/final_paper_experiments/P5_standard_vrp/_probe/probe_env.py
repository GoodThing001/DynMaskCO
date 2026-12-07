# -*- coding: utf-8 -*-
"""探查远端 Python 环境依赖、RF 配置与权重文件格式（只读）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import json, os, sys
from pathlib import Path

# 1) 列出 /home/hzeng/envs
print('----- envs dir -----')
try:
    for e in sorted(os.listdir('/home/hzeng/envs')):
        print(e)
except Exception as ex:
    print('ERR', ex)

# 2) MASKCO_env 可导入性
print('----- MASKCO_env imports -----')
import subprocess
py = '/home/hzeng/envs/MASKCO_env/bin/python'
for mod in ('torch','tensordict','einops','entmax','rl4co','torchrl','lightning','yaml','numpy','hydra','pandas','tqdm','vrplib'):
    r = subprocess.run([py,'-c','import importlib.util;print(importlib.util.find_spec(%r) is not None)' % mod],
                       capture_output=True, text=True, timeout=120)
    print(mod, '->', r.stdout.strip() or r.stderr.strip()[:200])

# 3) 其他 env 里有没有 rl4co / tensordict
print('----- search rl4co in other envs -----')
for e in os.listdir('/home/hzeng/envs'):
    if e == 'MASKCO_env': continue
    p = '/home/hzeng/envs/' + e + '/lib'
    if os.path.isdir(p):
        found = []
        try:
            for d in os.listdir(p):
                for sub in os.listdir(p + '/' + d):
                    if 'site-packages' in sub:
                        sp = p + '/' + d + '/' + sub
                        for name in ('rl4co','tensordict','torchrl','lightning'):
                            if os.path.isdir(sp + '/' + name) or os.path.isfile(sp + '/' + name + '.py'):
                                found.append(name)
        except Exception:
            pass
        if found:
            print(e, '->', sorted(set(found)))

# 4) RF 配置
print('----- rf-transformer-100.yaml -----')
p = Path('/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets/RouteFinder/configs/experiment/main/rf/rf-transformer-100.yaml')
print(p.read_text() if p.exists() else 'MISSING')

# 5) 权重文件格式
print('----- policy.pt keys -----')
import torch
for name in ('CaDA', 'RouteFinder'):
    p = '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets/%s/policy.pt' % name
    obj = torch.load(p, map_location='cpu')
    print('==', name, 'top type:', type(obj).__name__)
    if isinstance(obj, dict):
        print('  keys:', list(obj.keys()))
        for k, v in obj.items():
            if isinstance(v, dict):
                ks = list(v.keys())
                print('   ', k, '-> dict, n=', len(ks), 'sample:', ks[:8])
                for kk in ks[:3]:
                    vv = v[kk]
                    print('      ', kk, tuple(vv.shape) if hasattr(vv, 'shape') else type(vv).__name__)
            else:
                print('   ', k, '->', type(v).__name__)
    elif hasattr(obj, 'state_dict'):
        sd = obj.state_dict()
        print('  state_dict n=', len(sd), 'sample:', list(sd.keys())[:8])
    print('  rng/extra:', {k: (type(v).__name__) for k, v in (obj.items() if isinstance(obj, dict) else []) if not isinstance(v, dict) and k != 'model_state_dict'})
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/env_probe.txt").write_text(out, encoding="utf-8")
    print(out)
finally:
    client.close()
