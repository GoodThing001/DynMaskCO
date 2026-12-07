# -*- coding: utf-8 -*-
'''上传归一化消融脚本到远端并执行（临时探查，跑完即删）。用法：python -B am_pomo_run_ab.py'''
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
PY = '/home/hzeng/envs/MASKCO_env/bin/python'
LOCAL = ROOT / ('research/paper_preparation_20261023/bottleneck_plan/'
                'final_paper_experiments/P5_standard_vrp/_work/verify_normalize_ab.py')
REMOTE = P5 + '/external01/verify_normalize_ab.py'


def main():
    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        with client.open_sftp() as sftp:
            sftp.put(str(LOCAL), REMOTE)
        cmd = 'taskset -c 30 env PYTHONPATH=%s %s -B %s' % (P5, PY, REMOTE)
        _, out, err = client.exec_command(cmd, timeout=30)
        out.channel.settimeout(1500)
        stdout = out.read().decode('utf-8', 'replace')
        stderr = err.read().decode('utf-8', 'replace')
        code = out.channel.recv_exit_status()
        print('exit=%d' % code)
        print(stdout)
        if stderr.strip():
            print('[stderr]')
            print(stderr[-6000:])
        # 用完删除临时脚本
        try:
            with client.open_sftp() as sftp:
                sftp.remove(REMOTE)
            print('(临时消融脚本已删除)')
        except OSError:
            pass
    finally:
        client.close()


if __name__ == '__main__':
    main()
