# -*- coding: utf-8 -*-
"""远端只读抓取：下载指定远端文件到本地 _work/remote_assets/（保留相对路径）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, get  # noqa: E402

ASSETS = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets"
OUT = Path(__file__).parent / "remote_assets"

# 需要抓取的文件（相对 assets/ 的路径）
WANT = [
    "MVMoE/README.md",
    "MVMoE/test.py",
    "MVMoE/Tester.py",
    "RRNCO/README.md",
    "RRNCO/test.py",
    "RRNCO/pyproject.toml",
]


def main() -> int:
    client = connect()
    try:
        for rel in WANT:
            dst = OUT / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                get(client, ASSETS + "/" + rel, dst)
                print("OK  ", rel)
            except Exception as exc:  # noqa: BLE001
                print("FAIL", rel, type(exc).__name__, str(exc)[:200])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
