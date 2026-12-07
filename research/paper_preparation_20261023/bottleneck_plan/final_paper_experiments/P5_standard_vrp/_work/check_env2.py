# -*- coding: utf-8 -*-
"""远端探查二：各环境包版本（base64 执行）；PyPI 上 rl4co/torchrl/lightning 可用版本。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run_py  # noqa: E402

PROBE = """
import importlib, sys
info = {'py': sys.version.split()[0]}
for m in ['torch', 'torchrl', 'tensordict', 'lightning', 'rl4co']:
    try:
        mod = __import__(m)
        info[m] = getattr(mod, '__version__', 'ok')
    except Exception:
        info[m] = None
print(info)
"""

PYPI = """
import json, urllib.request
for pkg in ['rl4co', 'torchrl', 'tensordict', 'lightning']:
    try:
        d = json.load(urllib.request.urlopen('https://pypi.org/pypi/%s/json' % pkg, timeout=30))
        vs = sorted(d['releases'].keys())
        print(pkg, 'latest=', d['info']['version'], 'recent=', vs[-12:])
    except Exception as e:
        print(pkg, 'ERR', type(e).__name__, str(e)[:120])
"""


def main() -> int:
    client = connect()
    try:
        for env in ["MASKCO_env", "nexco", "rlnn", "rlnn_mamba", "a1_ext", "cc_compare", "cdmamba"]:
            py = "/home/hzeng/envs/%s/bin/python" % env
            code, out, err = run_py(client, PROBE, python=py, timeout=240)
            print(env, "->", out.strip()[-200:], ("| ERR:" + err.strip()[-120:]) if err.strip() else "")
        code, out, err = run_py(client, PYPI, python="/home/hzeng/envs/MASKCO_env/bin/python", timeout=240)
        print(out)
        if err.strip():
            print("PYPI_ERR", err.strip()[-300:])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
