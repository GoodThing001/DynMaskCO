"""No-data interface acceptance for fragment relocation (FRAGMENT_RELOC_20261112).

These tests exercise only the pure move/DP/proposal logic and the budgeted
acceptance loop against a stubbed strict-evaluator interface. They never load
weights, evaluate a real route, connect to the experiment server, or run a
search. Run with::

    D:\\AA_Py\\A_Anaconda\\python.exe -B -X utf8 check_local.py
"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import unittest

import fragment_reloc as fr


class Task:
    """Stubbed strict-evaluator interface with a whitelist of feasible routes."""
    ins = {"distance": [[abs(i - j) for i in range(11)] for j in range(11)]}

    def __init__(self, values, feasible):
        self.values = values
        self.feasible = feasible
        self.audit_calls = 0
        self.strict_calls = 0
        self.clock = 56.0

    def route(self, route):
        self.strict_calls += 1
        r = tuple(route)
        return SimpleNamespace(feasible=(r in self.feasible),
                               net_benefit=self.values.get(r, -1e9))

    def evaluate(self, routes, *, audit):
        self.audit_calls += 1
        assert audit
        rows = [self.route(r) for r in routes]
        assert all(r.feasible for r in rows)
        return {"independently_audited": True,
                "net_benefit_U": sum(r.net_benefit for r in rows)}

    def now(self):
        return self.clock


class FragmentChecks(unittest.TestCase):
    def test_segments_contiguous_bounded(self):
        rows = list(fr.segments((1, 2, 3, 4), 3, whole_only=False))
        self.assertEqual(len(rows), 9)  # size3:2 + size2:3 + size1:4
        # First emitted are size-3 fragments, residuals are the spliced remainders.
        self.assertEqual(rows[0], ((4,), (1, 2, 3)))
        self.assertEqual(rows[1], ((1,), (2, 3, 4)))
        # A size-2 fragment leaves a two-customer residual in order.
        self.assertIn((((1, 4), (2, 3))), rows)
        self.assertIn((((3, 4), (1, 2))), rows)

    def test_segments_whole_only_excludes_long_route(self):
        self.assertEqual(list(fr.segments((1, 2, 3, 4), 3, whole_only=True)), [])
        self.assertEqual(list(fr.segments((1, 2, 3), 3, whole_only=True)), [((), (1, 2, 3))])

    def test_interleavings_complete_and_order_preserving(self):
        rows = list(fr.interleavings((4, 5), (1, 2)))
        self.assertEqual(len(set(rows)), 6)
        for row in rows:
            self.assertEqual(tuple(x for x in row if x >= 4), (4, 5))
            self.assertEqual(tuple(x for x in row if x <= 2), (1, 2))

    def test_cover_joint_partition(self):
        # Receiver A covers masks {1} with gain 3 and {2} with gain 4; receiver B
        # covers the full mask {1,2} with gain 5. Joint DP must pick the better
        # combination and never let two receivers share a customer.
        table_a = {0: (0.0, (9,)), 1: (3.0, (9, 1)), 2: (4.0, (9, 2))}
        table_b = {0: (0.0, (8,)), 3: (5.0, (8, 1, 2))}
        full = 3
        gain, picked = fr.cover([(0, table_a), (1, table_b)], full, joint=True)
        self.assertEqual(gain, 5.0)
        self.assertEqual(picked, ((1, (8, 1, 2)),))
        # The single-receiver restriction is not exercised by the production arm.

    def test_build_proposal_retains_residual(self):
        routes = ((1, 2, 3), (4, 5))
        proposal = fr.build_proposal(routes, 0, (1,), [(1, (4, 5, 2, 3))])
        self.assertEqual(proposal, ((1,), (4, 5, 2, 3)))

    def test_relocate_fragment_residual_retained(self):
        # A size-1 fragment (1) leaves residual (2) and lands in the receiver.
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        feasible = set(values)
        task = Task(values, feasible)
        result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                             counts=Counter(), cutoff=59.9, now=task.now)
        self.assertIsNotNone(result)
        gain, residual, picked = result
        self.assertEqual(residual, (2,))
        self.assertEqual(picked, ((1, (3, 4, 1)),))
        # gain = residual - original + (receiver column - receiver old)
        self.assertAlmostEqual(gain, 90.0 - 100.0 + (50.0 - 20.0))
        proposal = fr.build_proposal(((1, 2), (3, 4)), 0, residual, picked)
        score = task.evaluate(proposal, audit=True)
        # Whole-solution value before the move = source 100 + receiver 20 = 120.
        self.assertAlmostEqual(score["net_benefit_U"], 120.0 + gain)

    def test_relocate_whole_route_elimination_matches_ablation(self):
        # A length-2 whole route is the only candidate under both modes; the
        # ablation (whole_only=True) must recover the identical result.
        values = {(1, 2): 15.0, (3, 4): 35.0, (1, 2, 3, 4): 55.0}
        feasible = set(values)
        for whole_only in (False, True):
            task = Task(values, feasible)
            result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=whole_only,
                                 counts=Counter(), cutoff=59.9, now=task.now)
            self.assertIsNotNone(result)
            gain, residual, picked = result
            self.assertEqual(residual, ())
            self.assertAlmostEqual(gain, 5.0)

    def test_request_clipping_never_passes_partial_columns(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        # Fully exhausted cell budget: the entry gate rejects before any evaluation.
        task = Task(values, set(values))
        counts = Counter(route_requests=fr.CELL_CALLS)
        self.assertIsNone(fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                                      counts=counts, cutoff=59.9, now=task.now))
        self.assertEqual(task.strict_calls, 0)

    def test_time_cutoff_never_passes_partial_columns(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values, set(values))
        task.clock = 56.0  # now() is already at the cutoff boundary
        result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                             counts=Counter(), cutoff=56.0, now=task.now)
        self.assertIsNone(result)

    def test_late_audit_never_updates_endpoint(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values, set(values))

        def late(routes, *, audit):
            task.clock = 60.001
            return Task.evaluate(task, routes, audit=audit)

        task.evaluate = late
        result = fr.polish(task, ((1, 2), (3, 4)), 120.0, neighbors=4, joint=True,
                           whole_only=False, start=55.0, deadline=60.0, now=task.now)
        self.assertEqual(result["history"], [])
        self.assertEqual(result["exit"], "LATE_AUDIT")

    def test_dispatch_gate_precedes_transport(self):
        import dispatch
        for action in ("submit-once", "observe-existing", "recover-existing"):
            with self.assertRaisesRegex(PermissionError, "PENDING_APPROVAL"):
                dispatch.run(action, "dev01")

    def test_locked_branch_triggers_only_for_eligible_business_failure(self):
        import stage_report as report

        def rows(u, depot=-1.0):
            return [{"U": u, "depot": depot} for _ in range(11)]

        def ext(alns_u):
            return {report.ALNS: rows(alns_u), report.C60: rows(30),
                    report.LABELLED: rows(12), report.DONOR: rows(6)}

        old = {g: {a: {"U": 1.0} for a in (report.LABELLED, report.C60)} for g in ("R", "RC")}
        self.assertEqual(report.decide("dev01", ext(15), old, {1, 2, 3}, True)[0], "RUN_DEV02")
        self.assertEqual(report.decide("dev01", ext(15), old, {1, 2, 3}, False)[0], "STOP_FIXED_RECIPE")
        self.assertEqual(report.decide("dev01", ext(25), old, {1, 2, 3}, True)[0], "LOCK_FOR_CONFIRMATION")
        self.assertEqual(report.decide("dev02", ext(15), old, {1, 2, 3}, True)[0], "STOP_FIXED_RECIPE")

        def rows10(u, depot=-1.0):
            return [{"U": u, "depot": depot} for _ in range(10)]

        extc = {report.ALNS: rows10(25), report.C60: rows10(30),
                report.LABELLED: rows10(12), report.DONOR: rows10(6)}
        self.assertEqual(report.decide("confirm", extc, old, {1, 2, 3}, True)[0], "CONFIRMATION_SUPPORTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
