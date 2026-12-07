# -*- coding: utf-8 -*-
"""检查 cc_compare 环境版本与 routefinder 包导入兼容性（只读）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import subprocess, json
py = '/home/hzeng/envs/cc_compare/bin/python'
code = '''
import importlib.metadata as md, torch, sys
print('python', sys.version.split()[0])
for p in ('torch','tensordict','torchrl','rl4co','lightning','einops','entmax','numpy','hydra-core','yaml'):
    try:
        print(p, md.version(p))
    except Exception as e:
        print(p, 'MISSING')
print('torch cuda available:', torch.cuda.is_available())
print('torch version:', torch.__version__)
'''
r = subprocess.run([py, '-c', code], capture_output=True, text=True, timeout=240)
print(r.stdout)
print('STDERR:', r.stderr[-2000:])

# 导入 routefinder 包（从作者资产路径）
code2 = '''
import sys, importlib
sys.path.insert(0, '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets/RouteFinder')
import routefinder
print('routefinder imported from', routefinder.__file__)
from routefinder.envs.mtvrp.env import MTVRPEnv
print('MTVRPEnv OK')
from routefinder.models.policy import RouteFinderPolicy
print('RouteFinderPolicy OK')
from routefinder.models.model import RouteFinderBase
print('RouteFinderBase OK')
import rl4co
print('rl4co', rl4co.__file__)
from rl4co.models.zoo.am import AttentionModelPolicy
print('AM policy ok')
'''
r2 = subprocess.run([py, '-c', code2], capture_output=True, text=True, timeout=240)
print('--- import test ---')
print(r2.stdout)
print('STDERR:', r2.stderr[-3000:])
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
