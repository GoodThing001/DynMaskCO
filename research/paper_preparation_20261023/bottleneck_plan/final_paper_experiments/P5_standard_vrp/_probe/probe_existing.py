# -*- coding: utf-8 -*-
"""查看远端既有方法 am.py 与统一工作器对 solve 的调用约定（只读）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
from pathlib import Path
base = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01'
for f in ('methods/am.py', 'unified_worker.py'):
    p = Path(base + '/' + f)
    print('=' * 10, f, '=' * 10)
    print(p.read_text(encoding='utf-8', errors='replace'))
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    (ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/_probe/existing_methods_dump.txt").write_text(out, encoding="utf-8")
    print(out[:6000])
    print('...[dump saved, total chars =', len(out), ']')
finally:
    client.close()
