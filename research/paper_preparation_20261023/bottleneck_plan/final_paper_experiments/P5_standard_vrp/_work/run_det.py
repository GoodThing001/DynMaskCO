# -*- coding: utf-8 -*-
"""确定性双跑：同 seed 重跑两条验证，输出保存本地供对比；清理远端探测脚本。"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_lib import connect, run  # noqa: E402

METHODS = "/home/hzeng/project/MASKCO-Main/_maskco_final_paper_p5/external01/methods"
WORK = Path(__file__).parent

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
        # 清理探测脚本（保留适配器与验证脚本）
        code, out, err = run(client, "rm -f " + METHODS + "/rrnco_probe.py "
                             + METHODS + "/mvmoe_ab.py", timeout=60)
        print("cleanup exit=%d %s" % (code, err.strip()[-200:]))
        t1, box1 = exec_bg(client, CMD1, 2700)
        t2, box2 = exec_bg(client, CMD2, 2700)
        t1.join()
        t2.join()
        (WORK / "det_mvmoe2.txt").write_text(box1["out"] + "\n[stderr]\n" + box1["err"],
                                             encoding="utf-8")
        (WORK / "det_rrnco2.txt").write_text(box2["out"] + "\n[stderr]\n" + box2["err"],
                                             encoding="utf-8")
        print("======== MVMOE RERUN (exit=%s) ========" % box1["code"])
        print(box1["out"][-1200:])
        print("======== RRNCO RERUN (exit=%s) ========" % box2["code"])
        print(box2["out"][-1200:])
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
