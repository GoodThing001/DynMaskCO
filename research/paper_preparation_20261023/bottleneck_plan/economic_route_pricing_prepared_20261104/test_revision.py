"""Focused artificial regressions for failure and entry/recovery contracts."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from time import monotonic

from control import BudgetLimitExceeded, recover_once
from entry import execute, main, output_paths
from master import AuditMismatch, RouteMaster, SolveResult, accept_before_deadline
from pricing import RouteColumn


class StandIn:
    def __init__(self, decision="STOP_FIXED_RECIPE", failure=None, recovery=0):
        self.decision, self.failure, self.recovery = decision, failure, recovery
        self.calls = []
        self.usage = {"core_strict": 7, "independent": 2}

    def qualify(self, paths): self.calls.append("qualify"); return {"status": "PASS"}
    def integrate(self, paths): self.calls.append("integrate"); return {"status": "PASS"}
    def load(self, paths): self.calls.append("load"); return {"status": "PASS"}
    def run_cell(self, row, paths):
        self.calls.append(row["unit_id"])
        if row["unit_id"] == "first" and self.failure:
            raise self.failure
        return {"status": "AUDITED_COMPLETE"}
    def audit_all(self, paths): self.calls.append("audit"); return {"status": "PASS"}
    def close_cost(self, paths): self.calls.append("cost"); return {"status": "PASS"}
    def decide_once(self, paths): self.calls.append("decision"); return {"status": self.decision}
    def recover(self, paths):
        self.calls.append("recover")
        return recover_once([sys.executable, "-B", "-c", f"import sys; sys.exit({self.recovery})"],
                            cwd=paths["root"], progress_path=paths["recovery"] / "exit.json")
    def usage_snapshot(self): return dict(self.usage)


class Revision(unittest.TestCase):
    def test_budget_exception_and_original_failure_survive_recovery(self):
        base = RouteMaster((1, 2), [RouteColumn((1,), 5, 0, 0), RouteColumn((2,), 5, 0, 0)])
        candidate = SolveResult("INTEGER_CANDIDATE", ((1, 2),), 2, 1)
        budget = BudgetLimitExceeded("independent route cap at 8; spent 7")
        with self.assertRaises(BudgetLimitExceeded) as raised:
            accept_before_deadline(base, candidate, lambda _: 2,
                                   lambda _: (_ for _ in ()).throw(budget), monotonic()+2)
        self.assertIs(raised.exception, budget)
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            binding = StandIn(failure=budget, recovery=9)
            state = execute([{"unit_id": "first"}, {"unit_id": "next"}],
                            output_paths(Path(raw)/"out"), binding)
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["stop_reason"]["type"], "BudgetLimitExceeded")
            self.assertIn("spent 7", state["stop_reason"]["message"])
            self.assertEqual(state["usage_at_stop"], binding.usage)
            self.assertEqual(state["recovery_exit_code"], 9)
            self.assertIn("exit code 9", state["recovery_failure"]["message"])
            self.assertNotIn("next", binding.calls)

    def test_audit_mismatch_is_engineering_failure(self):
        base = RouteMaster((1, 2), [RouteColumn((1,), 5, 0, 0), RouteColumn((2,), 5, 0, 0)])
        candidate = SolveResult("INTEGER_CANDIDATE", ((1, 2),), 2, 1)
        with self.assertRaises(AuditMismatch):
            accept_before_deadline(base, candidate, lambda _: 2,
                                   lambda _: 3, monotonic()+2)
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            binding = StandIn(failure=AuditMismatch("cost mismatch"))
            state = execute([{"unit_id": "first"}, {"unit_id": "next"}],
                            output_paths(Path(raw)/"out"), binding)
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["stop_reason"]["type"], "AuditMismatch")
            self.assertNotIn("next", binding.calls)

    def test_decision_and_recovery_contracts(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            binding = StandIn(decision="NOT_COMPLETE")
            state = execute([{"unit_id": "first"}], output_paths(Path(raw)/"a"), binding)
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["decision"]["status"], "NOT_COMPLETE")
            self.assertEqual(state["recovery_exit_code"], 0)
            business_stop = StandIn()
            state = execute([{"unit_id": "first"}], output_paths(Path(raw)/"b"), business_stop)
            self.assertEqual((state["status"], state["decision"]["status"]),
                             ("COMPLETE", "STOP_FIXED_RECIPE"))
            bad_recovery = StandIn(recovery=7)
            state = execute([{"unit_id": "first"}], output_paths(Path(raw)/"c"), bad_recovery)
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertNotIn("stop_reason", state)
            self.assertEqual(state["recovery_exit_code"], 7)

    def test_disabled_cli_stops_before_real_import(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            plan = Path(raw)/"plan.json"
            plan.write_text(json.dumps({"enabled": False, "authorization": "NOT_AUTHORIZED"}))
            self.assertEqual(main(["--plan", str(plan), "--out", str(Path(raw)/"out")]), 2)
            self.assertNotIn("real_worker", sys.modules)


if __name__ == "__main__": unittest.main()
