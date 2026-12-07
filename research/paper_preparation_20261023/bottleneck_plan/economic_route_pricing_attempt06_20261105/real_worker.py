"""Future authorized bindings; imported only after an enabled execution plan."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from control import BudgetLimitExceeded, PhaseFailure, save_progress
from checkpoint_source import resolve_checkpoint
from timing import protected_call
from decision import decide
from entry import EXT, ROOT
from master import RouteMaster, accept_before_deadline
from pricing import RouteColumn, price_round


UNIT = {"B60": (15000, 12000000, 5000, 25000, 8000),
        "G": (15000, 12000000, 5000, 25000, 8000),
        "P": (15000, 12000000, 5000, 25000, 8000),
        "Z": (15000, 12000000, 5000, 25000, 8000),
        "ALNS60": (0, 11000000, 5000, 200000, 7000)}
GLOBAL = {"forward": 4560100, "core_strict": 4484100000,
          "post_strict": 7638000, "independent": 10584000,
          "direct": 2000000, "strict_actual": 22800000}
STAGE_ENDS = (46.5, 49.0, 50.5, 53.0, 58.0, 60.0)


def compiled_snapshot(model, predictor_type):
    predictor = predictor_type(model)
    if not hasattr(predictor, "state"):
        raise PhaseFailure("compiled predictor lacks provider sync state")
    return predictor


class Budget:
    """Cumulative counters shared by all five arms and all 380 cells."""
    def __init__(self):
        self.total = Counter()
        self.phase = "setup"
        self.cell = None
        self.cell_counts = Counter()

    def begin_cell(self, row):
        self.cell = row
        self.cell_counts = Counter()
        self.phase = "core"

    def end_cell(self):
        self.cell = None
        self.phase = "between"

    def add(self, field, n=1):
        if self.phase not in ("core", "post", "closing", "setup"):
            raise PhaseFailure("cost phase is closed")
        if field == "route":
            total_field = "post_strict" if self.phase in ("post", "closing") else "core_strict"
            fields = tuple(dict.fromkeys((total_field, f"{self.phase}_strict", "route_requests")))
        elif field == "independent":
            total_field = "independent"
            fields = ("independent", f"{self.phase}_independent")
        elif field == "forward":
            total_field = "forward"
            fields = ("forward", f"{self.phase}_forward")
        else:
            total_field = field
            fields = (field,)
        for name in fields:
            self.total[name] += n
        if self.cell is not None:
            for name in fields:
                self.cell_counts[name] += n
            forward, core, direct, actual, independent = UNIT[self.cell["arm"]]
            limits = {"forward": forward, "core_strict": core, "direct": direct,
                      "strict_actual": actual, "independent": 20000 if self.phase == "post" else independent,
                      "post_strict": 20000 if self.phase == "post" else 100, "closing_strict": 100,
                      "post_independent": 20000}
            if total_field in limits and self.cell_counts[total_field] > limits[total_field]:
                raise BudgetLimitExceeded(f"unit {self.cell['unit_id']} {total_field} limit")
            if self.phase == "closing" and self.cell_counts["closing_strict"] > 100:
                raise BudgetLimitExceeded(f"unit {self.cell['unit_id']} closing strict limit")
            if self.phase == "post" and self.cell_counts["post_independent"] > 20000:
                raise BudgetLimitExceeded(f"unit {self.cell['unit_id']} post independent limit")
        if total_field in GLOBAL and self.total[total_field] > GLOBAL[total_field]:
            raise BudgetLimitExceeded(f"global {total_field} limit")
        setup_limits = {"setup_strict": 100000, "setup_independent": 20000,
                        "setup_forward": 100}
        for name, limit in setup_limits.items():
            if self.total[name] > limit:
                raise BudgetLimitExceeded(f"setup {name} limit")

    def route(self, n=1): self.add("route", n)
    def independent_route(self, n=1): self.add("independent", n)
    def forward(self): self.add("forward")
    def require_core(self):
        if self.phase not in ("core", "setup"): raise PhaseFailure("online work outside core or warmup")
    def snapshot(self): return {"phase": self.phase, "total": dict(self.total),
                                "cell": None if self.cell is None else self.cell["unit_id"],
                                "cell_counts": dict(self.cell_counts)}


class RealBindings:
    def __init__(self, plan, matrix):
        self.plan, self.matrix = plan, matrix
        self.budget = Budget()
        self.results = []
        self.predictor = None
        self.started = None
        self.deadline = None
        self.stage_started = {}
        self.oracle_observed = Counter()
        self.matrix_overhead_s = 0.0

    def _stage(self, name, seconds):
        elapsed = time.perf_counter() - self.stage_started[name]
        if elapsed > seconds or time.perf_counter() > self.deadline:
            raise BudgetLimitExceeded(f"{name} exceeded {seconds}-second stage or cumulative protection")
        return elapsed

    def usage_snapshot(self): return self.budget.snapshot()

    def oracle_mismatches(self):
        observed = self.oracle_observed
        expected = dict(observed)
        expected["core_strict"] = observed["setup_strict"] + observed["core_strict"]
        expected["post_strict"] = observed["closing_strict"] + observed["post_strict"]
        return [key for key, value in expected.items() if self.budget.total[key] != value]

    def qualify(self, paths):
        self.started = time.perf_counter()
        self.stage_started["qualification"] = self.started
        debit = self.plan.get("historical_debit_s")
        local = self.plan.get("new_activity_elapsed_before_worker_s")
        remaining = self.plan.get("remaining_total_s_at_worker_start")
        unspent = self.plan.get("unspent_engineering_s")
        numeric_remaining = self.plan.get("numeric_remaining_s_at_worker_start")
        if (debit != 8540.1606532 or type(local) not in (int, float)
                or type(remaining) not in (int, float) or local < 0
                or abs(remaining - (39600 - debit - local)) > 1e-6
                or type(unspent) not in (int, float) or unspent < 0
                or type(numeric_remaining) not in (int, float)
                or abs(numeric_remaining - (remaining-unspent)) > 1e-6
                or numeric_remaining <= 1800):
            raise PhaseFailure("inherited debit or transferred remaining budget differs")
        self.deadline = self.started + numeric_remaining - 1800
        if (self.plan["overall_seconds"] != 39600 or
                self.plan["checkpoint_directory"] != self.matrix[0]["checkpoint_remote_directory"] or
                any((r["fold"], r["role"], r["search_seed"]) not in
                    {("0", "train", "8100"), ("0", "train", "8101")} for r in self.matrix)):
            raise PhaseFailure("frozen plan or matrix identity differs")
        if not self.plan.get("scope_file") or not Path(self.plan["scope_file"]).is_file():
            raise PhaseFailure("authorized scope file missing")
        command = self.plan.get("resource_qualification_command")
        remaining = min(self.plan["qualification_remaining_s"] -
                        (time.perf_counter()-self.started), self.deadline-time.perf_counter())
        if remaining <= 0: raise BudgetLimitExceeded("qualification deadline")
        receipt_path = Path(self.plan["qualification_receipt"])
        if not command or not receipt_path.is_file():
            raise PhaseFailure("one-time remote qualification receipt missing")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("status") != "PASS":
            raise PhaseFailure("one-time remote qualification did not pass")
        backend = self.plan.get("backend_env")
        if not isinstance(backend, dict) or backend.get("JAX_PLATFORMS") != "cuda":
            raise PhaseFailure("GPU backend environment is not qualified")
        os.environ.update(backend)
        os.environ["STATIC_PROFIT_SCOPE_FILE"] = self.plan["scope_file"]
        paths["root"].mkdir(parents=True, exist_ok=True)
        for name in ("cells", "audits", "cost", "recovery"):
            paths[name].mkdir()
        self._stage("qualification", self.plan["qualification_remaining_s"])
        save_progress(paths["cost"] / "qualification.json", {"status": "PASS", "usage": self.budget.snapshot(), "elapsed_s": time.perf_counter()-self.started})
        return {"status": "PASS"}

    def integrate(self, paths):
        self.stage_started["integration"] = self.stage_started["qualification"]
        source = EXT / "scripts/static_profit"
        snapshot = Path(__file__).resolve().parent
        if not all((source / name).is_file() or (snapshot / name).is_file() for name in
                   ("timed_search.py", "profit_core.py", "profit_neural.py", "economic_destroy_worker.py")):
            raise PhaseFailure("frozen search or loader source missing")
        if not (EXT / "scripts/project_paths.py").is_file():
            raise PhaseFailure("project path module missing")
        sys.path.insert(0, str(EXT / "scripts"))
        sys.path.insert(0, str(source))
        self._stage("integration", self.plan["qualification_remaining_s"])
        save_progress(paths["cost"] / "integration.json", {"status": "PASS", "usage": self.budget.snapshot(), "elapsed_s": time.perf_counter()-self.stage_started["integration"]})
        return {"status": "PASS"}

    def load(self, paths):
        self.stage_started["load_JIT"] = time.perf_counter()
        before = Counter(self.budget.total)
        identity = None
        try:
            return protected_call(lambda: self._load_body(paths), 1800,
                                  self.deadline, "load/JIT")
        except Exception as exc:
            observed = set(before) | set(self.budget.total) | set(GLOBAL) | {
                "route_requests", "cache_hit", "cache_miss", "setup_strict",
                "setup_independent", "setup_forward", "closing_strict",
                "post_independent", "strict_actual", "direct"}
            save_progress(paths["cost"] / "load_JIT.failure.json", {
                "status": "NOT_COMPLETE", "phase": "load_JIT",
                "worker_exit_code": "UNKNOWN_UNTIL_SUPERVISOR",
                "exception_type": type(exc).__name__,
                "exception": str(exc), "elapsed_s": time.perf_counter()-self.stage_started["load_JIT"],
                "usage_delta": {k: self.budget.total[k]-before[k] for k in sorted(observed)},
                "usage": self.budget.snapshot()})
            raise

    def _load_body(self, paths):
        from economic_destroy_worker import load_frozen
        from profit_neural import CompiledPredictor
        from timed_search import guided_search, classical_search
        from experiment_scope import require_operation
        if not all(callable(x) for x in (load_frozen, CompiledPredictor, guided_search, classical_search)):
            raise PhaseFailure("frozen search or loader binding missing")
        cp = resolve_checkpoint(self.plan)
        model, identity = load_frozen({"checkpoint_reference": cp}, paths["root"])
        self.predictor = compiled_snapshot(model, CompiledPredictor)
        # The fixed fold0 train warmup is charged to the same cumulative meter.
        require_operation("warmup")
        from action_calibration_search import Meter
        from action_calibration_mechanism_v2 import Provider
        from profit_core import ProfitTask
        task = ProfitTask("r101", fold=0, role="train")
        with ExitStack() as stack:
            self._instrument(task, stack)
            routes = task.initial()
            Provider("B", self.predictor, self.budget, Meter()).heatmap(task, routes, tuple(range(1, 11)), "maskco_base", 0)
        self._stage("load_JIT", 1800)
        save_progress(paths["cost"] / "load_JIT.json", {"status": "PASS", "usage": self.budget.snapshot(), "elapsed_s": time.perf_counter()-self.stage_started["load_JIT"], "model_identity": identity})
        return {"status": "PASS"}

    def _instrument(self, task, stack):
        import profit_core as core
        cached, direct, audit = task.route, task.model.route, core.independent_audit
        def route(r, *args, **kwargs):
            self.oracle_observed["route_requests"] += 1
            self.oracle_observed[f"{self.budget.phase}_strict"] += 1
            self.budget.route()
            before = cached.cache_info().misses
            try:
                return cached(r, *args, **kwargs)
            finally:
                if cached.cache_info().misses > before:
                    self.oracle_observed["cache_miss"] += 1
                    self.oracle_observed["strict_actual"] += 1
                    self.budget.add("cache_miss"); self.budget.add("strict_actual")
                else:
                    self.oracle_observed["cache_hit"] += 1
                    self.budget.add("cache_hit")
        def direct_route(*args, **kwargs):
            self.oracle_observed["route_requests"] += 1
            self.oracle_observed[f"{self.budget.phase}_strict"] += 1
            self.oracle_observed["direct"] += 1
            self.oracle_observed["strict_actual"] += 1
            self.budget.route(); self.budget.add("direct"); self.budget.add("strict_actual")
            return direct(*args, **kwargs)
        def independent(model, scores, *args, **kwargs):
            self.oracle_observed["independent"] += len(scores)
            self.budget.independent_route(len(scores))
            return audit(model, scores, *args, **kwargs)
        stack.enter_context(patch.object(task, "route", route))
        stack.enter_context(patch.object(task.model, "route", direct_route))
        stack.enter_context(patch.object(core, "independent_audit", independent))

    def run_cell(self, row, paths):
        try:
            return protected_call(lambda: self._run_cell_body(row, paths),
                                  60 + max(0, 1200-self.matrix_overhead_s),
                                  self.deadline, "cell and outside-search overhead")
        except Exception as exc:
            path = paths["cells"] / (row["unit_id"] + ".json")
            if not path.is_file() or json.loads(path.read_text(encoding="utf-8")).get("status") != "NOT_COMPLETE":
                save_progress(path, {"status": "NOT_COMPLETE", "unit_id": row["unit_id"],
                    "phase": self.budget.phase, "exception_type": type(exc).__name__,
                    "exception": str(exc), "usage": self.budget.snapshot()})
            raise

    def _run_cell_body(self, row, paths):
        if time.perf_counter() > self.deadline-1800:
            raise BudgetLimitExceeded("39600-second cumulative protection")
        from action_calibration_search import Meter
        from action_calibration_mechanism_v2 import Provider
        from profit_core import ProfitTask
        import timed_search as timed
        self.budget.begin_cell(row)
        before = Counter(self.budget.total)
        start = None
        unit_start = time.perf_counter()
        base = None
        routes = None
        candidate = None
        holder = {}
        lp_logs, pricing_logs = [], []
        mip_status = "NOT_STARTED"
        meter = Meter()
        try:
            task = ProfitTask(row["case"], fold=0, role="train")
            with ExitStack() as stack:
                self._instrument(task, stack)
                parent_clock = timed.SearchClock
                binding = self
                class Clock(parent_clock):
                    def __init__(self, *a, **kw):
                        sync = kw.pop("sync", None)
                        super().__init__(a[0], a[1], sync=sync, now=time.perf_counter)
                        self.sync_used = sync is not None
                        holder["clock"] = self
                        nonlocal start
                        start = self.start
                    def finish(self, *a, **kw):
                        binding.budget.phase = "closing"
                        return super().finish(*a, **kw)
                stack.enter_context(patch.object(timed, "SearchClock", Clock))
                if row["arm"] == "ALNS60":
                    base = timed.classical_search(task, "alns", seconds=60,
                                                  iterations=1000000, seed=int(row["search_seed"]))
                else:
                    provider = Provider("B", self.predictor, self.budget, meter)
                    base = timed.guided_search(task, provider, "maskco_base",
                        seconds=45 if row["arm"] in ("G", "P", "Z") else 60,
                        iterations=1000000, seed=int(row["search_seed"]),
                        remove_count=10, topk=8)
                if base.get("failure") or not base.get("selected_incumbent_in_budget"):
                    raise PhaseFailure(f"frozen base search failed: {base.get('failure')}")
                routes = tuple(tuple(r) for r in base["history"][-1]["routes"])
                score = base["history"][-1]["score"]
                selection = "BASE_AUDITED"
                if row["arm"] in ("G", "P", "Z"):
                    self.budget.phase = "core"
                    def column(route):
                        value = task.route(route)
                        if not value.feasible: return None
                        return RouteColumn(route, value.quality_loss_value,
                            value.distance * task.c["money"]["distance_U_per_km"],
                            value.refrigeration_cost)
                    master = RouteMaster(tuple(range(1, 101)), [column(r) for r in routes])
                    for state in base["history"]:
                        for route in state["routes"]:
                            master.add(column(tuple(route)))
                    travel = {(i, j): task.ins["distance"][i][j]
                              for i in range(1, 101) for j in range(1, 101) if i != j}
                    depot_travel = {i: (task.ins["distance"][0][i], task.ins["distance"][i][0])
                                    for i in range(1, 101)}
                    windows = ((45, STAGE_ENDS[0], STAGE_ENDS[1]),
                               (STAGE_ENDS[1], STAGE_ENDS[2], STAGE_ENDS[3]))
                    dual = None
                    for round_id, (lp_open, lp_close, price_close) in enumerate(windows, 1):
                        if time.perf_counter() >= start + lp_close:
                            lp_logs.append({"round": round_id, "status": "SKIPPED_DEADLINE"})
                            break
                        time.sleep(max(0, start + lp_open - time.perf_counter()))
                        lp_status, dual = master.lp_dual(max(0, start+lp_close-time.perf_counter()))
                        lp_logs.append({"round": round_id, "status": lp_status, "lp": master.last_lp,
                                        "completed_s": time.perf_counter()-start})
                        if lp_status == "LP_FAILED": raise PhaseFailure("restricted LP failed")
                        if dual is None: break
                        time.sleep(max(0, start + lp_close - time.perf_counter()))
                        if row["arm"] != "P" and time.perf_counter() < start+price_close:
                            columns, counts = price_round(customers=master.customers,
                                existing=master.keys, dual=dual, travel=travel,
                                depot_travel=depot_travel,
                                distance_U_per_km=task.c["money"]["distance_U_per_km"],
                                exact_route=column,
                                use_dual_priority=row["arm"] != "Z",
                                deadline=start+price_close)
                            for c in columns:
                                admitted = master.add(c)
                                pricing_logs.append({"round": round_id, "route": c.route,
                                    "quality_loss_U": c.quality_loss_U,
                                    "distance_cost_U": c.distance_cost_U,
                                    "refrigeration_cost_U": c.refrigeration_cost_U,
                                    "reduced_cost_U": c.cost_U-sum(dual[i] for i in c.route),
                                    "admitted": admitted})
                            lp_logs[-1]["pricing_counts"] = counts
                        time.sleep(max(0, start + price_close - time.perf_counter()))
                    if time.perf_counter() < start + STAGE_ENDS[4]:
                        time.sleep(max(0, start + STAGE_ENDS[3] - time.perf_counter()))
                        candidate = master.integer(max(0, start+STAGE_ENDS[4]-time.perf_counter()))
                        mip_status = candidate.status
                        if time.perf_counter() <= start+STAGE_ENDS[4]:
                            time.sleep(max(0, start+STAGE_ENDS[4]-time.perf_counter()))
                            strict_record = {}
                            def strict_solution(rr):
                                strict_record["score"] = task.evaluate(rr, audit=False)
                                return strict_record["score"]["equivalent_loss_cost_U"]
                            checked = accept_before_deadline(master, candidate, strict_solution,
                                lambda rr: task.evaluate(rr, audit=True)["equivalent_loss_cost_U"], start+STAGE_ENDS[5])
                            routes, selection = checked.routes, checked.status
                            if selection == "ACCEPTED":
                                score = dict(strict_record["score"], independently_audited=True)
                    for item in pricing_logs:
                        item["selected_in_integer"] = tuple(item["route"]) in routes
            if time.perf_counter() > self.deadline:
                raise BudgetLimitExceeded("numeric cumulative protection")
            delta = {k: self.budget.total[k]-before[k] for k in self.budget.total}
            record = dict(status="AUDITED_COMPLETE", unit_id=row["unit_id"],
                arm=row["arm"], case=row["case"], seed=int(row["search_seed"]),
                routes=routes, score=score, selection=selection, base=base,
                lp=lp_logs, pricing=pricing_logs, mip_status=mip_status,
                online_elapsed_s=time.perf_counter()-(start or time.perf_counter()),
                meter_counts=dict(meter.count), meter_seconds=dict(meter.seconds),
                usage_delta=delta, usage=self.budget.snapshot())
            self.matrix_overhead_s += start-unit_start + max(0.0, time.perf_counter()-start-60)
            if self.matrix_overhead_s > 1200:
                raise BudgetLimitExceeded("matrix outside-search overhead limit")
            save_progress(paths["cells"] / (row["unit_id"] + ".json"), record)
            save_progress(paths["cost"] / (row["unit_id"] + ".json"),
                          {"status": "PASS", "usage_delta": delta})
            self.matrix_overhead_s += max(0.0, time.perf_counter()-start-60) - max(0.0, record["online_elapsed_s"]-60)
            if self.matrix_overhead_s > 1200:
                raise BudgetLimitExceeded("matrix outside-search serialization limit")
            self.results.append(record)
            self.budget.end_cell()
            return record
        except Exception as exc:
            save_progress(paths["cells"] / (row["unit_id"] + ".json"),
                {"status": "NOT_COMPLETE", "unit_id": row["unit_id"],
                 "phase": self.budget.phase, "exception_type": type(exc).__name__,
                 "exception": str(exc), "elapsed_s": time.perf_counter()-(start or time.perf_counter()),
                 "base": base, "candidate": None if candidate is None else candidate.__dict__,
                 "routes": routes, "history": holder["clock"].events if "clock" in holder else [],
                 "lp": lp_logs, "pricing": pricing_logs, "mip_status": mip_status,
                 "usage": self.budget.snapshot(),
                 "usage_delta": {k: self.budget.total[k]-before[k] for k in self.budget.total}})
            save_progress(paths["cost"] / (row["unit_id"] + ".failure.json"), {
                "status": "NOT_COMPLETE", "unit_id": row["unit_id"],
                "usage_delta": {k: self.budget.total[k]-before[k] for k in self.budget.total}})
            raise

    def audit_all(self, paths):
        if len(self.results) != 380: raise PhaseFailure("partial development matrix")
        self.stage_started["post"] = time.perf_counter()
        return protected_call(lambda: self._audit_all_body(paths), 1800,
                              self.deadline, "post audit and cost closure")

    def _audit_all_body(self, paths):
        from profit_core import ProfitTask
        for index, record in enumerate(self.results):
            row = self.matrix[index]
            self.budget.begin_cell(row)
            self.budget.phase = "post"
            before = Counter(self.budget.total)
            try:
                task = ProfitTask(record["case"], fold=0, role="train")
                with ExitStack() as stack:
                    self._instrument(task, stack)
                    value = task.evaluate(record["routes"], audit=True)["net_benefit_U"]
                if abs(value-record["score"]["net_benefit_U"]) > 1e-7:
                    raise PhaseFailure("post audit amount mismatch")
                self._stage("post", 1800)
                save_progress(paths["audits"] / f"{index+1:03}.json",
                    {"status": "PASS", "unit_id": row["unit_id"],
                     "net_benefit_U": value,
                     "usage_delta": {k: self.budget.total[k]-before[k] for k in self.budget.total}})
                self.budget.end_cell()
            except Exception as exc:
                save_progress(paths["audits"] / f"{index+1:03}.failure.json",
                    {"status": "NOT_COMPLETE", "unit_id": row["unit_id"],
                     "exception_type": type(exc).__name__, "exception": str(exc),
                     "usage": self.budget.snapshot(),
                     "usage_delta": {k: self.budget.total[k]-before[k] for k in self.budget.total}})
                raise
        return {"status": "PASS"}

    def close_cost(self, paths):
        return protected_call(lambda: self._close_cost_body(paths),
                              1800 - (time.perf_counter()-self.stage_started["post"]),
                              self.deadline, "post audit and cost closure")

    def _close_cost_body(self, paths):
        self._stage("post", 1800)
        setup_file = paths["cost"] / "load_JIT.json"
        if not setup_file.is_file(): raise PhaseFailure("setup cost record missing")
        setup = json.loads(setup_file.read_text(encoding="utf-8"))["usage"]["total"]
        reconstructed = Counter(setup)
        components = [{"stage": "setup", "usage": setup}]
        for index, row in enumerate(self.matrix, 1):
            unit_file = paths["cost"] / (row["unit_id"] + ".json")
            audit_file = paths["audits"] / f"{index:03}.json"
            if not unit_file.is_file() or not audit_file.is_file():
                raise PhaseFailure(f"cost subledger missing for {row['unit_id']}: UNKNOWN")
            unit = json.loads(unit_file.read_text(encoding="utf-8"))
            audit = json.loads(audit_file.read_text(encoding="utf-8"))
            if unit.get("status") != "PASS" or audit.get("status") != "PASS" or audit.get("unit_id") != row["unit_id"]:
                raise PhaseFailure(f"cost subledger identity differs for {row['unit_id']}")
            reconstructed.update(unit["usage_delta"])
            reconstructed.update(audit["usage_delta"])
            components.append({"stage": "unit_and_post", "unit_id": row["unit_id"],
                               "unit": unit["usage_delta"], "post": audit["usage_delta"]})
        actual = Counter(self.budget.total)
        if reconstructed != actual:
            raise PhaseFailure("independent cost reconstruction differs from cumulative meter")
        mismatches = self.oracle_mismatches()
        if mismatches:
            raise PhaseFailure(f"oracle event count differs: {mismatches}")
        self._stage("post", 1800)
        save_progress(paths["cost"] / "closed.json", {"status": "PASS",
            "reconstructed": dict(reconstructed), "cumulative": dict(actual),
            "oracle_observed": dict(self.oracle_observed),
            "components": components, "post_elapsed_s": time.perf_counter()-self.stage_started["post"]})
        return {"status": "PASS"}

    def decide_once(self, paths):
        cases = {row["case"]: row["geometry"] for row in self.matrix}
        rows = [{"case": r["case"], "seed": r["seed"], "arm": r["arm"],
                 "net_benefit_U": r["score"]["net_benefit_U"]} for r in self.results]
        return decide(rows, cases)

    def finalize_cost(self, paths):
        paths["cost"].mkdir(parents=True, exist_ok=True)
        total = Counter()
        sources = []
        missing = []
        setup = paths["cost"] / "load_JIT.json"
        failed_setup = paths["cost"] / "load_JIT.failure.json"
        if setup.is_file() or failed_setup.is_file():
            chosen = failed_setup if failed_setup.is_file() else setup
            record = json.loads(chosen.read_text(encoding="utf-8"))
            total.update(record["usage_delta"] if chosen == failed_setup else record["usage"]["total"])
            sources.append(str(chosen))
        else:
            missing.append("load_JIT: UNKNOWN")
        for row in self.matrix:
            unit = paths["cost"] / (row["unit_id"] + ".json")
            failure = paths["cost"] / (row["unit_id"] + ".failure.json")
            chosen = failure if failure.is_file() else unit if unit.is_file() else None
            if chosen:
                total.update(json.loads(chosen.read_text(encoding="utf-8"))["usage_delta"])
                sources.append(str(chosen))
        if paths["audits"].exists():
            for audit in paths["audits"].glob("*.json"):
                record = json.loads(audit.read_text(encoding="utf-8"))
                if "usage_delta" in record:
                    total.update(record["usage_delta"])
                    sources.append(str(audit))
        if len(self.results) == 380:
            passed_audits = sum(1 for p in paths["audits"].glob("[0-9][0-9][0-9].json")
                                if json.loads(p.read_text(encoding="utf-8")).get("status") == "PASS")
            if passed_audits != 380:
                missing.append(f"independent post audits: {passed_audits}/380")
            if not (paths["cost"] / "closed.json").is_file():
                missing.append("cost closure: UNKNOWN")
        matched = total == Counter(self.budget.total)
        if self.results and len(self.results) != 380:
            missing.append(f"{380-len(self.results)} unstarted or failed cells")
        if not matched:
            missing.append("subledger does not reconstruct cumulative meter")
        for key in self.oracle_mismatches():
            missing.append(f"oracle event count mismatch: {key}")
        meter_reconciliation = "PASS" if not missing else "UNKNOWN_OR_MISMATCH"
        status = ("PASS" if meter_reconciliation == "PASS" and len(self.results) == 380
                  else "PARTIAL_RECONCILED" if meter_reconciliation == "PASS"
                  else "UNKNOWN_OR_MISMATCH")
        record = {
             "status": status, "meter_reconciliation": meter_reconciliation,
             "complete_units": len(self.results), "missing": missing,
             "reconstructed": dict(total), "cumulative": dict(self.budget.total),
             "oracle_observed": dict(self.oracle_observed), "source_files": sources}
        save_progress(paths["cost"] / "final_reconstruction.json", record)
        return record

