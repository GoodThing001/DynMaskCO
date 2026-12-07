# -*- coding: utf-8 -*-
"""本地运行：上传 DeepACO 需求特征口径 A/B 诊断脚本，在空闲核 30 单核执行。"""
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT /
                       'research/paper_preparation_20261023/bottleneck_plan/'
                       'final_paper_experiments/P5_standard_vrp/_work'))
from remote_lib import connect, run, put, REMOTE_PY  # noqa: E402

HERE = Path(__file__).parent
REMOTE_SCRATCH = ('/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/'
                  'external01/verify_deepaco_car')


def main():
    client = connect()
    try:
        run(client, 'mkdir -p ' + REMOTE_SCRATCH)
        put(client, str(HERE / 'ab_deepaco.py'), REMOTE_SCRATCH + '/ab_deepaco.py')
        code, out, err = run(client,
                             'taskset -c 30 %s -B %s/ab_deepaco.py' % (
                                 REMOTE_PY, REMOTE_SCRATCH),
                             timeout=1500)
        print(out)
        if err.strip():
            print('[stderr tail]', err[-3000:])
        print('[exit code]', code, flush=True)
    finally:
        client.close()


if __name__ == '__main__':
    main()
