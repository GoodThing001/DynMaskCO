"""No-data interface acceptance for FRAGMENT_RELOC autonomous execution.

Local only: exercises the move/DP/proposal logic, the H1 and H2 mechanisms, the
request protections, the branch decision, the dispatch gate, and the plan
builder. No weights, no real routes, no server, no training, no search.
"""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import fragment_reloc as fr


class Task:
    ins = {"distance": [[abs(i - j) for i in range(11)] for j in range(11)]}

    def __init__(self, values, feasible=None):
        self.values = values
        self.feasible = feasible if feasible is not None else set(values)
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
    def test_segments_and_interleavings(self):
        rows = list(fr.segments((1, 2, 3, 4), 3, whole_only=False))
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows[0], ((4,), (1, 2, 3)))
        self.assertEqual(list(fr.segments((1, 2, 3, 4), 3, whole_only=True)), [])
        self.assertEqual(list(fr.segments((1, 2, 3), 3, whole_only=True)), [((), (1, 2, 3))])
        inter = list(fr.interleavings((4, 5), (1, 2)))
        self.assertEqual(len(set(inter)), 6)
        for row in inter:
            self.assertEqual(tuple(x for x in row if x >= 4), (4, 5))

    def test_merge_sequences_preserves_each_order(self):
        rows = list(fr.merge_sequences(((1,), (2,), (3,)), 1000))
        self.assertEqual(len(rows), 6)
        self.assertIn((1, 2, 3), rows)
        self.assertIn((2, 1, 3), rows)

    def test_relocate_fragment_residual_retained(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values)
        result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                             counts=Counter(), cutoff=59.9, now=task.now)
        gain, residual, picked, length = result
        self.assertEqual(residual, (2,))
        self.assertEqual(length, 1)
        proposal = fr.build_proposal(((1, 2), (3, 4)), 0, residual, picked)
        score = task.evaluate(proposal, audit=True)
        self.assertAlmostEqual(score["net_benefit_U"], 120.0 + gain)

    def test_relocate_whole_route_matches_ablation(self):
        values = {(1, 2): 15.0, (3, 4): 35.0, (1, 2, 3, 4): 55.0}
        for whole_only in (False, True):
            task = Task(values)
            result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=whole_only,
                                 counts=Counter(), cutoff=59.9, now=task.now)
            self.assertIsNotNone(result)
            self.assertAlmostEqual(result[0], 5.0)

    def test_request_clipping_before_each_request(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values)
        counts = Counter(route_requests=fr.CELL_CALLS)
        self.assertIsNone(fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                                      counts=counts, cutoff=59.9, now=task.now))
        self.assertEqual(task.strict_calls, 0)

    def test_time_cutoff_and_late_audit(self):
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values)
        task.clock = 56.0
        self.assertIsNone(fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                                      counts=Counter(), cutoff=56.0, now=task.now))
        task = Task(values)

        def late(routes, *, audit):
            task.clock = 60.001
            return Task.evaluate(task, routes, audit=audit)

        task.evaluate = late
        result = fr.polish(task, ((1, 2), (3, 4)), 120.0, neighbors=4, whole_only=False,
                           dual=False, start=55.0, deadline=60.0, now=task.now)
        self.assertEqual(result["history"], [])
        self.assertEqual(result["exit"], "LATE_AUDIT")

    def test_dual_move_exchange(self):
        values = {(1, 2): 100.0, (3, 4): 100.0, (5, 6): 100.0,
                  (2,): 90.0, (4,): 90.0, (2, 3): 150.0, (4, 1): 150.0}
        task = Task(values)
        result = fr.dual_move(task, ((1, 2), (3, 4), (5, 6)), 0, 1, (2,),
                              counts=Counter(), cutoff=59.9, now=task.now)
        self.assertIsNotNone(result)
        gain, r1, r2, picked, l1, l2 = result
        self.assertEqual((r1, r2, l1, l2), ((2,), (4,), 1, 1))
        self.assertAlmostEqual(gain, 100.0)
        proposal = fr.build_dual_proposal(((1, 2), (3, 4), (5, 6)), 0, 1, r1, r2, picked)
        score = task.evaluate(proposal, audit=True)
        self.assertAlmostEqual(score["net_benefit_U"], 300.0 + gain)

    def test_dual_move_guards(self):
        task = Task({})
        self.assertIsNone(fr.dual_move(task, ((1,), (2,)), 0, 0, (), counts=Counter(),
                                       cutoff=59.9, now=task.now))
        # No feasible cover (empty whitelist) -> None
        self.assertIsNone(fr.dual_move(task, ((1, 2), (3, 4)), 0, 1, (), counts=Counter(),
                                       cutoff=59.9, now=task.now))

    def test_dual_combined_cap_admits_two_full_fragments(self):
        # dev02 defect: H2_MAX_COMBINED=4 silently rejected every 3+3 pair, so
        # on long routes the dual move spent its 2 source evaluations and then
        # hit ``continue`` on the cap for all pairs (6 requests total per cell).
        # The cap must admit two full-length fragments, and a 3+3 pair must
        # reach the residual/interleaving tables instead of being skipped.
        self.assertGreaterEqual(fr.H2_MAX_COMBINED, 2 * fr.MAX_FRAGMENT)
        task = Task({(1, 2, 3): 100.0, (4, 5, 6): 100.0, (7, 8, 9): 100.0})
        counts = Counter()
        fr.dual_move(task, ((1, 2, 3), (4, 5, 6), (7, 8, 9)), 0, 1, (),
                     counts=counts, cutoff=59.9, now=task.now)
        self.assertGreater(task.strict_calls, 2, "3+3 pair must pass the combined cap")

    def test_branch_decision(self):
        import stage_report as report

        def rows(u, depot=-1.0):
            return [dict.fromkeys(report.METRICS, 0.0) | {"U": u, "depot": depot} for _ in range(11)]

        def ext(alns_u):
            return {report.ALNS: rows(alns_u), report.C: rows(30),
                    report.L: rows(12), report.ABLATION: rows(6)}

        old = {g: {a: {"U": 1.0} for a in (report.L, report.C)} for g in ("R", "RC")}
        # dev01 all pass -> LOCK_H1; any business fail -> RUN_H2
        self.assertEqual(report.decide("dev01", ext(25), old, {1, 2, 3})[0], "LOCK_H1_FOR_CONFIRM")
        self.assertEqual(report.decide("dev01", ext(15), old, {1, 2, 3})[0], "RUN_H2")
        # dev02 pass -> LOCK_H2; fail -> STOP
        self.assertEqual(report.decide("dev02", ext(25), old, {1, 2, 3})[0], "LOCK_H2_FOR_CONFIRM")
        self.assertEqual(report.decide("dev02", ext(15), old, {1, 2, 3})[0], "STOP_FIXED_RECIPE")

    def test_dispatch_gates(self):
        import dispatch
        auth = dispatch.authorization()
        self.assertEqual(auth["token"], "APPROVE_FRAGMENT_RELOC_AUTONOMOUS_20261112")
        self.assertIsNone(dispatch.admitted("dev01"))
        # Gate logic itself is exercised on synthetic summaries in
        # test_branch_gates_for_dev02_and_confirm. Here only the authorization
        # binding and dev01 admission are asserted, because the real dev01
        # delivery legitimately admits dev02 after RUN_H2.
        with self.assertRaisesRegex(ValueError, "has no closed delivery|numerical chain stopped|not admitted"):
            dispatch.admitted("confirm")

    def test_report_endpoint_and_average_helpers(self):
        import stage_report as report
        t = {"final": {"net_benefit_U": 100.0, "quality_loss_value_U": 10.0,
                       "distance_km": 20.0, "refrigeration_cost_U": 5.0, "used_vehicles": 3},
             "distance_decomposition": {"roundtrip_depot_km": 50.0, "customer_internal_km": 30.0}}
        row = report.endpoint(t)
        self.assertEqual((row["U"], row["depot"], row["internal"], row["vehicles"]),
                         (100.0, 50.0, 30.0, 3))
        rows = [dict.fromkeys(report.METRICS, 0.0) | {"U": 1.0, "depot": -2.0} for _ in range(11)]
        avg = report.average(rows)
        self.assertAlmostEqual(avg["U"], 1.0)
        self.assertAlmostEqual(avg["depot"], -2.0)
        lo, hi = report.interval([1.0, 2.0, 3.0])
        self.assertLessEqual(lo, hi)

    def test_fragment_accept_log_separation(self):
        # Regression: fragment accepts live in the merged tail history and were
        # previously looked up under tail['fragment_reloc'] (where history is
        # deliberately excluded), which silently zeroed the mechanism gate.
        import stage_report as report
        tail = {"history": [
            {"score": 1, "routes": (), "elapsed_s": 0.1, "selected": 1},  # LABELLED
            {"score": 2, "routes": (), "elapsed_s": 0.2, "fragment_length": 2,
             "retained_source": True, "changed_receivers": 2, "gain_U": 5.0, "dual": False},
            {"score": 3, "routes": (), "elapsed_s": 0.3, "fragment_length": 2,
             "retained_source": True, "changed_receivers": 1, "gain_U": 7.0, "dual": True},
        ]}
        accepts = report.fragment_accepts(tail)
        self.assertEqual(len(accepts), 2)
        self.assertTrue(accepts[0]["retained_source"] and not accepts[0]["dual"])
        self.assertTrue(accepts[1]["dual"])
        self.assertEqual(report.fragment_accepts({}), [])

    def test_randomized_audit_identity(self):
        # Randomized property test of the acceptance arithmetic that runs 355
        # times in production: whenever polish accepts, the whole-solution audit
        # value must equal the current value plus the recorded gains.
        import math
        import random
        rng = random.Random(20261112)
        accepted_total = 0
        for _ in range(120):
            n = 8
            pts = [(0.0, 0.0)] + [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(n)]
            dist = [[math.dist(pts[i], pts[j]) for j in range(n + 1)] for i in range(n + 1)]
            w = [0.0] + [rng.uniform(0, 100) for _ in range(n)]

            class Rand:
                ins = {"distance": dist}

                def route(self, route):
                    if not route:
                        return SimpleNamespace(feasible=True, net_benefit=0.0)
                    arc = dist[0][route[0]] + sum(dist[a][b] for a, b in zip(route, route[1:])) + dist[route[-1]][0]
                    return SimpleNamespace(feasible=True, net_benefit=sum(w[c] for c in route) - arc)

                def evaluate(self, routes, *, audit):
                    assert audit
                    return {"independently_audited": True,
                            "net_benefit_U": sum(self.route(r).net_benefit for r in routes)}

            custs = list(range(1, n + 1))
            rng.shuffle(custs)
            k = rng.randint(2, 3)
            cuts = sorted(rng.sample(range(1, n), k - 1))
            routes, prev = [], 0
            for cut in cuts + [n]:
                chunk = tuple(custs[prev:cut])
                if chunk:
                    routes.append(chunk)
                prev = cut
            if len(routes) < 2:
                continue
            task = Rand()
            value = sum(task.route(r).net_benefit for r in routes)
            result = fr.polish(task, tuple(routes), value, neighbors=4, whole_only=False,
                               dual=False, start=0.0, deadline=60.0, now=lambda: 0.0)
            final = result["history"][-1]["score"]["net_benefit_U"] if result["history"] else value
            self.assertAlmostEqual(final, value + sum(h["gain_U"] for h in result["history"]), places=7)
            accepted_total += len(result["history"])
        self.assertGreater(accepted_total, 0, "randomized cases should produce some accepts")

    def test_dual_table_both_two_partial_orders(self):
        # A third ("other") route absorbs BOTH fragments: the interleaving must
        # preserve F1's order and F2's order independently (two partial orders).
        values = {(1, 2): 100.0, (3, 4): 100.0, (5,): 10.0,
                  (2,): 90.0, (4,): 90.0, (5, 1, 3): 200.0}
        task = Task(values)
        result = fr.dual_move(task, ((1, 2), (3, 4), (5,)), 0, 1, (2,),
                              counts=Counter(), cutoff=59.9, now=task.now)
        self.assertIsNotNone(result)
        gain, r1, r2, picked, l1, l2 = result
        self.assertEqual((r1, r2), ((2,), (4,)))
        self.assertEqual(picked, ((2, (5, 1, 3)),))
        self.assertAlmostEqual(gain, 170.0)
        proposal = fr.build_dual_proposal(((1, 2), (3, 4), (5,)), 0, 1, r1, r2, picked)
        self.assertEqual(proposal, ((2,), (4,), (5, 1, 3)))
        score = task.evaluate(proposal, audit=True)
        self.assertAlmostEqual(score["net_benefit_U"], 210.0 + gain)

    def test_midstream_cell_exhaustion_is_graceful(self):
        # Remaining budget runs out DURING column enumeration (not at entry):
        # relocate must abort cleanly via CellExhausted, not pass partial columns.
        values = {(1, 2): 100.0, (3, 4): 20.0, (2,): 90.0, (3, 4, 1): 50.0}
        task = Task(values)
        counts = Counter(route_requests=fr.CELL_CALLS - 2)
        result = fr.relocate(task, ((1, 2), (3, 4)), 0, (1,), whole_only=False,
                             counts=counts, cutoff=59.9, now=task.now)
        self.assertIsNone(result)
        self.assertGreater(counts["cell_domain_remaining_insufficient"], 0)
        self.assertLessEqual(task.strict_calls, 2)

    def test_branch_gates_for_dev02_and_confirm(self):
        import json
        import dispatch
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        def write(root, phase, decision):
            folder = root / phase
            folder.mkdir(exist_ok=True)
            (folder / "delivery_close.json").write_text(
                json.dumps({"status": "COMPLETE", "decision": decision}))
            (folder / "summary.json").write_text(
                json.dumps({"status": "COMPLETE", "decision": decision}))

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(dispatch, "HERE", root):
                self.assertIsNone(dispatch.admitted("dev01"))
                # STOP -> dev02 not admitted
                write(root, "dev01", "STOP_FIXED_RECIPE")
                with self.assertRaisesRegex(ValueError, "not admitted"):
                    dispatch.admitted("dev02")
                # RUN_H2 -> dev02 admitted, confirm needs dev02 lock
                write(root, "dev01", "RUN_H2")
                self.assertIsNone(dispatch.admitted("dev02"))
                with self.assertRaisesRegex(ValueError, "dev02 has no closed delivery"):
                    dispatch.admitted("confirm")
                # dev02 LOCK_H2 -> confirm locked to H2
                write(root, "dev02", "LOCK_H2_FOR_CONFIRM")
                self.assertEqual(dispatch.admitted("confirm"), "H2")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(dispatch, "HERE", root):
                # dev01 LOCK_H1 -> confirm locked to H1 without dev02
                write(root, "dev01", "LOCK_H1_FOR_CONFIRM")
                self.assertEqual(dispatch.admitted("confirm"), "H1")

    def test_no_improving_completed_fragment_is_clean_exit(self):
        # The most likely production outcome (0 accepts): feasible covers exist
        # but none improves, so polish must return an empty history and the
        # NO_IMPROVING_COMPLETED_FRAGMENT reason without touching the endpoint.
        values = {(1, 2): 15.0, (3, 4): 50.0, (1, 2, 3, 4): 60.0}
        for whole_only in (True, False):
            task = Task(values)
            result = fr.polish(task, ((1, 2), (3, 4)), 65.0, neighbors=4,
                               whole_only=whole_only, dual=False,
                               start=55.0, deadline=60.0, now=task.now)
            self.assertEqual(result["history"], [])
            self.assertEqual(result["exit"], "NO_IMPROVING_COMPLETED_FRAGMENT")
            self.assertEqual(task.audit_calls, 0)

    def test_make_polish_end_to_end_mode_mapping(self):
        # Reproduces the exact production call path that failed on the worker:
        # append_tail passes arm.removeprefix('TAIL_') as `mode` into make_polish.
        import fragment_worker
        import campaign_plan as cp

        def base(task, routes, value, mode, quota, cached, *, start, deadline):
            assert mode == "LABELLED"
            return dict(history=[], late=False, gain_U=0.0, arm=mode)

        values = {(1, 2): 15.0, (3, 4): 35.0, (1, 2, 3, 4): 55.0}
        for phase in ("dev01", "dev02"):
            config = cp.fragment_config(phase)
            polish = fragment_worker.make_polish(config, base)
            for arm in ("TAIL_ABLATION", "TAIL_CANDIDATE"):
                task = Task(values)
                result = polish(task, ((1, 2), (3, 4)), 50.0,
                                arm.removeprefix("TAIL_"), None, None,
                                start=55.0, deadline=60.0)
                self.assertIsInstance(result, dict)
                self.assertIn("fragment_reloc", result)
                self.assertEqual(result["arm"], arm.removeprefix("TAIL_"))

    def test_campaign_plan_basics(self):
        import campaign_plan as cp
        self.assertEqual(cp.TOTAL, 114860)
        self.assertEqual(cp.fragment_config("dev01")["ABLATION"]["whole_only"], True)
        self.assertEqual(cp.fragment_config("dev01")["CANDIDATE"]["dual"], False)
        self.assertEqual(cp.fragment_config("dev02")["CANDIDATE"]["dual"], True)
        # confirm inherits the locked version's mechanism and matching ablation
        h1 = cp.fragment_config("confirm", locked="H1")
        self.assertTrue(h1["ABLATION"]["whole_only"])
        self.assertFalse(h1["CANDIDATE"]["dual"])
        h2 = cp.fragment_config("confirm", locked="H2")
        self.assertFalse(h2["ABLATION"]["whole_only"])
        self.assertFalse(h2["ABLATION"]["dual"])
        self.assertTrue(h2["CANDIDATE"]["dual"])
        self.assertEqual(cp.bounds("dev01")["cells"], 355)
        cases, _ = cp.cases_for("dev01")
        cells = cp.matrix("dev01", cases)
        self.assertEqual(len(cells), 355)
        self.assertEqual(sorted({c["arm"] for c in cells}), sorted(cp.ARMS))

    def test_fragment_config_keys_match_tail_mode_strings(self):
        # Regression: append_tail passes arm.removeprefix('TAIL_') as the mode,
        # so config keys must be 'ABLATION' / 'CANDIDATE' (not 'TAIL_ABLATION').
        import campaign_plan as cp
        import fragment_worker
        for arm in fragment_worker.ARMS:
            if arm.startswith("TAIL_") and arm != "TAIL_LABELLED":
                mode = arm.removeprefix("TAIL_")
                for phase in ("dev01", "dev02"):
                    self.assertIn(mode, cp.fragment_config(phase), (phase, arm))


if __name__ == "__main__":
    unittest.main(verbosity=2)
