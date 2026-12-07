"""Single SSH transport admission check for the frozen attempt03 server."""

from __future__ import annotations

import datetime as dt
import json
import sys
import time
import traceback
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REPORT = HERE / "ssh_access_report.json"
ACTIVITY_START_UTC = dt.datetime.fromisoformat("2026-11-05T09:42:50.077762+00:00")
HISTORICAL_CHARGED_S = 6897.930
TOTAL_LIMIT_S = 39600.0
ACTIVITY_LIMIT_S = 120.0


def main() -> int:
    import paramiko

    started_utc = dt.datetime.now(dt.timezone.utc)
    started = time.perf_counter()
    phase = "configuration"
    client = None
    exit_code = None
    error = None
    connect_attempts = 0
    command_attempts = 0
    status = "SSH_ACCESS_FAILED"
    communication_started = None
    communication_elapsed = None
    try:
        config = json.loads((ROOT / ".vscode" / "sftp.json").read_text(encoding="utf-8-sig"))
        client = paramiko.SSHClient()
        client.load_system_host_keys()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        phase = "connect"
        communication_started = time.perf_counter()
        connect_attempts = 1
        client.connect(
            config["host"], port=config.get("port", 22),
            username=config["username"], password=config.get("password"),
            timeout=15, banner_timeout=20, auth_timeout=20,
            look_for_keys=False, allow_agent=False,
        )
        phase = "remote_true"
        command_attempts = 1
        _, stdout, stderr = client.exec_command("true", timeout=20)
        stdout.channel.settimeout(20)
        exit_code = stdout.channel.recv_exit_status()
        if exit_code != 0:
            raise RuntimeError(f"remote true exited {exit_code}")
        status = "SSH_ACCESS_PASS"
        phase = "complete"
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc),
                 "traceback": traceback.format_exc()}
    finally:
        if communication_started is not None:
            communication_elapsed = time.perf_counter() - communication_started
        if client is not None:
            client.close()
        elapsed = time.perf_counter() - started
        closed_utc = dt.datetime.now(dt.timezone.utc)
        full_upper = max(0.0, (closed_utc - ACTIVITY_START_UTC).total_seconds())
        report = {
            "status": status,
            "phase": phase,
            "tool_approval": "APPROVED_EXECUTED",
            "interpreter": sys.executable,
            "paramiko_version": paramiko.__version__,
            "connect_attempts": connect_attempts,
            "remote_true_attempts": command_attempts,
            "remote_true_exit_code": exit_code,
            "exception": error,
            "communication_actual_s": communication_elapsed if communication_elapsed is not None else "UNKNOWN",
            "script_actual_s": elapsed,
            "preparation_actual_s": "UNKNOWN",
            "report_actual_s": "UNKNOWN",
            "activity_upper_bound_s": full_upper,
            "activity_limit_s": ACTIVITY_LIMIT_S,
            "historical_charged_s": HISTORICAL_CHARGED_S,
            "cumulative_upper_charged_s": HISTORICAL_CHARGED_S + full_upper,
            "total_limit_s": TOTAL_LIMIT_S,
            "remaining_total_s": TOTAL_LIMIT_S - HISTORICAL_CHARGED_S - full_upper,
            "activity_started_utc": ACTIVITY_START_UTC.isoformat(),
            "script_started_utc": started_utc.isoformat(),
            "closed_utc": closed_utc.isoformat(),
            "attempt03_status": "NOT_COMPLETE",
        }
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{status}; report={REPORT}; true_exit={exit_code}")
    return 0 if status == "SSH_ACCESS_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
