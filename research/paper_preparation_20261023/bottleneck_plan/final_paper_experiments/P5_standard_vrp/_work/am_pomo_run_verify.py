# -*- coding: utf-8 -*-
'''远端执行验证（长超时版，适配 POMO 的 CPU 推理时长）。
用法：python -B am_pomo_run_verify.py <am|pomo> <seed>
'''
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
PY = '/home/hzeng/envs/MASKCO_env/bin/python'


def main():
    method = sys.argv[1]
    seed = sys.argv[2] if len(sys.argv) > 2 else '68001'
    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        # 单核 taskset -c 30；PYTHONPATH 指向标准模块根
        cmd = ('taskset -c 30 env PYTHONPATH=%s %s -B %s/external01/verify_am_pomo.py %s %s'
               % (P5, PY, P5, method, seed))
        print('CMD:', cmd)
        _, out, err = client.exec_command(cmd, timeout=30)
        out.channel.settimeout(1500)  # 长超时：POMO 8x100 CPU 推理
        stdout = out.read().decode('utf-8', 'replace')
        stderr = err.read().decode('utf-8', 'replace')
        code = out.channel.recv_exit_status()
        print('exit=%d' % code)
        print('=== stdout ===')
        print(stdout)
        if stderr.strip():
            print('=== stderr ===')
            print(stderr[-8000:])
    finally:
        client.close()


if __name__ == '__main__':
    main()
