# -*- coding: utf-8 -*-
"""读取正式验证结果（JSON 文件 + tmux 状态 + 日志）。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import json, subprocess
from pathlib import Path
v = Path('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/verify_cada_rf')
for name in ('res_cada_cvrp', 'res_cada_vrptw', 'res_rf_cvrp', 'res_rf_vrptw',
             'res_cada_cvrp_s1', 'res_cada_vrptw_s1', 'res_rf_cvrp_s1', 'res_rf_vrptw_s1'):
    p = v / (name + '.json')
    print('=' * 8, name, '=' * 8)
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8'))
        # 只打印关键字段，避免冗长
        print(json.dumps({k: d.get(k) for k in
                          ('method', 'objective', 'seed', 'status', 'ok', 'K',
                           'distance', 'distance_rounded', 'distance_raw',
                           'elapsed_s', 'affinity', 'error')},
                         ensure_ascii=False, indent=1))
    else:
        print('(not done)')
for sess in ('p5_verify_cada', 'p5_verify_rf'):
    r = subprocess.run(['tmux', 'has-session', '-t', sess], capture_output=True)
    print(sess, 'tmux alive:', r.returncode == 0)
print('PROBE_DONE')
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
