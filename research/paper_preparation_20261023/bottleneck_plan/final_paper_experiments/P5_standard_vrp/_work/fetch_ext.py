# -*- coding: utf-8 -*-
"""远端只读抓取：external01 现有统一工作器与方法适配器（对齐接口约定）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, get  # noqa: E402

EXT = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01"
OUT = Path(__file__).parent / "remote_assets" / "external01"

WANT = ["unified_worker.py", "unified_runner.py", "phase.json", "status.json", "methods/am.py", "methods/pomo.py"]


def main() -> int:
    client = connect()
    try:
        for rel in WANT:
            dst = OUT / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                get(client, EXT + "/" + rel, str(dst))
                print("OK  ", rel)
            except Exception as exc:  # noqa: BLE001
                print("FAIL", rel, type(exc).__name__, str(exc)[:200])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
