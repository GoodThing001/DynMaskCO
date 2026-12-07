"""Local path and progress contract for a future explicitly authorized worker."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


class PhaseFailure(RuntimeError):
    pass


class BudgetLimitExceeded(PhaseFailure):
    pass


def save_progress(path: Path, record: dict) -> None:
    """Replace one JSON snapshot atomically; writing the same snapshot is idempotent."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def launch_once(command: list[str], *, cwd: Path, progress_path: Path, timeout_s: float) -> int:
    """Run only an explicitly supplied command; preserve its exit code and paths."""
    try:
        result = subprocess.run(command, cwd=cwd, check=False, timeout=timeout_s)
        code = result.returncode
    except subprocess.TimeoutExpired:
        code = 124
    save_progress(progress_path, {"phase": "worker_exited", "exit_code": code,
                                  "cwd": str(cwd), "command": command})
    return code


def recover_once(command: list[str], *, cwd: Path, progress_path: Path, timeout_s: float) -> int:
    """Recovery is a separate explicit command and never retries the worker."""
    try:
        result = subprocess.run(command, cwd=cwd, check=False, timeout=timeout_s)
        code = result.returncode
    except subprocess.TimeoutExpired:
        code = 124
    save_progress(progress_path, {"phase": "recovery_exited", "exit_code": code,
                                  "cwd": str(cwd), "command": command})
    return code


def require_pass(result, phase: str) -> None:
    if not isinstance(result, dict) or result.get("status") != "PASS":
        raise PhaseFailure(f"{phase} did not return PASS: {result!r}")


def run_protocol(*, matrix: list[dict], progress_path: Path, qualify, integrate,
                 load, run_cell, audit_all, close_cost, decide_once,
                 usage_snapshot=lambda: None, finalize_cost=lambda: None) -> dict:
    """One worker pass; final progress is saved before transport recovery.

    A caller must provide the authorized worker functions. This module supplies
    no project data, model loading, remote connection, or command-line entry.
    """
    if Path(progress_path).exists():
        raise RuntimeError("existing batch progress must not be run again")
    state = {"status": "RUNNING", "phase": "qualification", "completed": []}
    save_progress(progress_path, state)
    try:
        require_pass(qualify(), "qualification")
        state["phase"] = "integration"
        save_progress(progress_path, state)
        require_pass(integrate(), "integration")
        state["phase"] = "load_JIT"
        save_progress(progress_path, state)
        require_pass(load(), "load and JIT")
        for cell in matrix:
            state["phase"] = "cell"
            state["current_unit"] = cell["unit_id"]
            save_progress(progress_path, state)
            result = run_cell(cell)
            if not isinstance(result, dict) or result.get("status") != "AUDITED_COMPLETE":
                raise PhaseFailure(f"cell has no audited complete result: {result!r}")
            state["completed"].append(cell["unit_id"])
            state.pop("current_unit")
            save_progress(progress_path, state)
        state["phase"] = "independent_audit"
        save_progress(progress_path, state)
        require_pass(audit_all(), "independent audit")
        state["phase"] = "cost_closure"
        save_progress(progress_path, state)
        require_pass(close_cost(), "cost closure")
        state["phase"] = "decision"
        save_progress(progress_path, state)
        decision = decide_once()
        state["decision"] = decision
        if not isinstance(decision, dict) or decision.get("status") not in ("PASS_DEVELOPMENT_RULE", "STOP_FIXED_RECIPE"):
            raise PhaseFailure(f"decision is incomplete: {decision!r}")
        state["status"] = "WORKER_COMPLETE"
    except Exception as exc:
        state["status"] = "NOT_COMPLETE"
        state["stop_reason"] = {"type": type(exc).__name__, "message": str(exc),
                                "phase": state["phase"], "unit_id": state.get("current_unit")}
        try:
            state["usage_at_stop"] = usage_snapshot()
        except Exception as snapshot_exc:
            state["usage_snapshot_failure"] = f"{type(snapshot_exc).__name__}: {snapshot_exc}"
    finally:
        try:
            state["cost_reconstruction"] = finalize_cost()
            if state["status"] == "WORKER_COMPLETE" and state["cost_reconstruction"].get("status") != "PASS":
                state["status"] = "NOT_COMPLETE"
        except Exception as cost_exc:
            state["cost_reconstruction_failure"] = {
                "type": type(cost_exc).__name__, "message": str(cost_exc)}
            state["status"] = "NOT_COMPLETE"
        try:
            state["usage_final"] = usage_snapshot()
        except Exception as snapshot_exc:
            state["usage_snapshot_failure"] = f"{type(snapshot_exc).__name__}: {snapshot_exc}"
            state["status"] = "NOT_COMPLETE"
        state["phase"] = "closed"
        save_progress(progress_path, state)
    return state
