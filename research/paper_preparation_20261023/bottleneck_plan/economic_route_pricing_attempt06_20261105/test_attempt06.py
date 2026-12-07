"""No-data checks for the shared checkpoint and failed-load ledger."""

from __future__ import annotations

import hashlib
import json
import tempfile
import time
from pathlib import Path

import dispatch
import qualify_remote
import real_worker
from checkpoint_source import resolve_checkpoint


HERE = Path(__file__).resolve().parent


def main() -> None:
    assert qualify_remote.resolve_checkpoint is resolve_checkpoint
    assert real_worker.resolve_checkpoint is resolve_checkpoint
    assert "checkpoint_source.py" in dispatch.FILES
    assert dispatch.AUTHORIZATION == "AUTHORIZED_ECONOMIC_ROUTE_PRICING_ATTEMPT06_ONCE"
    assert dispatch.REMOTE_OUT.name == dispatch.LOCAL_OUT.name == "attempt06"
    with tempfile.TemporaryDirectory(prefix="t06_", dir=HERE) as temporary:
        root = Path(temporary)
        checkpoint = root / "checkpoint"
        checkpoint.mkdir()
        metadata = b'{"metadata":{"training_tasks":[]}}'
        (checkpoint / "checkpoint.json").write_bytes(metadata)
        (checkpoint / "weights.npz").write_bytes(b"artificial interface file")
        reference = {"id": "f0_r0", "train_seed": 2000, "steps": 1440,
                     "remote_directory": str(checkpoint),
                     "metadata_sha256": hashlib.sha256(metadata).hexdigest(),
                     "files": {"weights.npz": "artificial identity"}}
        plan = {"checkpoint_reference": reference,
                "checkpoint_directory": str(checkpoint),
                "checkpoint_metadata_sha256": reference["metadata_sha256"]}
        assert resolve_checkpoint(plan) is reference
        (checkpoint / "weights.npz").unlink()
        try:
            resolve_checkpoint(plan)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("missing weight file passed qualification")
        approved = dispatch.plan_for([], reference, dispatch.REMOTE_OUT / "scope.json",
                                     0, 500, 500, 400)
        assert approved["checkpoint_reference"] == reference
        assert approved["historical_debit_s"] == 8540.1606532
        assert approved["limits_s"]["qualification"] == 681.5952048
        bindings = real_worker.RealBindings({}, [])
        bindings.deadline = time.perf_counter() + 10
        paths = {"cost": root / "cost", "audits": root / "audits"}

        def failed_load(_):
            bindings.budget.route()
            bindings.budget.forward()
            raise RuntimeError("artificial load failure")

        bindings._load_body = failed_load
        try:
            bindings.load(paths)
        except RuntimeError as exc:
            assert str(exc) == "artificial load failure"
        else:
            raise AssertionError("load failure was swallowed")
        failure = json.loads((paths["cost"] / "load_JIT.failure.json").read_text(encoding="utf-8"))
        assert failure["status"] == "NOT_COMPLETE"
        assert failure["exception"] == "artificial load failure"
        assert failure["usage_delta"]["route_requests"] == 1
        assert failure["usage_delta"]["setup_strict"] == 1
        assert failure["usage_delta"]["setup_forward"] == 1
        assert failure["usage_delta"]["cache_hit"] == 0
        bindings.oracle_observed["setup_strict"] = 1
        record = bindings.finalize_cost(paths)
        assert record["status"] == "PARTIAL_RECONCILED"
        assert record["meter_reconciliation"] == "PASS"
        assert record["complete_units"] == 0
    print("PASS shared checkpoint resolver, budget transfer, failed-load counters, partial ledger")


if __name__ == "__main__":
    main()
