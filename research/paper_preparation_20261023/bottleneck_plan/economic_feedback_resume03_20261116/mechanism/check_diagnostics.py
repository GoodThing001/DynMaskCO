"""Artificial trajectory and failure-path checks, without route evaluation."""
from collections import Counter
from contextlib import nullcontext
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'economic_feedback_resume02_20261116/mechanism'
sys.path.insert(1, str(SOURCE))
from runtime_progress import RuntimeProgress
from fork_engine import advance, deadline_checks, describe
import probe_worker

spec = importlib.util.spec_from_file_location('artificial_fixtures', SOURCE / 'acceptance.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value, **kwargs):
    Path(path).write_text(json.dumps(value), encoding='utf-8')


def main():
    checks = {}
    with tempfile.TemporaryDirectory(prefix='feedback_diagnostics_') as temporary:
        folder = Path(temporary)
        ticks = [0., 0.]
        monitor = RuntimeProgress(folder, wall=lambda: ticks[0], cpu=lambda: ticks[1])
        monitor.begin('common', 'prefix', 128, deadline=70)
        monitor.iteration_start(1)
        monitor.mark('repair')
        ticks[:] = [6., 2.]
        monitor.heartbeat()
        saved = read(folder / 'runtime_progress.json')['active']
        checks['cpu_wall_and_inflight_iteration'] = (saved['process_cpu_s'] == 2 and saved['wall_s'] == 6
            and saved['cpu_wall_ratio'] == 1/3 and saved['completed_iterations'] == 0
            and saved['attempted_iteration'] == 1 and saved['operation'] == 'repair')
        monitor.iteration_complete(1)
        monitor.finish('FAILED', 'synthetic timeout')
        saved = read(folder / 'runtime_progress.json')['phases'][-1]
        checks['failure_flushes_last_completed_iteration'] = (saved['status'] == 'FAILED'
            and saved['completed_iterations'] == 1 and saved['last_completed_iteration'] == 1)
        ticks[:] = [10., 4.]
        monitor.begin('branch', 'branch', 64, offset=128, deadline=45)
        monitor.iteration_start(129)
        ticks[:] = [12., 5.]
        monitor.finish('FAILED', 'synthetic timeout')
        branch = read(folder / 'runtime_progress.json')['phases'][-1]
        checks['branch_clock_and_offset_are_independent'] = (branch['wall_s'] == 2
            and branch['process_cpu_s'] == 1 and branch['last_completed_iteration'] == 128
            and branch['attempted_iteration'] == 129 and branch['completed_iterations'] == 0)
        monitor.begin('long', 'prefix', 128, deadline=30)
        monitor.iteration_start(1)
        monitor.mark('repair')
        fake_search = SimpleNamespace(check_time=lambda _: None)
        with deadline_checks(fake_search, 30, now=lambda: ticks[0], progress=monitor):
            ticks[:] = [18., 6.]
            fake_search.check_time(100)
            checks['heartbeat_inside_long_repair'] = read(folder / 'runtime_progress.json')['active']['wall_s'] == 6
            ticks[:] = [30., 7.]
            try:
                fake_search.check_time(100)
            except TimeoutError as exc:
                monitor.finish('FAILED', str(exc))
        checks['deadline_failure_preserves_current_operation'] = (
            read(folder / 'runtime_progress.json')['phases'][-1]['operation'] == 'repair')

        endpoints = []
        for observed in (False, True):
            engine, selector, accept = fixture.artificial_engine(17000)
            initial = fixture.State(1000)
            tracker = SimpleNamespace(origin=time.perf_counter(), iteration=0)
            live = RuntimeProgress(folder)
            if observed:
                live.begin('trajectory', 'prefix', 128)
            best, current, trace = advance(engine, initial, initial, selector, accept, 128,
                tracker, 2000, time.perf_counter()+30, progress=live if observed else None)
            if observed:
                live.finish('COMPLETE')
            endpoints.append((describe(engine, best, current, selector, accept, 2000),
                              [{k:v for k,v in row.items() if k != 'elapsed_s'} for row in trace]))
        checks['telemetry_preserves_128_step_rng_state_and_trajectory'] = endpoints[0] == endpoints[1]

        class Quota:
            def __init__(self, *args): self.operations = Counter()
            def snapshot(self): return dict(operations=dict(self.operations))
            def begin(self, *args, **kwargs): pass
            def end(self): pass
        class Task:
            def __init__(self, *args, **kwargs):
                self.model = SimpleNamespace(price=1)
                self.ins = dict(nodes=[(0,0,0,1)])
            def identity(self): return {}
            def evaluate(self, *args, **kwargs): return {}
        def captured(*args):
            engine, selector, accept = fixture.artificial_engine(17000)
            calls = [0]
            original = engine.repair_operators[0][1]
            def repair(state, rng):
                calls[0] += 1
                if calls[0] == 2:
                    raise TimeoutError('synthetic repair timeout')
                return original(state, rng)
            # Both named operators use the same failure counter.
            engine.add_repair_operator(repair, name='x')
            engine.add_repair_operator(repair, name='y')
            return dict(engine=engine, selector=selector, accept=accept,
                        best=fixture.State(1000), current=fixture.State(1000))
        receipts = []
        modules = {
            'canonical_split_bindings': SimpleNamespace(audit_cell=lambda *a: None, meter_new=dict),
            'canonical_split_entry': SimpleNamespace(produce=lambda *a, **k: receipts.append(k)),
            'canonical_split_report': SimpleNamespace(reconstruct=lambda *a: {}),
            'canonical_split_runtime': SimpleNamespace(Pools=Quota, protection=lambda *a: nullcontext(), read=lambda p: {}, write=write),
            'experiment_scope': SimpleNamespace(Scope=SimpleNamespace(from_dict=lambda x:x), restricted_scope=lambda x:nullcontext()),
            'ofs_accounting': SimpleNamespace(instrument=lambda *a:fixture.Cache()),
            'profit_core': SimpleNamespace(ProfitTask=Task),
            'profit_search': SimpleNamespace(check_time=lambda *a:None),
            'xtw_adapter': SimpleNamespace(admit=lambda *a:None),
            'pilot_worker': SimpleNamespace(TailQuota=lambda q:SimpleNamespace(operations=Counter())),
            'timing_pipeline': SimpleNamespace(create_state=dict, run=lambda *a, **k:None),
        }
        out = folder / 'worker'
        out.mkdir()
        plan = dict(limits={}, stage_limits={}, scope_file='unused', cell_limits={'COMMON':{}},
                    cells=[dict(id='common', case='synthetic', fold=0, role='synthetic',
                                task_identity={}, arm='COMMON', block_id='block')],
                    blocks=[dict(common_id='common', seed=17000)])
        with patch.dict(sys.modules, modules), patch.object(probe_worker, 'capture', captured):
            try:
                probe_worker.run(folder, out, plan)
            except TimeoutError:
                pass
        failure = read(out / 'failure.json')
        phase = failure['runtime']['phases'][-1]
        checks['worker_failure_keeps_iteration_and_receipt'] = (phase['completed_iterations'] == 1
            and phase['attempted_iteration'] == 2 and phase['operation'] == 'repair'
            and phase['status'] == 'FAILED' and phase['process_cpu_s'] >= 0
            and receipts[0]['status'] == 'FAILED'
            and read(out / 'cells/common/controller.json')['runtime']['phases'][-1] == phase)
        checks['worker_failure_does_not_start_economic_or_branches'] = (
            failure['ledger']['economic_calls'] == failure['ledger']['branches'] == failure['ledger']['complete'] == 0)
    report = dict(status='PASS' if all(checks.values()) else 'FAIL', checks=checks,
                  real_route_evaluations=0, server_connections=0, numerical_submissions=0)
    (HERE / 'diagnostic_acceptance.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    assert all(checks.values()), checks


if __name__ == '__main__':
    main()
