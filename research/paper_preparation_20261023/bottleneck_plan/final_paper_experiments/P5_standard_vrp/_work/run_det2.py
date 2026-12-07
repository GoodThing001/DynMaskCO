# -*- coding: utf-8 -*-
"""重传适配器+验证脚本并并行双跑（核 30/31），输出存本地对比。"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, put, run  # noqa: E402

METHODS = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
WORK = Path(__file__).parent
ADAPTER = Path("D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/"
               "bottleneck_plan/final_paper_experiments/P5_standard_vrp/methods")

UPLOAD = [
    (ADAPTER / "mvmoe.py", METHODS + "/mvmoe.py"),
    (ADAPTER / "rrnco.py", METHODS + "/rrnco.py"),
    (WORK / "verify_mvmoe.py", METHODS + "/verify_mvmoe.py"),
    (WORK / "verify_rrnco.py", METHODS + "/verify_rrnco.py"),
]

CMD1 = ("taskset -c 30 /home/hzeng/envs/MASKCO_env/bin/python -B "
        + METHODS + "/verify_mvmoe.py")
CMD2 = ("taskset -c 31 /home/hzeng/envs/cc_compare/bin/python -B "
        + METHODS + "/verify_rrnco.py")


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
                             + METHODS + "/mvmoe.py", timeout=120)
        print("py_compile mvmoe exit=%d %s" % (code, err.strip()[-150:]))
        code, out, err = run(client,
                             "/home/hzeng/envs/cc_compare/bin/python -B -m py_compile "
                             + METHODS + "/rrnco.py", timeout=120)
        print("py_compile rrnco exit=%d %s" % (code, err.strip()[-150:]))
        t1, box1 = exec_bg(client, CMD1, 2700)
        t2, box2 = exec_bg(client, CMD2, 2700)
        t1.join()
        t2.join()
        (WORK / "det_mvmoe2.txt").write_text(box1["out"] + "\n[stderr]\n" + box1["err"],
                                             encoding="utf-8")
        (WORK / "det_rrnco2.txt").write_text(box2["out"] + "\n[stderr]\n" + box2["err"],
                                             encoding="utf-8")
        print("======== MVMOE RERUN (exit=%s) ========" % box1["code"])
        print(box1["out"])
        if box1["err"].strip():
            print("[stderr]\n" + box1["err"][-2500:])
        print("======== RRNCO RERUN (exit=%s) ========" % box2["code"])
        print(box2["out"])
        if box2["err"].strip():
            print("[stderr]\n" + box2["err"][-2500:])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
