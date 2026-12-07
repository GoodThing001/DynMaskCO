"""Interface tests using artificial routes, plus read-only stage manifest checks."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import campaign_plan as plan
import depot_cover as cover
import dispatch
import stage_report as report


class Task:
    routes = ((1, 2), (3, 4, 5, 6), (7, 8, 9, 10))
    ins = {"distance": [[abs(i-j) for i in range(11)] for j in range(11)]}

    def __init__(self):
        self.audit_calls = 0
        self.strict_calls = 0
        self.clock = 56.0

    def route(self, route):
        self.strict_calls += 1
        r = set(route)
        feasible = (r == {1, 2} or
                    {3, 4, 5, 6} <= r <= {1, 3, 4, 5, 6} or
                    {7, 8, 9, 10} <= r <= {2, 7, 8, 9, 10})
        return SimpleNamespace(feasible=feasible, net_benefit=len(r)*10-5)

    def evaluate(self, routes, *, audit):
        self.audit_calls += 1
        assert audit and sorted(c for r in routes for c in r) == list(range(1, 11))
        rows = [self.route(r) for r in routes]
        assert all(r.feasible for r in rows)
        return {"independently_audited": True, "net_benefit_U": sum(r.net_benefit for r in rows)}

    def now(self):
        return self.clock


class LocalChecks(unittest.TestCase):
    def test_interleaving_is_complete_and_order_preserving(self):
        rows = list(cover.interleavings((4, 5), (1, 2)))
        self.assertEqual(len(set(rows)), 6)
        for row in rows:
            self.assertEqual(tuple(x for x in row if x >= 4), (4, 5))
            self.assertEqual(tuple(x for x in row if x <= 2), (1, 2))

    def test_direct_ablation_uses_the_same_column_budget(self):
        task = Task()
        results = []
        for joint in (False, True):
            counts = Counter()
            result = cover.donor_move(task, task.routes, 0, (1, 2), joint=joint,
                                      counts=counts, cutoff=59.9, now=task.now)
            results.append((result, counts["route_requests"]))
        self.assertIsNone(results[0][0])
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(results[1][0][0], 5)

    def test_cover_preserves_feasibility_and_audits(self):
        task = Task()
        result = cover.polish(task, task.routes, 85, neighbors=4, joint=True,
                              start=55., deadline=60., now=task.now)
        row, = result["history"]
        self.assertEqual((row["gain_U"], row["changed_receivers"], row["removed_route_size"]), (5, 2, 2))
        self.assertEqual(task.audit_calls, 1)

    def test_donor_clipping_never_passes_partial_columns(self):
        task = Task()
        counts = Counter(route_requests=cover.CELL_CALLS - 1)
        self.assertIsNone(cover.donor_move(task, task.routes, 0, (1, 2), joint=True, counts=counts,
                                           cutoff=59.9, now=task.now))
        self.assertEqual(task.strict_calls, 0)
        counts = Counter()
        self.assertIsNone(cover.donor_move(task, task.routes, 0, (1, 2), joint=True, counts=counts,
                                           cutoff=56., now=task.now))
        self.assertEqual(counts["donor_time_cut"], 1)

    def test_late_audit_never_updates_endpoint(self):
        task = Task()
        evaluate = task.evaluate

        def late(routes, *, audit):
            task.clock = 60.001
            return evaluate(routes, audit=audit)

        task.evaluate = late
        result = cover.polish(task, task.routes, 85, neighbors=4, joint=True,
                              start=55., deadline=60., now=task.now)
        self.assertEqual(result["history"], [])
        self.assertEqual(result["exit"], "LATE_AUDIT")

    def test_complete_plan_and_scope_bindings(self):
        draft = plan.read(plan.HERE/"budget_request.json")
        for phase in plan.PHASES:
            with TemporaryDirectory(dir=plan.HERE) as scratch:
                staged = Path(scratch)
                (staged/"originals").mkdir()
                manifest = plan.stage_plan(phase, 8 if phase == "dev02" else 4, staged)
                scope = plan.read(staged/"scope.json")
                cases = {c["case"] for c in scope["allowed"]}
                self.assertEqual(len(manifest["cells"]), plan.bounds(phase)["cells"])
                self.assertEqual(set(manifest["limits"]), set(draft["stages"][phase]["pools"])-{"native_prefixes"})
                self.assertTrue(all(v == draft["stages"][phase]["pools"][k]
                                    for k, v in manifest["limits"].items()))
                self.assertEqual(len(cases), 11 if phase == "confirm" else 49)
                self.assertEqual(manifest["worker_entry"].rsplit("/", 1)[-1], "cover_worker.py")
                self.assertEqual(len(scope["artifacts"]), 1)
                with (plan.HERE/f"matrix_{phase}.csv").open(encoding="utf-8") as stream:
                    import csv
                    expected_ids = [r["id"] for r in csv.DictReader(stream)]
                self.assertEqual([c["id"] for c in manifest["cells"]], expected_ids)

    def test_actual_append_uses_only_its_own_source_and_clock(self):
        import sys
        from unittest.mock import patch
        sys.path.insert(0, str(plan.OLD))
        try:
            import cover_worker
            import pilot_worker
        finally:
            sys.path.remove(str(plan.OLD))
        task = Task()
        clock = SimpleNamespace(start=0., utc=pilot_worker.dt.datetime.now(pilot_worker.dt.timezone.utc),
                                events=[dict(elapsed_s=52., iteration=1, routes=task.routes,
                                             score=dict(net_benefit_U=85, independently_audited=True))],
                                task=task, rejected_late=0)

        def base(*args, **kwargs):
            self.assertEqual(args[3], "LABELLED")
            self.assertEqual(kwargs, {"start": 55., "deadline": 60.})
            return dict(history=[], late=False, gain_U=0.)

        simulate = cover.polish
        with patch.object(cover, "polish", side_effect=lambda *a, **kw: simulate(*a, **kw, now=task.now)):
            tail = pilot_worker.append_tail(clock, None, None, "DEPOT_COVER",
                                           polish=cover_worker.make_polish(4, base), now=task.now)
        self.assertEqual(clock.events[-1]["elapsed_s"], 56.)
        self.assertEqual(clock.events[-1]["score"]["net_benefit_U"], 90)
        self.assertEqual(tail["depot_cover"]["counts"]["multi_receiver_accepts"], 1)

    def test_locked_branch_triggers_only_for_eligible_business_failure(self):
        def rows(u):
            return [dict.fromkeys(report.METRICS, 0) | {"U": u, "depot": -1} for _ in range(11)]

        ext = {report.ALNS: rows(15), report.C: rows(30), report.L: rows(12), report.SINGLE: rows(6)}
        old = {g: {a: {"U": 1} for a in (report.L, report.C)} for g in ("R", "RC")}
        self.assertEqual(report.decide("dev01", ext, old, {1, 2, 3}, 11)[0], "RUN_DEV02")
        self.assertEqual(report.decide("dev01", ext, old, {1, 2, 3}, 10)[0], "STOP_FIXED_RECIPE")
        self.assertEqual(report.decide("dev02", ext, old, {1, 2, 3}, 11)[0], "STOP_FIXED_RECIPE")
        ext[report.ALNS] = rows(25)
        self.assertEqual(report.decide("dev01", ext, old, {1, 2, 3}, 11)[0], "LOCK_FOR_CONFIRMATION")

    def test_dispatch_gate_precedes_any_transport(self):
        for action in ("submit-once", "observe-existing", "recover-existing"):
            with self.assertRaisesRegex(PermissionError, "PENDING_APPROVAL"):
                dispatch.run(action, "dev01")


if __name__ == "__main__":
    unittest.main(verbosity=2)
