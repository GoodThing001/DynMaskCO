# -*- coding: utf-8 -*-
"""读取 rl4co 0.6.0 ConstructivePolicy 基类与嵌入注册表（只读）。"""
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
    'rl4co/models/common/constructive/base.py',
    'rl4co/models/nn/env_embeddings/init.py',
    'rl4co/models/nn/env_embeddings/edge.py',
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
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/rl4co_dump3.txt").write_text(out, encoding="utf-8")
    print(out[:1000])
    print('...[dump saved, total chars =', len(out), ']')
finally:
    client.close()
