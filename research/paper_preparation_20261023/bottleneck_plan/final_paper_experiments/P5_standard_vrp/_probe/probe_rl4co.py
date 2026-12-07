# -*- coding: utf-8 -*-
"""读取 cc_compare env 中 rl4co 版本与所需源码文件（只读，供本地 vendor 参考）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import glob, os
from pathlib import Path

# 找到 cc_compare env 的 site-packages
sp = None
for p in glob.glob('/home/hzeng/envs/cc_compare/lib/*/site-packages'):
    sp = p
print('site-packages:', sp)

# 版本信息文件
for name in ('rl4co', 'tensordict', 'torchrl', 'lightning'):
    for meta in glob.glob(sp + '/' + name + '*.dist-info/METADATA'):
        print('=' * 5, name, 'METADATA', '=' * 5)
        txt = Path(meta).read_text(encoding='utf-8', errors='replace')
        lines = txt.splitlines()
        for i, l in enumerate(lines):
            if l.startswith(('Name:', 'Version:', 'Requires-Dist: torch', 'Requires-Python')):
                print(l)
        break

files = [
    'rl4co/models/zoo/am/policy.py',
    'rl4co/models/zoo/am/decoder.py',
    'rl4co/models/nn/attention.py',
    'rl4co/models/nn/env_embeddings/dynamic.py',
    'rl4co/models/nn/env_embeddings/context.py',
    'rl4co/utils/ops.py',
    'rl4co/utils/pylogger.py',
    'rl4co/envs/common/utils.py',
    'rl4co/envs/common/base.py',
    'rl4co/data/utils.py',
]
for f in files:
    p = Path(sp + '/' + f)
    print('=' * 8, f, '=' * 8)
    print(p.read_text(encoding='utf-8', errors='replace') if p.exists() else 'MISSING')
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/rl4co_dump.txt").write_text(out, encoding="utf-8")
    print(out[:1500])
    print('...[dump saved, total chars =', len(out), ']')
finally:
    client.close()
