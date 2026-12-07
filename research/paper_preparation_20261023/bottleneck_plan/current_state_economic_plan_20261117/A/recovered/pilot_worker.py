"""Single external-case controller on the frozen search and audit bindings."""
import argparse
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
import datetime as dt
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

ARMS = ('OFS_C', 'TAIL_ORDERED', 'TAIL_ONCE', 'TAIL_ACTIVE', 'ALNS')
KEYS = ('prep_strict', 'core_strict', 'post_closing_strict', 'independent', 'forward_attempts')
CELL_OUTER = 64
POST_SECONDS = 300
WORKER_SECONDS = 3500


def budget(cells):
    online = {a: dict(core_strict=15_000_000 + (400_000 if a.startswith('TAIL_') else 0),
                      post_closing_strict=100, independent=8_800 if a.startswith('TAIL_') else 8_000,
                      forward_attempts=0 if a == 'ALNS' else 15_000) for a in ARMS}
    states = {a: 208 if a.startswith('TAIL_') else 200 for a in ARMS}
    post = {a: dict(post_closing_strict=100*n, independent=100*n, forward_attempts=0)
            for a, n in states.items()}
    stages = dict(load=dict(prep_strict=20_000, independent=2_000, forward_attempts=2))
    for name, caps in (('online', online), ('post', post)):
        stages[name] = {k: sum(caps[c['arm']].get(k, 0) for c in cells) for k in KEYS}
    totals = {k: sum(s.get(k, 0) for s in stages.values()) for k in KEYS}
    totals['total'] = sum(totals[k] for k in KEYS[:-1])
    return dict(limits=totals, stage_limits=stages, cell_limits=online, state_limits=states, post_limits=post)


def bootstrap(plan):
    scripts = Path(plan['frozen_root']) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
    sys.path.insert(0, str(scripts))


def qualify(workspace, plan):
    import flax
    import jax
    import psutil
    from canonical_split_entry import remote_qualification
    from canonical_split_runtime import write

    if remote_qualification(plan) != 'PASS_OFS_ENTRY':
        raise ValueError('frozen checkpoint qualification')
    rows = subprocess.check_output(['nvidia-smi',
        '--query-gpu=index,name,uuid,memory.free,memory.total,utilization.gpu',
        '--format=csv,noheader,nounits'], text=True, timeout=10).splitlines()
    gpus = [dict(zip(('index', 'name', 'uuid', 'free_MiB', 'total_MiB', 'load_pct'),
                     [x.strip() for x in row.split(',')], strict=True)) for row in rows]
    device = next(g for g in gpus if int(g['index']) == plan['runtime']['gpu'])
    free = shutil.disk_usage(workspace).free
    ram = psutil.virtual_memory().available
    if (not any(label in device['name'] for label in ('RTX 5090', 'RTX 3080')) or int(device['free_MiB']) < 5120
            or free < 4*2**30 or ram < 6*2**30 or os.sched_getaffinity(0) != {plan['runtime']['cpu']}):
        raise RuntimeError('shared GPU, CPU, disk, or memory admission')
    import tail_kernel
    write(workspace / 'outputs/qualified_resources.json',
          dict(gpu=device, all_gpus=gpus, free_bytes=free, available_ram_bytes=ram,
               cpu=sorted(os.sched_getaffinity(0)), jax=jax.__version__, flax=flax.__version__,
               python=sys.executable, frozen_checkpoint_qualification='PASS'), new=True)


def configure_runtime(plan):
    import canonical_split_runtime as runtime
    if any(plan[k] != v for k, v in budget(plan['cells']).items()):
        raise ValueError('pilot request budget identity')
    for attr, key in (('LIMITS', 'limits'), ('STAGES', 'stage_limits'),
                      ('CELL', 'cell_limits'), ('POST', 'post_limits'), ('STATE_LIMIT', 'state_limits')):
        getattr(runtime, attr).update(plan[key])


class TailQuota:
    """Keep the tail's own request and mechanism counters within the parent ticket."""
    def __init__(self, parent):
        self.parent = parent
        self.operations = Counter()
        self.strict_cap = math.inf

    def route(self):
        if self.operations['strict_requests'] >= self.strict_cap:
            self.parent.reject('tail strict request protection')
        self.parent.route()
        self.operations['strict_requests'] += 1

    def independent_route(self):
        self.parent.independent_route()
        self.operations['independent'] += 1


def append_tail(clock, cached, tail_quota, mode, *, polish, now=time.perf_counter):
    """Use the original absolute search origin for the 58/60 boundary."""
    cutoff = clock.start + 58.0
    if now() < cutoff:
        raise RuntimeError('base search stopped before its 58-second boundary')
    clock.seconds, clock.deadline = 60.0, clock.start + 60.0
    source = clock.events[-1]
    if source['elapsed_s'] > 58 or not source['score']['independently_audited']:
        raise ValueError('invalid tail source')
    start = now()
    tail = polish(clock.task, tuple(map(tuple, source['routes'])), source['score']['net_benefit_U'],
                  mode, tail_quota, cached, start=cutoff, deadline=clock.deadline)
    for entry in tail['history']:
        elapsed = 58.0 + entry['elapsed_s']
        if elapsed > 60 or not entry['score']['independently_audited']:
            raise ValueError('tail accepted a late or unaudited result')
        clock.events.append(dict(elapsed_s=elapsed, cause='TAIL_' + mode,
                                 completed_at_utc=(clock.utc+dt.timedelta(seconds=elapsed)).isoformat(),
                                 iteration=source['iteration'], routes=entry['routes'], score=entry['score']))
    clock.rejected_late += int(tail['late'])
    tail.update(actual_start_s=start-clock.start, actual_wall_s=now()-start,
                base_net_benefit_U=source['score']['net_benefit_U'], deadline_s=60)
    return tail


def solve_tail(cell, predictor, quota, out):
    from action_calibration_mechanism_v2 import Provider
    from c_search import frozen_bindings
    from canonical_split_entry import meter_new, produce
    from canonical_split_runtime import cell_limits, read, recorder_type
    from ofs_accounting import instrument
    from ofs_search import run_online_cell
    from profit_core import ProfitTask
    from tail_kernel import polish

    meter = meter_new()
    bridge = TailQuota(quota)
    holder = {}
    before = quota.snapshot()
    result = error = recorder = None
    quota.begin(cell['id'], domain='online', limits=cell_limits(cell['arm']))
    try:
        class Recorder(recorder_type()):
            def finish(self, result):
                result.update(research_arm=cell['arm'], tail=holder['tail'])
                super().finish(result)

        recorder = Recorder(out / 'cells' / cell['id'], cell)
        frozen = frozen_bindings()
        with ExitStack() as stack:
            def factory():
                task = ProfitTask(cell['case'], fold=cell['fold'], role=cell['role'])
                holder['cached'] = instrument(task, bridge, meter, stack)
                return task

            def capture(*args, **kwargs):
                clock = frozen.clock_factory(*args, **kwargs)
                holder['clock'] = clock
                return clock

            def closing():
                holder['tail'] = append_tail(holder['clock'], holder['cached'], bridge,
                                             cell['arm'].removeprefix('TAIL_'), polish=polish)
                quota.phase = 'closing'

            result = run_online_cell(factory, Provider('B', predictor, quota, meter), 'maskco_base',
                                     mode='OFS_C', recorder=recorder, seconds=58, seed=cell['search_seed'],
                                     snapshot_consumption=quota.snapshot, enter_closing=closing,
                                     bindings=replace(frozen, clock_factory=capture))
        return result
    except BaseException:
        error = traceback.format_exc()
        raise
    finally:
        for key in ('cache_hit', 'cache_miss', 'strict_actual_computation_attempts',
                    'independent_computation_attempts'):
            quota.operations[key] += bridge.operations[key]
        clock = holder.get('clock')
        try:
            produce(out, 'search', cell['id'], before, quota, meter,
                    status='COMPLETE' if result is not None else 'FAILED',
                    history=clock.events if clock else None, error=error)
        finally:
            quota.end()


def run(workspace, out, plan):
    from canonical_split_entry import load, solve_neural
    from canonical_split_bindings import audit_cell, launch_alns
    from canonical_split_report import reconstruct
    from canonical_split_runtime import Guard, Pools, protection, read, write
    from experiment_scope import Scope, restricted_scope

    started = time.perf_counter();cpu_started=time.process_time();child_started=os.times().children_user+os.times().children_system
    deadline = started + WORKER_SECONDS
    quota = Pools(plan['limits'], plan['stage_limits'])
    ledger = dict(load_sessions=0, load_seconds=0., search_starts=0, complete=0, cells_s=0.,
                  post_s=0., nominal_online_s=0.)
    phase, current = 'load', None
    guard = Guard(workspace, out, deadline, plan['runtime']['cpu'])

    def fail_signal(*_):
        raise RuntimeError(guard.failure or 'owned worker received a termination signal')

    def save_state():
        write(out/'progress.json', dict(phase=phase, current=current, ledger=ledger,
                                       quota=quota.snapshot(), elapsed_s=time.perf_counter()-started))

    signal.signal(signal.SIGUSR1, fail_signal)
    signal.signal(signal.SIGTERM, fail_signal)
    try:
        for folder in ('loads', 'cells', 'children', 'audit'):
            (out/folder).mkdir()
        write(workspace/'execution.json', plan, new=True)
        scope = Scope.from_dict(read(plan['scope_file']))
        guard.thread.start()
        with restricted_scope(scope):
            save_state()
            from xtw_adapter import admit
            with protection(60, deadline-len(plan['cells'])*CELL_OUTER-POST_SECONDS):
                admit(plan, quota, out)
                predictor = load(plan['checkpoints']['f0_r0'], quota, out, deadline, ledger) if plan['checkpoints'] else None
            phase = 'search'
            for i, cell in enumerate(plan['cells']):
                current = cell['id']
                if deadline-time.perf_counter() < (len(plan['cells'])-i)*CELL_OUTER+POST_SECONDS:
                    raise TimeoutError('remaining matrix plus audit reserve cannot fit')
                save_state()
                ledger['search_starts'] += 1
                start = time.perf_counter();cpu_cell=time.process_time();child_cell=os.times().children_user+os.times().children_system
                valid = False
                try:
                    with protection(CELL_OUTER, deadline-POST_SECONDS):
                        if cell['arm'] == 'ALNS':
                            result = launch_alns(cell, quota, out, plan)
                        elif cell['arm'] == 'OFS_C':
                            result = solve_neural(cell, predictor, quota, out)
                        else:
                            result = solve_tail(cell, predictor, quota, out)
                    if (any(result['task'][k] != v for k, v in cell['task_identity'].items())
                            or result['failure'] or not result['selected_incumbent_in_budget']
                            or result['timing']['budget_s'] != 60
                            or any(e['elapsed_s'] > 60 for e in result['history'])
                            or result['anytime']['60']['status'] != 'VALID'
                            or time.perf_counter()-start > CELL_OUTER):
                        raise ValueError('invalid cell completion')
                    valid = True
                    ledger['complete'] += 1
                    ledger['nominal_online_s'] += 60
                finally:
                    elapsed = time.perf_counter()-start
                    ledger['cells_s'] += elapsed
                    if (out/'cells'/current).is_dir():
                        write(out/'cells'/current/'controller.json',
                              dict(status='COMPLETE' if valid else 'NOT_COMPLETE', elapsed_s=elapsed,cpu_s=time.process_time()-cpu_cell+os.times().children_user+os.times().children_system-child_cell), new=True)
                    save_state()
            del predictor
            phase = 'post'
            save_state()
            start = time.perf_counter()
            try:
                with protection(POST_SECONDS, deadline):
                    for cell in plan['cells']:
                        current = cell['id']
                        audit_cell(cell, read(out/'cells'/current/'terminal.json.gz'), quota, out)
                    accounting = reconstruct(out, quota.snapshot(), plan)
                    if accounting['status'] != 'PASS' or len(accounting['records']) != int(bool(plan['checkpoints'])) + len(plan['derived_instances']) + 2*len(plan['cells']):
                        raise ValueError('request ledger not closed: ' + str(accounting['issues']))
            finally:
                ledger['post_s'] = time.perf_counter()-start
            phase, current = 'complete', None
            write(out/'completion.json', dict(status='COMPLETE', ledger=ledger, accounting=accounting,
                  quota=quota.snapshot(), elapsed_s=time.perf_counter()-started,total_process_tree_cpu_s=time.process_time()-cpu_started+os.times().children_user+os.times().children_system-child_started), new=True)
            save_state()
    except BaseException:
        write(out/'failure.json', dict(status='NOT_COMPLETE', phase=phase, current=current, ledger=ledger,
              quota=quota.snapshot(), elapsed_s=time.perf_counter()-started,total_process_tree_cpu_s=time.process_time()-cpu_started+os.times().children_user+os.times().children_system-child_started, error=traceback.format_exc()), new=True)
        raise
    finally:
        if guard.thread.ident is not None:
            guard.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('workspace', nargs='?')
    parser.add_argument('outputs', nargs='?')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--alns', type=Path)
    args = parser.parse_args()
    workspace = args.plan.parent if args.alns else Path(args.workspace)
    plan = json.loads((args.plan or workspace/'plan.json').read_text())
    bootstrap(plan)
    configure_runtime(plan)
    if args.alns:
        from canonical_split_entry import alns_child
        from canonical_split_runtime import read
        from experiment_scope import Scope, restricted_scope
        with restricted_scope(Scope.from_dict(read(plan['scope_file']))):
            alns_child(plan, read(args.alns), args.out)
    else:
        run(workspace, Path(args.outputs), plan)


if __name__ == '__main__':
    main()
