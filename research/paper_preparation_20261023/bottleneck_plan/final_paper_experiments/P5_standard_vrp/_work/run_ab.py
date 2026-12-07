# -*- coding: utf-8 -*-
"""上传修复后的 rrnco.py 与 MVMoE 消融脚本，并行执行（核 30/31）。"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, put, run  # noqa: E402

WORK = Path(__file__).parent
METHODS = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
ADAPTER = Path("D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/"
               "bottleneck_plan/final_paper_experiments/P5_standard_vrp/methods")

UPLOAD = [
    (ADAPTER / "rrnco.py", METHODS + "/rrnco.py"),
    (WORK / "mvmoe_ab.py", METHODS + "/mvmoe_ab.py"),
]

CMD1 = ("taskset -c 30 /home/hzeng/envs/cc_compare/bin/python -B "
        + METHODS + "/verify_rrnco.py")
CMD2 = ("taskset -c 31 /home/hzeng/envs/MASKCO_env/bin/python -B "
        + METHODS + "/mvmoe_ab.py")


def exec_bg(client, cmd, timeout):
    box = {"code": None, "out": "", "err": ""}

    def worker():
        try:
            _, out, err = client.exec_command(cmd, timeout=30)
            out.channel.settimeout(timeout)
            box["out"] = out.read().decode("utf-8", "replace")
            box["err"] = err.read().decode("utf-8", "replace")
            box["code"] = out.channel.recv_exit_status()
        except Exception as e:  # noqa: BLE001
            box["err"] += "\n[client_exc] %s: %s" % (type(e).__name__, str(e)[:500])
            box["code"] = -1

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t, box


def main() -> int:
    client = connect()
    try:
        for local, remote in UPLOAD:
            put(client, local, remote)
            print("UPLOADED", remote)
        code, out, err = run(client,
                             "/home/hzeng/envs/MASKCO_env/bin/python -B -m py_compile "
                             + METHODS + "/mvmoe_ab.py", timeout=120)
        print("py_compile mvmoe_ab exit=%d %s" % (code, err.strip()[-200:]))
        t1, box1 = exec_bg(client, CMD1, 2700)
        t2, box2 = exec_bg(client, CMD2, 2700)
        t1.join()
        t2.join()
        print("======== RRNCO VERIFY (exit=%s) ========" % box1["code"])
        print(box1["out"])
        if box1["err"].strip():
            print("[stderr]\n" + box1["err"][-4000:])
        print("======== MVMOE AB (exit=%s) ========" % box2["code"])
        print(box2["out"])
        if box2["err"].strip():
            print("[stderr]\n" + box2["err"][-4000:])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
