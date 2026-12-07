# -*- coding: utf-8 -*-
'''上传适配模块（am.py/pomo.py）与远端验证脚本到 external01/，并核验 sha256。
用法：python -B am_pomo_put_methods.py
'''
import hashlib
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
METHODS = P5 + '/external01/methods'
LOCAL_METHODS = ROOT / ('research/paper_preparation_20261023/bottleneck_plan/'
                        'final_paper_experiments/P5_standard_vrp/methods')
LOCAL_WORK = ROOT / ('research/paper_preparation_20261023/bottleneck_plan/'
                     'final_paper_experiments/P5_standard_vrp/_work')

FILES = [
    (LOCAL_METHODS / 'am.py', METHODS + '/am.py'),
    (LOCAL_METHODS / 'pomo.py', METHODS + '/pomo.py'),
    (LOCAL_WORK / 'verify_am_pomo.py', P5 + '/external01/verify_am_pomo.py'),
]


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def mkdirs(sftp, remote_dir):
    parts = remote_dir.split('/')
    cur = ''
    for part in parts:
        if not part:
            cur = '/'
            continue
        cur = cur + '/' + part if cur and cur != '/' else (cur + part if cur else '/' + part)
        try:
            sftp.mkdir(cur)
        except OSError:
            pass


def main():
    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        with client.open_sftp() as sftp:
            mkdirs(sftp, METHODS)
            for local, remote in FILES:
                sftp.put(str(local), remote)
        for local, remote in FILES:
            out = transport.remote_exec(client, 'sha256sum ' + remote).strip()
            want = sha256_file(local)
            ok = out.split()[0] == want if out else False
            print('%s  %s  %s' % ('OK ' if ok else 'BAD', remote, want))
    finally:
        client.close()


if __name__ == '__main__':
    main()
