# -*- coding: utf-8 -*-
"""上传 rrnco_probe.py 到远端工作目录并以 cc_compare 环境执行（taskset 单核）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, put, run  # noqa: E402

REMOTE_DIR = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
LOCAL = Path(__file__).parent / "rrnco_probe.py"


def main() -> int:
    client = connect()
    try:
        code, out, err = run(client, "mkdir -p " + REMOTE_DIR, timeout=60)
        put(client, LOCAL, REMOTE_DIR + "/rrnco_probe.py")
        print("uploaded ->", REMOTE_DIR + "/rrnco_probe.py")
        cmd = (
            "taskset -c 30 /home/hzeng/envs/cc_compare/bin/python -B "
            + REMOTE_DIR
            + "/rrnco_probe.py"
        )
        code, out, err = run(client, cmd, timeout=900)
        print("exit=%d" % code)
        print(out)
        if err.strip():
            print("[stderr]\n" + err[-3000:])
        return code
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
