"""Read-only import location check on the frozen server."""

from __future__ import annotations

import datetime as dt
import json
import shlex
import sys
import time
import traceback
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REMOTE_ROOT = "/home/hzeng/project/MASKCO-Main"
REMOTE_PYTHON = "/home/hzeng/envs/MASKCO_env/bin/python"
REMOTE_CODE = '''import json, os, sys
from pathlib import Path
root = Path("/home/hzeng/project/MASKCO-Main")
ext = root / "C-VRP_Cold-chainVehicleRoutingProblem"
src = ext / "scripts/static_profit"
module = src / "experiment_scope.py"
result = {"cwd": os.getcwd(), "interpreter": sys.executable,
          "project_dir": root.is_dir(), "extension_dir": ext.is_dir(),
          "static_profit_dir": src.is_dir(), "experiment_scope_file": module.is_file(),
          "attempt04_qualifier": (root / "research/paper_preparation_20261023/bottleneck_plan/economic_route_pricing_attempt04_20261105/qualify_remote.py").is_file()}
sys.path.insert(0, str(src))
try:
    from experiment_scope import Scope
    result["experiment_scope_import"] = "PASS"
    result["module_location"] = sys.modules["experiment_scope"].__file__
except Exception as exc:
    result["experiment_scope_import"] = type(exc).__name__
    result["import_message"] = str(exc)
print(json.dumps(result, ensure_ascii=False))'''


def main() -> int:
    import paramiko

    started = time.perf_counter()
    report = {"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "status": "FAILED", "phase": "configuration", "interpreter": sys.executable,
              "remote_python": REMOTE_PYTHON, "connect_attempts": 0,
              "command_attempts": 0, "remote_exit_code": None, "remote": None,
              "exception": None}
    client = None
    try:
        config = json.loads((ROOT / ".vscode/sftp.json").read_text(encoding="utf-8-sig"))
        client = paramiko.SSHClient()
        client.load_system_host_keys()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        report["phase"] = "connect"
        report["connect_attempts"] = 1
        client.connect(config["host"], port=config.get("port", 22),
                       username=config["username"], password=config.get("password"),
                       timeout=15, banner_timeout=20, auth_timeout=20,
                       look_for_keys=False, allow_agent=False)
        command = f"cd {shlex.quote(REMOTE_ROOT)} && {shlex.quote(REMOTE_PYTHON)} -B -X utf8 -c {shlex.quote(REMOTE_CODE)}"
        report["phase"] = "remote_import_location"
        report["command_attempts"] = 1
        _, stdout, stderr = client.exec_command(command, timeout=30)
        stdout.channel.settimeout(30)
        report["remote_exit_code"] = stdout.channel.recv_exit_status()
        output = stdout.read().decode("utf-8", "replace").strip()
        if report["remote_exit_code"]:
            raise RuntimeError(stderr.read().decode("utf-8", "replace")[-1500:])
        report["remote"] = json.loads(output)
        report["status"] = "PASS"
        report["phase"] = "complete"
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc),
                               "traceback": traceback.format_exc()}
    finally:
        if client is not None:
            client.close()
        report["elapsed_s"] = time.perf_counter() - started
        report["closed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        (HERE / "remote_import_probe.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: report[k] for k in ("status", "phase", "remote_exit_code", "remote", "exception", "elapsed_s")}, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
