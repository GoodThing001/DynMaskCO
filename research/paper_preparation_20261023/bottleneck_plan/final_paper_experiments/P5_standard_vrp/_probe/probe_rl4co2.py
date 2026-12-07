# -*- coding: utf-8 -*-
"""读取 rl4co 0.6.0 剩余依赖源码（只读，供本地 vendor 参考）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import glob
from pathlib import Path
sp = None
for p in glob.glob('/home/hzeng/envs/cc_compare/lib/*/site-packages'):
    sp = p
files = [
    'rl4co/models/common/constructive/autoregressive/policy.py',
    'rl4co/models/common/constructive/autoregressive/decoder.py',
    'rl4co/models/common/constructive/autoregressive/encoder.py',
    'rl4co/models/common/constructive/autoregressive/env_embedding.py',
    'rl4co/models/common/constructive/autoregressive/__init__.py',
    'rl4co/models/zoo/am/encoder.py',
    'rl4co/models/nn/env_embeddings/__init__.py',
    'rl4co/models/nn/mlp.py',
    'rl4co/models/nn/moe.py',
    'rl4co/utils/__init__.py',
    'rl4co/envs/__init__.py',
    'rl4co/utils/decoding.py',
    'rl4co/models/common/constructive/autoregressive/utils.py',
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
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/rl4co_dump2.txt").write_text(out, encoding="utf-8")
    print(out[:1200])
    print('...[dump saved, total chars =', len(out), ']')
finally:
    client.close()
