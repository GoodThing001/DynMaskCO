# -*- coding: utf-8 -*-
"""核验远端目录、standard_vrp 路径、资产文件身份与实例文件。"""
import shlex
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/tools"))
import action_calibration_t2_resume as transport

transport.record = lambda *a, **k: None

BODY = r'''
import hashlib, json, os
from pathlib import Path

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

out = {}
for p in ['/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01',
          '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods']:
    out['exists ' + p] = os.path.isdir(p)
    if os.path.isdir(p):
        out['ls ' + p] = os.listdir(p)
out['standard_vrp dir'] = os.path.isdir('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/standard_vrp')
out['evaluator file'] = os.path.isfile('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/standard_vrp/core/standard_evaluator.py')
out['X-n101-k25'] = os.path.isfile('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/cvrplib/instances/X-n101-k25.vrp')
out['C101'] = os.path.isfile('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/solomon/instances/C101.vrp')
base = '/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/neural_assets'
out['sha model.py'] = sha(base + '/CaDA/100/model.py')
out['sha config.yaml'] = sha(base + '/CaDA/100/config.yaml')
out['sha functions.py'] = sha(base + '/CaDA/utils/functions.py')
out['sha utils.py'] = sha(base + '/CaDA/utils/utils.py')
out['sha cada policy'] = sha(base + '/CaDA/policy.pt')
out['sha rf policy'] = sha(base + '/RouteFinder/policy.pt')
out['ls rf configs'] = [str(p) for p in Path(base + '/RouteFinder/configs').rglob('*')]
print(json.dumps(out, ensure_ascii=False, indent=1))
'''

client, _ = transport.connect(ROOT / ".vscode/sftp.json")
try:
    out = transport.remote_exec(client, "exec taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B -c " + shlex.quote(BODY))
    print(out)
finally:
    client.close()
