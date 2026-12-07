# -*- coding: utf-8 -*-
"""远端探查：MVMoE 全部 envs/models 文件的非标准库 import（确认自包含）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402

CMD = (
    "cd /home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets/MVMoE && "
    "grep -Hn '^import\\|^from' envs/*.py models/*.py | grep -v ': *#'"
)


def main() -> int:
    client = connect()
    try:
        code, out, err = run(client, CMD, timeout=90)
        print(out)
        if err.strip():
            print("[stderr]", err[-500:])
        return code
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
