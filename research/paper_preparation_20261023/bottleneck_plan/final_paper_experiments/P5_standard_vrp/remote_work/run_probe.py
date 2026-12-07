# -*- coding: utf-8 -*-
"""本地运行：上传探测脚本到远端并在空闲核 30 上执行（单核、只读）。"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport
transport.record = lambda *a, **k: None  # 不写本地 transport 事件记录

REMOTE_DIR = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01'
PY = '/home/hzeng/envs/MASKCO_env/bin/python'
HERE = Path(__file__).parent

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    # 确保远端工作目录存在（不存在则 mkdir，仅自己目录）
    transport.remote_exec(client, 'mkdir -p ' + REMOTE_DIR + '/methods ' + REMOTE_DIR + '/probe')
    sftp = transport.open_sftp(client)
    sftp.put(str(HERE / 'probe_remote.py'), REMOTE_DIR + '/probe/probe_remote.py')
    sftp.close()
    # 远端单核（空闲核 30）执行探测，避免影响 0-25 上其他实验
    out = transport.remote_exec(client, 'taskset -c 30 ' + PY + ' -B ' + REMOTE_DIR + '/probe/probe_remote.py')
    print(out)
finally:
    client.close()
