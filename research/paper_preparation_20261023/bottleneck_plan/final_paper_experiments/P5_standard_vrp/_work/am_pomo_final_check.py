# -*- coding: utf-8 -*-
'''最终状态确认：ext_repos 结构、external01/methods 内容、临时文件清理情况。'''
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'


def main():
    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        print('=== ext_repos 顶层 ===')
        print(transport.remote_exec(client, 'ls %s/ext_repos' % P5))
        print('=== ext_repos 文件树（文件数统计）===')
        print(transport.remote_exec(client,
                                    'find %s/ext_repos -type f | wc -l' % P5))
        print('=== AttentionModel 文件树 ===')
        print(transport.remote_exec(client,
                                    'find %s/ext_repos/AttentionModel -type f | sort' % P5))
        print('=== POMO 文件树 ===')
        print(transport.remote_exec(client,
                                    'find %s/ext_repos/POMO -type f | sort' % P5))
        print('=== external01 ===')
        print(transport.remote_exec(client, 'ls -la %s/external01 %s/external01/methods' % (P5, P5)))
        print('=== /tmp 残留临时输入 ===')
        print(transport.remote_exec(client, 'ls /tmp/pomo_input_* 2>/dev/null || echo NONE'))
    finally:
        client.close()


if __name__ == '__main__':
    main()
