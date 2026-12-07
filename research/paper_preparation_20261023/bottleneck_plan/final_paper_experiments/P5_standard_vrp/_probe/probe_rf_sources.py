# -*- coding: utf-8 -*-
"""读取 RouteFinder 环境/嵌入/求解源码，并检查各 env 的 tensordict 等包。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import json, subprocess, os
from pathlib import Path

base = '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets/RouteFinder'
files = [
    'routefinder/envs/mtvrp/env.py',
    'routefinder/envs/mtvrp/generator.py',
    'routefinder/envs/mtvrp/utils.py',
    'routefinder/envs/mtvrp/selectstartnodes.py',
    'routefinder/models/env_embeddings/mtvrp/__init__.py',
    'routefinder/models/env_embeddings/mtvrp/init.py',
    'routefinder/models/env_embeddings/mtvrp/context.py',
    'routefinder/models/nn/transformer.py',
    'routefinder/baselines/solve.py',
    'routefinder/baselines/pyvrp.py',
    'routefinder/envs/mtvrp/__init__.py',
]
for f in files:
    p = Path(base + '/' + f)
    print('=' * 10, f, '=' * 10)
    if p.is_dir():
        for e in sorted(p.rglob('*.py')):
            print('  [file]', e.relative_to(p), e.stat().st_size)
    elif p.exists():
        print(p.read_text(encoding='utf-8', errors='replace'))
    else:
        print('MISSING')

# 各 env 检查 tensordict/rl4co/torchrl/lightning
print('=' * 10, 'env package check', '=' * 10)
for e in ('cc_compare', 'a1_ext', 'rlnn', 'rlnn_mamba', 'aegiscd'):
    py = '/home/hzeng/envs/%s/bin/python' % e
    if not os.path.exists(py):
        print(e, ': no python')
        continue
    try:
        r = subprocess.run([py, '-c', 'import importlib.util as u; print(",".join(m for m in ("tensordict","torchrl","rl4co","lightning","einops","entmax") if u.find_spec(m)))'],
                           capture_output=True, text=True, timeout=180)
        print(e, '->', (r.stdout or r.stderr).strip()[:300])
    except Exception as ex:
        print(e, 'ERR', ex)
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/rf_sources_dump.txt").write_text(out, encoding="utf-8")
    print(out[:3000])
    print('...[dump saved, total chars =', len(out), ']')
finally:
    client.close()
