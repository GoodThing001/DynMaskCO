# -*- coding: utf-8 -*-
"""读取 CaDA / RouteFinder 关键源码（只读）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
from pathlib import Path

base = '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets'
files = [
    'CaDA/utils/functions.py',
    'CaDA/utils/utils.py',
    'CaDA/100/model.py',
    'CaDA/100/config.yaml',
    'RouteFinder/configs/experiment/main/rf',
    'RouteFinder/routefinder/models/model.py',
    'RouteFinder/routefinder/models/policy.py',
    'RouteFinder/routefinder/models/encoder.py',
    'RouteFinder/routefinder/models/finetuning/baselines.py',
    'RouteFinder/routefinder/utils.py',
    'RouteFinder/routefinder/baselines/constants.py',
]
for f in files:
    p = Path(base + '/' + f)
    print('=' * 10, f, '=' * 10)
    if p.is_dir():
        for e in sorted(p.rglob('*')):
            if e.is_file():
                print('  [file]', e.relative_to(p), e.stat().st_size)
    elif p.exists():
        print(p.read_text(encoding='utf-8', errors='replace'))
    else:
        print('MISSING')
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/sources_dump.txt").write_text(out, encoding="utf-8")
    print(out)
finally:
    client.close()
