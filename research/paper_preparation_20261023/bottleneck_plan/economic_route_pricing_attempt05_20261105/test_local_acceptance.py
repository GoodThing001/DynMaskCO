"""No-data acceptance of the attempt04 entry, bindings, dispatcher, and recovery."""
from __future__ import annotations

import contextlib
import functools
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
import zipfile
from pathlib import Path, PurePosixPath
from unittest.mock import patch

import control
import dispatch
import entry
import real_worker
import remote_recover
import supervise
from timing import bounded_call, protected_call


HERE = Path(__file__).resolve().parent
LOCAL_METADATA = entry.EXT / (
    "results/static_delivery/fixed_adapt_repeat02_20261022/remote/repeat02/"
    "outputs/panel/training/f0_r0/checkpoint/checkpoint.json")
EXTERNAL_TEMP = Path(r"C:\Users\mmc\.codex\visualizations\2026\10\23\01a16816-a744-76a1-ad37-1e3697578f62")


def artificial_activity(path):
    control.save_progress(path, {"status": "TEST", "engineering_actual_s": 8.0})


class FakeOps:
    def __init__(self, mode="complete"):
        self.mode = mode
        self.calls = []
        self.written = {}
        self.closed = False
        self.launched = False

    def connect(self, seconds):
        self.calls.append("connect")
        if self.mode == "connect_failure":
            raise OSError("artificial connect failure")

    def close(self): self.closed = True
    def restore(self, seconds): self.calls.append("restore")
    def exists(self, path, seconds): return False
    def mkdir(self, path, seconds): self.calls.append("mkdir:"+str(path))
    def put_file(self, local, remote, seconds): self.calls.append("put:"+str(remote))
    def put_bytes(self, data, remote, seconds):
        self.written[str(remote)] = data
        self.calls.append("write:"+str(remote))
    def read_bytes(self, remote, seconds): return LOCAL_METADATA.read_bytes()
    def cpu(self, seconds): return 9
    def roundtrip(self, out, seconds): self.calls.append("roundtrip")
    def qualify(self, plan, seconds):
        self.calls.append("qualify")
        scope = json.loads(self.written[str(dispatch.REMOTE_OUT/"scope.json")])
        self.scope = scope
        self.plan = plan
    def launch(self, job, seconds):
        self.calls.append("launch")
        if self.mode == "launch_failure":
            raise OSError("artificial launch failure")
        self.launched = True
    def wait_worker(self, deadline, *, clock, sleep):
        self.calls.append("wait")
        if self.mode == "timeout":
            raise TimeoutError("artificial worker timeout")
        return 7 if self.mode == "worker_nonzero" else 0
    def ensure_stopped(self, out, seconds):
        self.calls.append("ensure_stopped")
        return True
    def pack(self, out, seconds):
        self.calls.append("pack")
        if self.mode == "pack_failure":
            raise RuntimeError("artificial pack failure")
    def download(self, remote, local, seconds):
        self.calls.append("download")
        members = {"worker.exit": b"0\n"}
        if self.launched:
            if self.mode == "worker_nonzero":
                progress = {"phase": "closed", "status": "NOT_COMPLETE",
                            "completed": [], "stop_reason": {
                                "type": "BudgetLimitExceeded", "message": "artificial core limit"}}
            elif self.mode == "timeout":
                progress = {"phase": "closed", "status": "NOT_COMPLETE",
                            "completed": [], "stop_reason": {
                                "type": "TimeoutError", "message": "artificial deadline"}}
            else:
                progress = {"phase": "closed", "status": "WORKER_COMPLETE",
                            "completed": [str(i) for i in range(380)],
                            "cost_reconstruction": {"status": "PASS"},
                            "decision": {"status": "STOP_FIXED_RECIPE"}}
            members["progress.json"] = json.dumps(progress).encode()
        manifest = {name: hashlib.sha256(data).hexdigest() for name,data in members.items()}
        with zipfile.ZipFile(local, "x", zipfile.ZIP_DEFLATED) as archive:
            for name,data in members.items(): archive.writestr(name, data)
            archive.writestr("manifest.json", json.dumps(manifest))


class LocalAcceptance(unittest.TestCase):
    def test_entry_main_from_external_cwd(self):
        with tempfile.TemporaryDirectory(dir=EXTERNAL_TEMP, prefix="entry_v3_") as tmp:
            outside = Path(tmp)
            plan_path = outside/"plan.json"
            out = outside/"result"
            original = Path.cwd()
            try:
                os.chdir(outside)
                plan_path.write_text(json.dumps({"enabled": False}), encoding="utf-8")
                self.assertEqual(entry.main(["--plan", str(plan_path), "--out", str(out)]), 2)
                plan = {"enabled": True, "authorization": dispatch.AUTHORIZATION,
                        "root": str(entry.ROOT), "extension": str(entry.EXT),
                        "output_root": str(out), "backend_env": dispatch.BACKEND,
                        "cpu_affinity_core": 9}
                plan_path.write_text(json.dumps(plan), encoding="utf-8")
                fake_worker = types.ModuleType("real_worker")
                fake_worker.RealBindings = lambda p,m: object()
                with patch.dict(sys.modules, {"real_worker": fake_worker}), \
                     patch.object(entry.os, "sched_setaffinity", lambda *a: None, create=True), \
                     patch.object(entry, "execute", return_value={"status": "WORKER_COMPLETE"}) as invoked:
                    self.assertEqual(entry.main(["--plan", str(plan_path), "--out", str(out)]), 0)
                    self.assertEqual(len(invoked.call_args.args[0]), 380)
                missing = outside/"missing_plan.json"
                self.assertEqual(entry.safe_main(["--plan", str(missing), "--out", str(out)]), 1)
                saved = json.loads((out/"progress.json").read_text())
                self.assertEqual(saved["stop_reason"]["type"], "FileNotFoundError")
            finally:
                os.chdir(original)

    def test_real_binding_load_cell_post_failure_and_stop(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            root = Path(tmp)
            paths = entry.output_paths(root/"load")
            paths["cost"].mkdir(parents=True)
            rows = [{"unit_id": f"art{i}", "arm": "B60", "case": "art",
                     "search_seed": "8100"} for i in range(380)]
            binding = real_worker.RealBindings({}, rows)
            binding.deadline = time.perf_counter()+4000
            def fail_load(_):
                binding.budget.route()
                raise RuntimeError("artificial JIT failure")
            with patch.object(real_worker, "protected_call", lambda call,*a: call()), \
                 patch.object(binding, "_load_body", fail_load):
                with self.assertRaisesRegex(RuntimeError, "artificial JIT"):
                    binding.load(paths)
            failure = json.loads((paths["cost"]/"load_JIT.failure.json").read_text())
            self.assertEqual(failure["usage_delta"]["route_requests"], 1)
            self.assertEqual(failure["usage"]["total"]["core_strict"], 1)
            self.assertEqual(binding.finalize_cost(paths)["status"], "UNKNOWN_OR_MISMATCH")

            cell_paths = entry.output_paths(root/"cell")
            cell_paths["cells"].mkdir(parents=True)
            cell_paths["cost"].mkdir(parents=True)
            cell_binding = real_worker.RealBindings({}, rows)
            cell_binding.deadline = time.perf_counter()+4000
            class Meter:
                def __init__(self): self.count={}; self.seconds={}
            class Task:
                def __init__(self, *a, **kw):
                    cell_binding.budget.route()
                    raise control.BudgetLimitExceeded("artificial unit cap")
            modules = {"action_calibration_search": types.SimpleNamespace(Meter=Meter),
                       "action_calibration_mechanism_v2": types.SimpleNamespace(Provider=object),
                       "profit_core": types.SimpleNamespace(ProfitTask=Task),
                       "timed_search": types.SimpleNamespace(SearchClock=object)}
            with patch.dict(sys.modules, modules), \
                 patch.object(real_worker, "protected_call", lambda call,*a: call()):
                with self.assertRaises(control.BudgetLimitExceeded):
                    cell_binding.run_cell(rows[0], cell_paths)
            record = json.loads((cell_paths["cells"]/"art0.json").read_text())
            cost = json.loads((cell_paths["cost"]/"art0.failure.json").read_text())
            self.assertEqual(record["status"], "NOT_COMPLETE")
            self.assertEqual(cost["usage_delta"]["route_requests"], 1)
            self.assertFalse((cell_paths["cost"]/"art0.json").exists())
            self.assertEqual(cell_binding.finalize_cost(cell_paths)["cumulative"]["route_requests"], 1)

            audit_paths = entry.output_paths(root/"audit")
            audit_paths["audits"].mkdir(parents=True)
            audit_paths["cost"].mkdir(parents=True)
            audit_binding = real_worker.RealBindings({}, rows)
            audit_binding.deadline = time.perf_counter()+4000
            audit_binding.results = [{"case": "art", "routes": ((1,),),
                                      "score": {"net_benefit_U": 1}} for _ in rows]
            class AuditTask:
                def __init__(self, *a, **kw): pass
                def evaluate(self, *a, **kw):
                    audit_binding.budget.route()
                    raise RuntimeError("artificial audit mismatch")
            with patch.dict(sys.modules, {"profit_core": types.SimpleNamespace(ProfitTask=AuditTask)}), \
                 patch.object(real_worker, "protected_call", lambda call,*a: call()), \
                 patch.object(audit_binding, "_instrument", lambda *a: None):
                with self.assertRaisesRegex(RuntimeError, "artificial audit"):
                    audit_binding.audit_all(audit_paths)
            audit_failure = json.loads((audit_paths["audits"]/"001.failure.json").read_text())
            self.assertEqual(audit_failure["usage_delta"]["post_strict"], 1)
            self.assertFalse((audit_paths["audits"]/"002.json").exists())

            started = []
            def stop_first(row):
                started.append(row["unit_id"])
                raise control.BudgetLimitExceeded("artificial first unit limit")
            state = control.run_protocol(matrix=rows[:2], progress_path=root/"controller.json",
                qualify=lambda: {"status":"PASS"}, integrate=lambda: {"status":"PASS"},
                load=lambda: {"status":"PASS"},
                run_cell=stop_first,
                audit_all=lambda: {"status":"PASS"}, close_cost=lambda: {"status":"PASS"},
                decide_once=lambda: {"status":"NOT_COMPLETE"},
                usage_snapshot=cell_binding.usage_snapshot,
                finalize_cost=lambda: cell_binding.finalize_cost(cell_paths))
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["completed"], [])
            self.assertEqual(started, ["art0"])
            self.assertEqual(state["stop_reason"]["type"], "BudgetLimitExceeded")
            self.assertEqual(state["stop_reason"]["unit_id"], "art0")

    def test_dispatch_paths_budget_and_branches(self):
        matrix, checkpoint = dispatch.fixed_inputs()
        metadata = LOCAL_METADATA.read_bytes()
        scope = dispatch.scope_for(matrix, checkpoint, metadata, active=False)
        self.assertEqual(scope["status"], "LOCAL_ACCEPTANCE_ONLY")
        self.assertEqual(scope["artifacts"][0]["path"],
                         checkpoint["remote_directory"]+"/checkpoint.json")
        self.assertIsInstance(dispatch.REMOTE_OUT, PurePosixPath)
        self.assertNotIn("\\", str(dispatch.REMOTE_OUT))
        plan = dispatch.plan_for(matrix, checkpoint, dispatch.REMOTE_OUT/"scope.json",
                                 9, 100, 600, 8)
        self.assertAlmostEqual(plan["remaining_total_s_at_worker_start"], 32482.07)
        self.assertAlmostEqual(plan["numeric_remaining_s_at_worker_start"], 32446.882)
        self.assertEqual(plan["historical_debit_s"], 7017.93)
        script = dispatch.job_script(plan, 120)
        self.assertIn(b"entry.py --plan /home/", script)
        self.assertNotIn(b"\r", script)
        for mode in ("connect_failure", "launch_failure", "worker_nonzero",
                     "timeout", "pack_failure", "complete"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
                root = Path(tmp)
                activity = root/"activity.json"
                artificial_activity(activity)
                local = root/"recovered"
                ops = FakeOps(mode)
                state = dispatch.run_attempt(ops, activity_path=activity, local_out=local,
                                             active_scope=False, sleep=lambda _: None)
                self.assertTrue(ops.closed)
                self.assertEqual(state["status"], "COMPLETE" if mode=="complete" else "NOT_COMPLETE")
                if mode == "connect_failure":
                    self.assertEqual(state["recovery"], "NOT_APPLICABLE")
                    self.assertFalse(local.exists())
                else:
                    self.assertEqual(ops.calls.count("pack"), 1)
                    if mode != "pack_failure":
                        self.assertEqual(state["recovery"]["status"], "PASS")
                if mode == "worker_nonzero":
                    self.assertEqual(state["worker_exit_code"], 7)
                    self.assertEqual(state["first_failure"]["type"], "BudgetLimitExceeded")
                if mode == "timeout":
                    self.assertIn("ensure_stopped", ops.calls)
                if mode == "pack_failure":
                    self.assertEqual(state["recovery_failure"]["message"], "artificial pack failure")
                if mode == "complete":
                    self.assertEqual(state["completed_units"], 380)
                    self.assertEqual(json.loads((local/"progress.json").read_text())["phase"], "closed")
                    with self.assertRaises(FileExistsError):
                        dispatch.verify_archive(local/"evidence.zip", local)

    def test_preflight_failure_and_blocking_deadline(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            activity = Path(tmp)/"activity.json"
            artificial_activity(activity)
            ops = FakeOps()
            with patch.object(dispatch, "fixed_inputs", side_effect=ValueError("artificial matrix failure")):
                result = dispatch.run_attempt(ops, activity_path=activity,
                    local_out=Path(tmp)/"recovered", active_scope=False)
            self.assertEqual(result["first_failure"]["phase"], "preflight")
            self.assertNotIn("connect", ops.calls)
            self.assertGreater(result["cumulative_upper_charged_s"], 7017.93)
        with self.assertRaises(control.BudgetLimitExceeded):
            bounded_call(lambda: time.sleep(.08), .01, label="artificial blocking call")
        with self.assertRaises(control.BudgetLimitExceeded):
            protected_call(lambda: time.sleep(.08), .01,
                           time.perf_counter()+1, "artificial load stage")

    def test_overhead_limit_has_one_authoritative_unit_state(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            paths = entry.output_paths(Path(tmp)/"batch")
            paths["cells"].mkdir(parents=True)
            paths["cost"].mkdir(parents=True)
            row = {"unit_id": "artificial_B60", "arm": "B60",
                   "case": "art", "search_seed": "8100"}
            binding = real_worker.RealBindings({}, [row])
            binding.deadline = time.perf_counter()+4000
            binding.matrix_overhead_s = 1200.1
            class Meter:
                def __init__(self): self.count={}; self.seconds={}
            class Model:
                def route(self, r): return object()
            class Task:
                def __init__(self, *a, **kw):
                    self.model=Model()
                @functools.lru_cache(maxsize=10)
                def route(self, r): return object()
            class Provider:
                def __init__(self, *a): pass
                def sync(self): pass
            class Clock:
                def __init__(self, task, seconds, *, sync=None, now=time.perf_counter):
                    if sync: sync()
                    self.start=now()
                    self.events=[]
            timed = types.SimpleNamespace(SearchClock=Clock)
            def guided(task, provider, variant, **kwargs):
                timed.SearchClock(task, kwargs["seconds"], sync=provider.sync)
                task.route((1,))
                return {"failure": None, "selected_incumbent_in_budget": True,
                        "history": [{"routes": [[1]], "score": {"net_benefit_U": 1}}],
                        "attempts": [], "timing": {"budget_s": 60}}
            timed.guided_search = guided
            modules = {"action_calibration_search": types.SimpleNamespace(Meter=Meter),
                       "action_calibration_mechanism_v2": types.SimpleNamespace(Provider=Provider),
                       "profit_core": types.SimpleNamespace(ProfitTask=Task,
                                                          independent_audit=lambda *a: None),
                       "timed_search": timed}
            with patch.dict(sys.modules, modules), \
                 patch.object(real_worker, "protected_call", lambda call,*a: call()):
                with self.assertRaises(control.BudgetLimitExceeded):
                    binding.run_cell(row, paths)
            record = json.loads((paths["cells"]/"artificial_B60.json").read_text())
            failure_cost = json.loads((paths["cost"]/"artificial_B60.failure.json").read_text())
            self.assertEqual(record["status"], "NOT_COMPLETE")
            self.assertEqual(record["base"]["timing"]["budget_s"], 60)
            self.assertEqual(failure_cost["usage_delta"]["route_requests"], 1)
            self.assertFalse((paths["cost"]/"artificial_B60.json").exists())
            self.assertEqual(len(list(paths["cells"].glob("*.json"))), 1)

    def test_owned_worker_timeout_and_exit_marker(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            root = Path(tmp)
            normal = root/"normal"
            code = supervise.run([sys.executable,"-B","-c","raise SystemExit(7)"],
                                 normal, 2)
            self.assertEqual(code, 7)
            self.assertEqual((normal/"worker.exit").read_text().strip(), "7")
            blocked = root/"blocked"
            code = supervise.run([sys.executable,"-B","-c","import time; time.sleep(2)"],
                                 blocked, .05)
            self.assertEqual(code, 124)
            self.assertEqual((blocked/"worker.exit").read_text().strip(), "124")

    def test_final_progress_precedes_single_pack_and_download_check(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            root = Path(tmp)
            remote = root/"artificial_remote"
            remote.mkdir()
            (remote/"worker.exit").write_text("0\n", encoding="ascii")
            (remote/"worker.log").write_text("artificial\n", encoding="utf-8")
            progress = remote/"progress.json"
            control.save_progress(progress, {"phase": "running", "status": "RUNNING"})
            with self.assertRaises(RuntimeError):
                remote_recover.main(["--out", str(remote)])
            control.save_progress(progress, {"phase": "closed", "status": "WORKER_COMPLETE"})
            self.assertEqual(remote_recover.main(["--out", str(remote)]), 0)
            with self.assertRaises(FileExistsError):
                remote_recover.main(["--out", str(remote)])
            downloaded = root/"artificial_download"
            downloaded.mkdir()
            archive = downloaded/"evidence.zip"
            archive.write_bytes((remote/"recovery/evidence.zip").read_bytes())
            self.assertEqual(dispatch.verify_archive(archive, downloaded)["status"], "PASS")
            self.assertEqual(json.loads((downloaded/"progress.json").read_text())["phase"], "closed")
            control.save_progress(downloaded/"transport_receipt.json", {"status": "PASS"})
            with self.assertRaises(FileExistsError):
                dispatch.verify_archive(archive, downloaded)

    def test_pack_and_download_share_one_deadline(self):
        with tempfile.TemporaryDirectory(dir=HERE, prefix="v3t_") as tmp:
            root = Path(tmp)
            activity = root/"activity.json"
            artificial_activity(activity)
            now = [100.0]
            class TimedOps(FakeOps):
                def pack(self, out, seconds):
                    super().pack(out, seconds)
                    now[0] += 1000
                def download(self, remote, local, seconds):
                    self.download_allowance = seconds
                    now[0] += 801
                    super().download(remote, local, seconds)
            ops = TimedOps()
            state = dispatch.run_attempt(ops, activity_path=activity,
                local_out=root/"recovered", active_scope=False, clock=lambda: now[0],
                sleep=lambda _: None)
            self.assertLessEqual(ops.download_allowance, 800)
            self.assertEqual(state["status"], "NOT_COMPLETE")
            self.assertEqual(state["recovery_failure"]["type"], "BudgetLimitExceeded")


if __name__ == "__main__":
    unittest.main()
