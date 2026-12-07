# -*- coding: utf-8 -*-
"""本地运行：上传 deepaco/car 适配模块到远端，并在空闲核 30/31 上单核验证。

两方法各起独立进程（deepaco→核30，car→核31），互不干扰；不使用 0-25 被占核，
不启动任何长时间批次。
"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT /
                       'research/paper_preparation_20261023/bottleneck_plan/'
                       'final_paper_experiments/P5_standard_vrp/_work'))
from remote_lib import connect, run, put, REMOTE_PY, REMOTE_METHODS  # noqa: E402

HERE = Path(__file__).parent
METHODS_LOCAL = HERE.parent / 'methods'
REMOTE_SCRATCH = ('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/'
                  'external01/verify_deepaco_car')


def main():
    client = connect()
    try:
        run(client, 'mkdir -p ' + REMOTE_SCRATCH)
        # 上传两个适配模块（远端正式路径 external01/methods/）与验证脚本
        put(client, str(METHODS_LOCAL / 'deepaco.py'), REMOTE_METHODS + '/deepaco.py')
        put(client, str(METHODS_LOCAL / 'car.py'), REMOTE_METHODS + '/car.py')
        put(client, str(HERE / 'verify_method.py'), REMOTE_SCRATCH + '/verify_method.py')

        # 分方法分进程验证：deepaco 用空闲核 30，car 用空闲核 31，均单核
        for name, core in [('deepaco', 30), ('car', 31)]:
            print('=' * 70)
            print('VERIFY %s on core %d' % (name, core), flush=True)
            code, out, err = run(
                client,
                'taskset -c %d %s -B %s/verify_method.py %s' % (
                    core, REMOTE_PY, REMOTE_SCRATCH, name),
                timeout=1500)
            print(out)
            if err.strip():
                print('[stderr tail]', err[-3000:])
            print('[exit code]', code, flush=True)
    finally:
        client.close()


if __name__ == '__main__':
    main()
