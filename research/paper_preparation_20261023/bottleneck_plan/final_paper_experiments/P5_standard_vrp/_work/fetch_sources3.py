# -*- coding: utf-8 -*-
"""远端只读抓取第三批：RRNCO 剩余关键文件。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, get  # noqa: E402

ASSETS = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets"
OUT = Path(__file__).parent / "remote_assets"

WANT = [
    "RRNCO/rrnco/models/utils/transforms.py",
    "RRNCO/rrnco/models/decoder.py",
    "RRNCO/rrnco/models/decoding.py",
    "RRNCO/rrnco/models/encoder.py",
    "RRNCO/rrnco/models/env_embeddings/__init__.py",
    "RRNCO/rrnco/models/env_embeddings/context.py",
    "RRNCO/rrnco/envs/rmtvrp/selectstartnodes.py",
    "RRNCO/rrnco/envs/__init__.py",
    "RRNCO/rrnco/envs/rcvrp/env.py",
    "MVMoE/models/MOELayer.py",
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
