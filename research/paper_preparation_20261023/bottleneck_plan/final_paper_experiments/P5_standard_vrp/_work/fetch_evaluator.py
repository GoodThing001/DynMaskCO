# -*- coding: utf-8 -*-
"""远端只读抓取：standard_vrp 评价器源码（本地细读）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, get  # noqa: E402

STD = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5"
OUT = Path(__file__).parent / "remote_assets" / "standard_vrp"

WANT = [
    "standard_vrp/core/standard_evaluator.py",
]


def main() -> int:
    client = connect()
    try:
        with client.open_sftp() as s:
            for rel in WANT:
                dst = OUT / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    s.get(STD + "/" + rel, str(dst))
                    print("OK  ", rel)
                except Exception as exc:  # noqa: BLE001
                    print("FAIL", rel, type(exc).__name__, str(exc)[:200])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
