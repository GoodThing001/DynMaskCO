# -*- coding: utf-8 -*-
"""远端探查：其它 python 环境、pip/网络可用性、checkpoint 元信息。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402


def main() -> int:
    client = connect()
    try:
        # 1) 现有环境列表
        code, out, err = run(client, "ls -1 /home/hzeng/envs/ 2>/dev/null; echo ----; "
                            "ls -1 /home/hzeng/envs/*/bin/python 2>/dev/null", timeout=60)
        print(out)
        # 2) 网络探测（PyPI）
        code, out, err = run(client, "timeout 25 /home/hzeng/envs/MASKCO_env/bin/python -B -c "
                            "\"import urllib.request;"
                            "r=urllib.request.urlopen('https://pypi.org/simple/torchrl/',timeout=20);"
                            "print('PYPI_OK', r.status)\" 2>&1 | tail -2", timeout=90)
        print("NET:", out.strip()[-300:])
        # 3) pip 可用性
        code, out, err = run(client, "/home/hzeng/envs/MASKCO_env/bin/python -m pip --version 2>&1 | head -2",
                            timeout=60)
        print("PIP:", out.strip())
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
