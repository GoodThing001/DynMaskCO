"""Artificial interface cases; no original instance or model is loaded."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from control import launch_once, recover_once, run_protocol, save_progress
from decision import ARMS, SEEDS, decide
from master import AuditMismatch, MasterSolveFailure, RouteMaster, SolveResult, accept_before_deadline
from pricing import RouteColumn, exact_cover, price_round, reduced_cost


def col(route, cost):
    return RouteColumn(tuple(route), cost, 0., 0.)


class Interfaces(unittest.TestCase):
    def setUp(self):
        self.master = RouteMaster((1, 2, 3), [col((1, 2), 7), col((3,), 4)])

    def test_cover_and_original_representation(self):
        self.assertTrue(exact_cover(self.master.fallback("BASE").routes, (1, 2, 3)))
        with self.assertRaises(ValueError):
            RouteMaster((1, 2, 3), [col((1, 2), 7), col((2, 3), 4)])
        self.assertEqual(self.master.integer(0).routes, ((1, 2), (3,)))

    def test_dual_sign_and_new_column(self):
        status, dual = self.master.lp_dual(2)
        self.assertEqual(status, "OPTIMAL")
        # A cheaper singleton pair has negative reduced cost under the restricted LP.
        self.assertLess(reduced_cost(col((1, 3), 2), dual), 0)
        self.assertTrue(self.master.add(col((1, 3), 2)))
        self.assertTrue(self.master.add(col((2,), 1)))
        self.assertFalse(self.master.add(col((2,), 1)))
        result = self.master.integer(2)
        self.assertEqual(result.status, "INTEGER_CANDIDATE")
        self.assertEqual(set(result.routes), {(1, 3), (2,)})
        self.assertEqual(result.cost_U, 3)
        accepted = accept_before_deadline(self.master, result, lambda r: 3,
                                          lambda r: 3, monotonic() + 2)
        self.assertEqual(accepted.status, "ACCEPTED")
        self.assertEqual(accepted.selected_new, 2)

    def test_pricing_no_new_column_fallback(self):
        customers = (1, 2, 3)
        travel = {(i, j): 1. for i in customers for j in customers if i != j}
        new, counts = price_round(customers=customers, existing=self.master.keys,
                                  dual={i: 0. for i in customers}, travel=travel,
                                  exact_route=lambda route: col(route, 100),
                                  use_dual_priority=True, deadline=monotonic() + 2)
        self.assertEqual(new, [])
        self.assertGreater(counts["exact_requests"], 0)
        self.assertEqual(self.master.integer(0).status, "FALLBACK_TIME_LIMIT")

    def test_failure_and_noninteger_rejected(self):
        with patch("master.milp", return_value=type("R", (), {"status": 2, "x": None})()):
            with self.assertRaises(MasterSolveFailure): self.master.integer(2)
        with patch("master.milp", return_value=type("R", (), {"status": 1, "x": [.5, .5]})()):
            self.assertEqual(self.master.integer(2).status, "FALLBACK_NO_INTEGER")
        candidate = SolveResult("INTEGER_CANDIDATE", ((1, 3), (2,)), 3, 2)
        self.assertEqual(accept_before_deadline(self.master, candidate, lambda r: 3,
                                                lambda r: 3, monotonic() - 1).status,
                         "FALLBACK_NO_TIMELY_INTEGER")
        with self.assertRaises(AuditMismatch):
            accept_before_deadline(self.master, candidate, lambda r: 3,
                                   lambda r: 4, monotonic() + 2)

    def test_progress_and_process_path_exit(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            cwd = Path(raw)
            progress = cwd / "out" / "progress.json"
            save_progress(progress, {"step": 1})
            save_progress(progress, {"step": 1})
            self.assertEqual(json.loads(progress.read_text())["step"], 1)
            self.assertFalse(progress.with_name(progress.name + ".tmp").exists())
            command = [sys.executable, "-c", "import sys; sys.exit(7)"]
            self.assertEqual(launch_once(command, cwd=cwd, progress_path=progress), 7)
            saved = json.loads(progress.read_text())
            self.assertEqual((saved["cwd"], saved["exit_code"]), (str(cwd), 7))
            self.assertEqual(recover_once([sys.executable, "-c", "import sys; sys.exit(3)"],
                                          cwd=cwd, progress_path=progress), 3)
            self.assertEqual(json.loads(progress.read_text())["phase"], "recovery_exited")

    def test_complete_only_one_decision(self):
        cases = {f"r{i}": "R" for i in range(23)} | {f"rc{i}": "RC" for i in range(15)}
        rows = [dict(case=case, seed=seed, arm=arm,
                     net_benefit_U={"B60": 100, "G": 130, "P": 110,
                                    "Z": 115, "ALNS60": 100}[arm])
                for case in cases for seed in SEEDS for arm in ARMS]
        self.assertEqual(decide(rows[:-1], cases)["status"], "NOT_COMPLETE")
        self.assertEqual(decide(rows, cases)["status"], "PASS_DEVELOPMENT_RULE")
        rows[0]["net_benefit_U"] = 300
        self.assertEqual(decide(rows, cases)["status"], "STOP_FIXED_RECIPE")

    def test_continuous_stop_and_recovery(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            calls = []
            path = Path(raw) / "batch.json"
            def cell(row):
                calls.append(row["unit_id"])
                return {"status": "AUDITED_COMPLETE" if row["unit_id"] == "one" else "FAILED"}
            state = run_protocol(matrix=[{"unit_id": "one"}, {"unit_id": "two"},
                                         {"unit_id": "three"}], progress_path=path,
                                 qualify=lambda: (calls.append("qualify"), {"status":"PASS"})[1],
                                 integrate=lambda: (calls.append("integrate"), {"status":"PASS"})[1],
                                 load=lambda: (calls.append("load"), {"status":"PASS"})[1],
                                 run_cell=cell, audit_all=lambda: calls.append("audit"),
                                 close_cost=lambda: calls.append("close"),
                                 decide_once=lambda: calls.append("decide"),
                                 recover=lambda: (calls.append("recover"), 0)[1])
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["completed"], ["one"])
            self.assertEqual(calls, ["qualify", "integrate", "load", "one", "two", "recover"])
            with self.assertRaises(RuntimeError):
                run_protocol(matrix=[], progress_path=path, qualify=lambda: None,
                             integrate=lambda: None, load=lambda: None, run_cell=cell, audit_all=lambda: None,
                             close_cost=lambda: None, decide_once=lambda: None,
                             recover=lambda: None)


if __name__ == "__main__":
    unittest.main()
