# -*- coding: utf-8 -*-
"""核验远端既有方法文件是否被上传改动，并删除误上传的 mvmoe.py/rrnco.py 恢复原状。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

LOCAL_SHAS = {
    "am.py": "531add6ed5f097817d0a2020d03e911f0682b5d5c91a915e6d1be14ecd0cfc85",
    "pomo.py": "fea6081294d854b3630892575086f0d0e8ce17ea8808939088f522b032b77855",
    "car.py": "313c2c98b4d8b54308f852d662579e263d02999a318a23b8daf147b69f240bcf",
    "deepaco.py": "2e31109643997c81aa00bcd6a9b7138ffc7b9f1e464438c4a35c725cace88efb",
}

BODY = r'''
import hashlib, json, os
from pathlib import Path
base = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods'
local = ''' + repr(LOCAL_SHAS) + r'''
out = {}
for name, h in local.items():
    p = Path(base + '/' + name)
    out[name] = hashlib.sha256(p.read_bytes()).hexdigest() == h
print(json.dumps(out))
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
    # 删除误上传的两个文件（远端原先没有）
    rm = transport.remote_exec(client, "rm -f /home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods/mvmoe.py /home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods/rrnco.py && ls /home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods")
    print(rm)
finally:
    client.close()
