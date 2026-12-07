"""Artificial interface acceptance for the authorized v2 worker."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from control import BudgetLimitExceeded, launch_once, recover_once, save_progress
from entry import HERE, ROOT, execute, output_paths
from master import RouteMaster, SolveResult, accept_before_deadline, AuditMismatch
from pricing import RouteColumn, price_round, reduced_cost
from real_worker import Budget


class InterfaceAcceptance(unittest.TestCase):
    def test_four_phase_single_event_and_limits(self):
        budget = Budget()
        budget.route()
        self.assertEqual((budget.total["setup_strict"], budget.total["core_strict"],
                          budget.total["route_requests"]), (1, 1, 1))
        row = {"unit_id": "artificial", "arm": "G"}
        budget.begin_cell(row)
        budget.route()
        budget.phase = "closing"
        budget.route()
        budget.phase = "post"
        budget.route()
        self.assertEqual({k: budget.total[k] for k in
                          ("setup_strict", "core_strict", "closing_strict", "post_strict", "route_requests")},
                         {"setup_strict": 1, "core_strict": 2, "closing_strict": 1,
                          "post_strict": 2, "route_requests": 4})
        self.assertEqual(budget.cell_counts["route_requests"], 3)
        self.assertEqual(budget.cell_counts["core_strict"], 1)
        budget.cell_counts["closing_strict"] = 100
        budget.phase = "closing"
        with self.assertRaises(BudgetLimitExceeded):
            budget.route()
        self.assertEqual(budget.cell_counts["closing_strict"], 101)
        self.assertEqual(budget.total["route_requests"], 5)
        global_budget = Budget()
        global_budget.total["core_strict"] = 4484100000
        with self.assertRaises(BudgetLimitExceeded):
            global_budget.route()
        self.assertEqual(global_budget.total["core_strict"], 4484100001)

    def test_lp_dual_and_deadline_audit(self):
        original = [RouteColumn((1,), 4, 0, 0), RouteColumn((2,), 5, 0, 0),
                    RouteColumn((3,), 6, 0, 0)]
        master = RouteMaster((1, 2, 3), original)
        master.add(RouteColumn((1, 2), 1, 0, 0))
        status, dual = master.lp_dual(2)
        self.assertEqual(status, "OPTIMAL")
        self.assertAlmostEqual(master.last_lp["objective_U"], 7)
        self.assertLess(reduced_cost(RouteColumn((1, 2), 0, 0, 0), dual), 0)
        candidate = SolveResult("INTEGER_CANDIDATE", ((1, 2), (3,)), 7, 1)
        with self.assertRaises(AuditMismatch):
            accept_before_deadline(master, candidate, lambda _: 7,
                                   lambda _: 8, time.perf_counter()+2)

    def test_pricing_proxy_uses_closed_distance_units(self):
        requested = []
        def exact(route):
            requested.append(route)
            return RouteColumn(route, 0, 1, 0)
        travel = {(1, 2): 2, (2, 1): 3, (1, 3): 4, (3, 1): 5,
                  (2, 3): 6, (3, 2): 7}
        depot = {1: (10, 10), 2: (1, 1), 3: (2, 2)}
        columns, counts = price_round(customers=(1, 2, 3), existing=set(),
            dual={1: 0, 2: 5, 3: 0}, travel=travel, depot_travel=depot,
            distance_U_per_km=2, exact_route=exact, use_dual_priority=True,
            deadline=time.perf_counter()+2, max_length=2, beam_width=1)
        self.assertEqual(requested[0], (2, 3))
        self.assertEqual(counts["exact_requests"], 1)
        self.assertEqual(counts["late_candidates"], 0)

    def test_entry_control_recovery_and_timeout(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v2t_") as tmp:
            root = Path(tmp)
            paths = output_paths(root / "batch")
            class Stub:
                def __init__(self): self.cells = []
                def qualify(self, p): return {"status": "PASS"}
                def integrate(self, p): return {"status": "PASS"}
                def load(self, p): return {"status": "PASS"}
                def run_cell(self, c, p):
                    self.cells.append(c["unit_id"])
                    raise BudgetLimitExceeded("artificial unit cap")
                def audit_all(self, p): return {"status": "PASS"}
                def close_cost(self, p): return {"status": "PASS"}
                def decide_once(self, p): return {"status": "NOT_COMPLETE"}
                def recover(self, p): return 7
                def usage_snapshot(self): return {"route_requests": 3}
            stub = Stub()
            result = execute([{"unit_id": "u1"}, {"unit_id": "u2"}], paths, stub)
            self.assertEqual(result["status"], "NOT_COMPLETE")
            self.assertEqual(result["stop_reason"]["type"], "BudgetLimitExceeded")
            self.assertEqual(result["usage_at_stop"]["route_requests"], 3)
            self.assertEqual(result["recovery_exit_code"], 7)
            self.assertEqual(stub.cells, ["u1"])
            self.assertEqual(json.loads(paths["progress"].read_text(encoding="utf-8"))["status"], "NOT_COMPLETE")
            save_progress(root / "repeat.json", {"value": 1})
            save_progress(root / "repeat.json", {"value": 2})
            self.assertEqual(json.loads((root / "repeat.json").read_text(encoding="utf-8")), {"value": 2})
            code = launch_once([sys.executable, "-B", "-c", "import time; time.sleep(2)"],
                               cwd=root, progress_path=root / "timeout.json", timeout_s=.05)
            self.assertEqual(code, 124)
            code = recover_once([sys.executable, "-B", "-c", "raise SystemExit(7)"],
                                cwd=root, progress_path=root / "recovery.json", timeout_s=2)
            self.assertEqual(code, 7)
            self.assertEqual(json.loads((root / "recovery.json").read_text(encoding="utf-8"))["exit_code"], 7)
            self.assertTrue(ROOT.is_absolute())

    def test_decision_incomplete_remains_incomplete(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v2t_") as tmp:
            paths = output_paths(Path(tmp) / "batch")
            class Stub:
                def qualify(self, p): return {"status": "PASS"}
                integrate = load = audit_all = close_cost = qualify
                def run_cell(self, c, p): return {"status": "AUDITED_COMPLETE"}
                def decide_once(self, p): return {"status": "NOT_COMPLETE"}
                def recover(self, p): return 0
                def usage_snapshot(self): return {}
            result = execute([{"unit_id": "u1"}], paths, Stub())
            self.assertEqual(result["status"], "NOT_COMPLETE")
            self.assertEqual(result["stop_reason"]["phase"], "decision")


if __name__ == "__main__":
    unittest.main()
