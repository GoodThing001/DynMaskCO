"""One-shot artificial checks of the authorized worker bindings."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from control import BudgetLimitExceeded, PhaseFailure, save_progress
from entry import output_paths
from real_worker import Budget, RealBindings, STAGE_ENDS, compiled_snapshot


class Integration(unittest.TestCase):
    def test_compiled_snapshot_and_stage_identity(self):
        model = object()
        class Predictor:
            def __init__(self, source):
                self.source, self.state = source, object()
        result = compiled_snapshot(model, Predictor)
        self.assertIs(result.source, model)
        self.assertTrue(result.state is not None)
        self.assertEqual(STAGE_ENDS, (46.5, 49.0, 50.5, 53.0, 58.0, 60.0))

    def test_phase_counters_and_limit(self):
        meter = Budget()
        meter.route(2); meter.add("cache_miss"); meter.add("cache_hit")
        meter.forward(); meter.independent_route(1)
        self.assertEqual(meter.total["setup_strict"], 2)
        self.assertEqual(meter.total["setup_forward"], 1)
        meter.begin_cell({"arm": "B60", "unit_id": "artificial"})
        meter.route(); meter.add("cache_hit"); meter.forward(); meter.independent_route(2)
        meter.phase = "closing"; meter.route()
        self.assertEqual(meter.total["core_strict"], 3)
        self.assertEqual(meter.total["closing_strict"], 1)
        self.assertEqual(meter.total["post_strict"], 1)
        with self.assertRaises(BudgetLimitExceeded): meter.route(100)

    def test_cost_reconstruction_uses_subledgers(self):
        row = {"unit_id": "artificial", "arm": "B60"}
        worker = RealBindings({}, [row])
        worker.started = time.monotonic()
        worker.deadline = worker.started + 30
        worker.stage_started["post"] = worker.started
        worker.budget.total.update({"core_strict": 5, "post_strict": 3,
                                    "route_requests": 8})
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as raw:
            paths = output_paths(Path(raw)/"out")
            paths["cost"].mkdir(parents=True)
            paths["audits"].mkdir()
            save_progress(paths["cost"] / "load_JIT.json",
                          {"usage": {"total": {"core_strict": 1, "route_requests": 1}}})
            save_progress(paths["cost"] / "artificial.json",
                          {"status": "PASS", "usage_delta": {"core_strict": 4, "route_requests": 4}})
            with self.assertRaises(PhaseFailure): worker.close_cost(paths)
            save_progress(paths["audits"] / "001.json",
                          {"status": "PASS", "unit_id": "artificial",
                           "usage_delta": {"post_strict": 3, "route_requests": 3}})
            self.assertEqual(worker.close_cost(paths), {"status": "PASS"})
            closed = json.loads((paths["cost"] / "closed.json").read_text())
            self.assertEqual(closed["reconstructed"], closed["cumulative"])


if __name__ == "__main__": unittest.main()
