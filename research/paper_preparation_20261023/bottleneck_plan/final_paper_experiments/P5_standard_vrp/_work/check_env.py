# -*- coding: utf-8 -*-
"""远端环境探查：python 版本、关键包、目录存在性。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402

PY = "/home/hzeng/envs/MASKCO_env/bin/python"
CODE = (
    "import sys; print(sys.version); "
    "import torch; print('torch', torch.__version__); "
    "import numpy; print('numpy', numpy.__version__); "
    "mods=['rl4co','torchrl','tensordict','lightning','torch_geometric','scipy','gymnasium']; "
    "import importlib; "
    "print('MODS', {m: bool(importlib.util.find_spec(m)) for m in mods})"
)
CMD = PY + " -B -c " + repr(CODE)


def main() -> int:
    client = connect()
    try:
        code, out, err = run(client, CMD, timeout=240)
        print("exit=%d" % code)
        print(out)
        if err.strip():
            print("[stderr]\n" + err)
        return code
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
