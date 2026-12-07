# -*- coding: utf-8 -*-
"""终检：远端文件身份核验 + tmux 会话清理确认（只读）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

LOCAL = ROOT / "research/paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P5_standard_vrp/methods"
import hashlib
local_shas = {}
for p in sorted(LOCAL.rglob("*.py")):
    rel = p.relative_to(LOCAL).as_posix()
    if rel.split("/")[0] in ("cada.py", "routefinder.py", "_mtvrp_common.py", "_vendor"):
        local_shas[rel] = hashlib.sha256(p.read_bytes()).hexdigest()

BODY = r'''
import hashlib, json, subprocess
from pathlib import Path
base = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods'
local = ''' + repr(local_shas) + r'''
ok, bad = [], []
for rel, h in local.items():
    got = hashlib.sha256(Path(base + '/' + rel).read_bytes()).hexdigest()
    (ok if got == h else bad).append((rel, got == h))
print(json.dumps(dict(match=len(ok), mismatch=[r for r, s in bad]), ensure_ascii=False))
for sess in ('p5_smoke_cada', 'p5_smoke_rf', 'p5_verify_cada', 'p5_verify_rf',
             'p5_seed1_cada', 'p5_seed1_rf'):
    r = subprocess.run(['tmux', 'has-session', '-t', sess], capture_output=True)
    print(sess, 'alive:', r.returncode == 0)
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
