# -*- coding: utf-8 -*-
"""本地运行：核验远端 external01/methods 下 deepaco.py/car.py 与本地字节一致。"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(r"D:\PyCharm_\MASKCO-Main")
sys.path.insert(0, str(ROOT /
                       'research/paper_preparation_20261023/bottleneck_plan/'
                       'final_paper_experiments/P5_standard_vrp/_work'))
from remote_lib import connect, run, REMOTE_METHODS  # noqa: E402

HERE = Path(__file__).parent
METHODS_LOCAL = HERE.parent / 'methods'


def main():
    local_shas = {}
    for name in ('deepaco.py', 'car.py'):
        p = METHODS_LOCAL / name
        local_shas[name] = hashlib.sha256(p.read_bytes()).hexdigest()

    client = connect()
    try:
        for name in ('deepaco.py', 'car.py'):
            code, out, err = run(client,
                                 'sha256sum ' + REMOTE_METHODS + '/' + name)
            remote_sha = out.split()[0] if out.strip() else 'MISSING'
            match = (remote_sha == local_shas[name])
            print('%s local=%s remote=%s match=%s' % (name, local_shas[name],
                                                      remote_sha, match))
    finally:
        client.close()


if __name__ == '__main__':
    main()
