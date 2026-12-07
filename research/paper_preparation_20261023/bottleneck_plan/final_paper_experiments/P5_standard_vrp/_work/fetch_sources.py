# -*- coding: utf-8 -*-
"""远端只读抓取第二批：两仓库关键源码文件（本地细读用）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, get  # noqa: E402

ASSETS = "/home/hzeng/project/MASKCO-Main/_maskco_recent5_20261120/assets"
OUT = Path(__file__).parent / "remote_assets"

WANT = [
    # MVMoE
    "MVMoE/envs/__init__.py",
    "MVMoE/envs/VRPTWEnv.py",
    "MVMoE/envs/CVRPEnv.py",
    "MVMoE/models/__init__.py",
    "MVMoE/models/MTLModel.py",
    "MVMoE/models/MOEModel.py",
    "MVMoE/models/MOEModel_Light.py",
    "MVMoE/models/SINGLEModel.py",
    "MVMoE/models/MOELayer.py",
    # RRNCO
    "RRNCO/rrnco/__init__.py",
    "RRNCO/rrnco/utils.py",
    "RRNCO/rrnco/models/__init__.py",
    "RRNCO/rrnco/models/policy.py",
    "RRNCO/rrnco/models/decoding.py",
    "RRNCO/rrnco/models/rl.py",
    "RRNCO/rrnco/models/env_embeddings/rcvrptw.py",
    "RRNCO/rrnco/envs/__init__.py",
    "RRNCO/rrnco/envs/rmtvrp/__init__.py",
    "RRNCO/rrnco/envs/rmtvrp/env.py",
    "RRNCO/rrnco/envs/rmtvrp/generator.py",
    "RRNCO/rrnco/envs/rmtvrp/utils.py",
    "RRNCO/rrnco/envs/rmtvrp/sampler.py",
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
