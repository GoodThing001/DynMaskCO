# -*- coding: utf-8 -*-
"""读取远端冒烟测试日志与 tmux 状态。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import subprocess
from pathlib import Path
v = Path('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf')
for name in ('smoke_cada', 'smoke_rf'):
    print('=' * 10, name, '=' * 10)
    p = v / (name + '.log')
    if p.exists():
        print(p.read_text(encoding='utf-8', errors='replace')[-4000:])
    else:
        print('no log yet')
    r = subprocess.run(['tmux', 'has-session', '-t', name.replace('smoke_', 'p5_smoke_')], capture_output=True)
    print('tmux alive:', r.returncode == 0)
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
