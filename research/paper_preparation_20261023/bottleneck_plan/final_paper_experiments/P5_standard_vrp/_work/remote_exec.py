# -*- coding: utf-8 -*-
"""远端执行单条命令（本地脚本）。用法：python -B remote_exec.py <超时秒> <命令...>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: remote_exec.py <超时秒> <命令...>", file=sys.stderr)
        return 2
    timeout = int(sys.argv[1])
    cmd = " ".join(sys.argv[2:])
    client = connect()
    try:
        code, stdout, stderr = run(client, cmd, timeout=timeout)
        sys.stdout.write(stdout)
        if stderr.strip():
            sys.stderr.write("[stderr]\n" + stderr)
        return code
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
