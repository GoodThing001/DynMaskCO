"""Deploy the real dependency snapshot for one import-only remote acceptance."""

from __future__ import annotations

import datetime as dt
import json
import shlex
import time
import traceback

from dispatch import BACKEND, FILES, HERE, PYTHON, REMOTE_ROOT, ParamikoOps, posix


STAGING = REMOTE_ROOT / "research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt05_import_check_20261105"


def main() -> int:
    started = time.perf_counter()
    report = {"status": "FAILED", "phase": "connect", "remote_stage": posix(STAGING),
              "uploaded": [], "command_output": None, "exception": None,
              "started_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    ops = ParamikoOps()
    try:
        ops.connect(60)
        report["phase"] = "deploy"
        if not ops.exists(STAGING, 20):
            raise FileNotFoundError("first-round import-check directory missing")
        for name in (*FILES, "import_acceptance.py"):
            if not ops.exists(STAGING / name, 20):
                ops.put_file(HERE / name, STAGING / name, 30)
                report["uploaded"].append(name)
        report["phase"] = "import_check"
        env = " ".join(f"{k}={shlex.quote(v)}" for k, v in BACKEND.items())
        command = (
            f"core=$({shlex.quote(PYTHON)} -B -c 'import os;print(min(os.sched_getaffinity(0)))'); "
            f"cd {shlex.quote(posix(REMOTE_ROOT))} && taskset -c \"$core\" env {env} "
            f"{shlex.quote(PYTHON)} -B -X utf8 {shlex.quote(posix(STAGING / 'import_acceptance.py'))}"
        )
        report["command_output"] = json.loads(ops.run(command, 120))
        report["status"] = "PASS"
        report["phase"] = "complete"
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc),
                               "traceback": traceback.format_exc()}
    finally:
        ops.close()
        report["elapsed_s"] = time.perf_counter() - started
        report["closed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        (HERE / "import_acceptance_result_round2.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "phase": report["phase"],
                          "error": report["exception"], "elapsed_s": report["elapsed_s"]}, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
