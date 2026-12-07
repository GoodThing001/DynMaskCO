# -*- coding: utf-8 -*-
'''远端探查脚本：检查 P5 目录、ext_repos、external01/methods、实例文件与 python/torch 环境。
用法：$env:PYTHONIOENCODING='utf-8'; python -B am_pomo_probe_remote.py
'''
import sys
from pathlib import Path

ROOT = Path(r'D:\PyCharm_\MASKCO-Main')
sys.path.insert(0, str(ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport  # noqa: E402

transport.record = lambda *a, **k: None

P5 = '/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5'
PY = '/home/hzeng/envs/MASKCO_env/bin/python'


def exec_quiet(client, cmd):
    '''执行远端命令，返回 stdout（错误时返回错误描述文本，不抛异常）。'''
    try:
        return transport.remote_exec(client, cmd)
    except Exception as exc:  # noqa: BLE001 —— 探查脚本：错误转文本继续
        return '[ERROR] %s: %s' % (type(exc).__name__, exc)


def main():
    client, _ = transport.connect(ROOT / '.vscode/sftp.json')
    try:
        print('=== P5 顶层 ===')
        print(exec_quiet(client, 'ls -la %s' % P5))
        print('=== ext_repos ===')
        print(exec_quiet(client, 'ls -la %s/ext_repos 2>/dev/null || echo EXT_REPOS_NOT_EXIST' % P5))
        print('=== external01 ===')
        print(exec_quiet(client, 'ls -la %s/external01 2>/dev/null || echo EXTERNAL01_NOT_EXIST' % P5))
        print('=== external01/methods ===')
        print(exec_quiet(client, 'ls -la %s/external01/methods 2>/dev/null || echo METHODS_NOT_EXIST' % P5))
        print('=== 实例文件 ===')
        print(exec_quiet(client, 'ls -la %s/cvrplib/instances/X-n101-k25.vrp %s/solomon/instances/C101.vrp' % (P5, P5)))
        print('=== X-n101-k25 头部 ===')
        print(exec_quiet(client, 'head -20 %s/cvrplib/instances/X-n101-k25.vrp' % P5))
        print('=== X-n101-k25 坐标范围（min/max）===')
        coord_cmd = ('import re;'
                     't=open(' + repr(P5 + '/cvrplib/instances/X-n101-k25.vrp') + ').read();'
                     'rows=[];'
                     'sec=None;'
                     'for l in t.splitlines():'
                     ' l=l.strip();'
                     ' if l.endswith("_SECTION"): sec=l; continue'
                     ' if sec=="NODE_COORD_SECTION" and len(l.split())==3: rows.append([float(x) for x in l.split()[1:]])'
                     'xs=[r[0] for r in rows]; ys=[r[1] for r in rows];'
                     'print("n=%d x:[%g,%g] y:[%g,%g]" % (len(rows), min(xs), max(xs), min(ys), max(ys)))')
        print(exec_quiet(client, PY + ' -B -c "' + coord_cmd + '"'))
        print('=== python/torch ===')
        print(exec_quiet(client, PY + ' -B -c "import torch,numpy,sys;'
                              'print(sys.version.split()[0]);'
                              'print(torch.__version__);'
                              'print(numpy.__version__);'
                              'print(torch.get_num_threads())"'))
        print('=== 核数与负载（只看 0-31 是否空闲）===')
        print(exec_quiet(client, 'nproc; uptime'))
        print('=== taskset 可用性 ===')
        print(exec_quiet(client, 'which taskset'))
    finally:
        client.close()


if __name__ == '__main__':
    main()
