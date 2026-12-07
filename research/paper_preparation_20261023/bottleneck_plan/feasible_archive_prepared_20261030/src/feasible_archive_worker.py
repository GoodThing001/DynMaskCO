"""Single train-only five-arm panel, using frozen repair and recorded admission."""
import argparse
from contextlib import ExitStack
import datetime as dt
import os
from pathlib import Path
import signal
import sys
import time
import traceback
from unittest.mock import patch

from feasible_archive import Archive, member
from feasible_archive_io import read, write, append, CellJournal, binding

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('B', 'Q', 'M', 'M-D', 'ALNS')
SEEDS = (5100, 5101, 5102)


def matrix():
    rows = []
    for block, (case, seed) in enumerate((c, s) for c in CASES for s in SEEDS):
        shift = block % 5
        for arm in ARMS[shift:] + ARMS[:shift]:
            rows.append(dict(id=f'archive_{case}_{seed}_{arm}', case=case, fold=0, role='train',
                seed=seed, archive_seed=seed + 100000, arm=arm, block=block,
                seconds=60, iterations=1000000, regime='wall60'))
    return rows


def check_config(plan):
    binding(plan)
    if plan['cells'] != matrix() or plan['numerical']['capacity'] != 4:
        raise ValueError('matrix or fixed archive capacity differs')
    if (plan['numerical']['remove'],plan['numerical']['topk'],plan['numerical']['fallback']) != (10,8,False):
        raise ValueError('frozen destroy/repair differs')
    cp=plan['checkpoint_reference']
    if (cp['id'],cp['train_seed'],cp['steps']) != ('f0_r0',2000,1440):
        raise ValueError('frozen checkpoint identity differs')
    limits=plan['request_limits']
    if limits['total'] != sum(limits[k] for k in ('prep_strict','core_strict','post_closing_strict','independent')):
        raise ValueError('request pools do not sum to total')
    if plan['execution']['search_starts_max']!=60 or plan['execution']['integration_rebuilds_max']!=8:
        raise ValueError('authorized quantities differ')
    return 'PASS_FEASIBLE_ARCHIVE_CONFIG'


def numerical_imports(workspace):
    scripts = Path(workspace) / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts'
    sys.path.insert(0, str(scripts)); sys.path.insert(0, str(scripts / 'static_profit'))


def quota_type():
    from terminal_sequence_accounting import Quota as Base
    class Quota(Base):
        def forward(self):
            if self.forwards >= self.limits['forward_attempts']:
                self.reject('frozen backbone forward protection')
            self.forwards += 1; self.ledger['maskco_forwards'] = self.forwards

        def begin_rebuild(self, rid):
            if self.rebuild_active or self.cell_active or self.domain != 'prep' or self.first_failure:
                raise RuntimeError('invalid integration stage')
            if self.ledger.get('offline_rebuilds_started', 0) >= 8:
                self.reject('8 integration rebuild protection')
            self.ledger['offline_rebuilds_started'] = self.ledger.get('offline_rebuilds_started', 0) + 1
            self.rebuild_id = rid; self.rebuild_requests = 0; self.rebuild_active = True
    return Quota


def cost_delta(before, after):
    return {k: after[k] - before[k] for k in
        ('prep_strict', 'core_strict', 'post_closing_strict', 'independent', 'forward_attempts')}


def solve_archive(task, cell, provider, quota, meter, out, *, capacity=4, seconds=None):
    import numpy as np
    from profit_search import repair, remove_customers, BudgetExpired
    from timed_search import SearchClock
    from completion_lookahead_accounting import instrument
    seconds = cell['seconds'] if seconds is None else seconds
    quota.begin_cell(cell['id']); holder = {}; attempts = []
    def emit(row):
        with meter.timing('online_output_s'):
            append(out / 'candidates' / (cell['id'] + '.jsonl'), dict(cell=cell['id'], elapsed_s=holder['clock'].elapsed(), **row))
    clock = SearchClock(task, seconds, sync=provider.sync)
    holder['clock'] = clock; completed = 0; archive = None
    try:
        routes = clock.initialize()
        if not clock.events:
            raise RuntimeError('no initial independently audited state in budget')
        archive = Archive(cell['arm'], member(routes, clock.events[-1]['score']), capacity)
        # Frozen B evaluates its initial value before its first mask.
        task.evaluate(routes)
        removal = np.random.default_rng(cell['seed'])
        sources = np.random.default_rng(cell['archive_seed'])
        for step in range(cell['iterations']):
            if clock.elapsed() >= seconds:
                break
            with meter.timing('archive_source_s'):
                source = archive.choose(sources)
            removed = tuple(int(i) for i in removal.choice(np.arange(1, 101), size=10, replace=False))
            event = dict(iteration=step + 1, source_routes=source.routes, removed=removed, started_s=clock.elapsed())
            attempts.append(event)
            heat = provider.heatmap(task, source.routes, removed, 'maskco_base', step)
            with meter.timing('repair_inclusive_s'):
                candidate = repair(task, remove_customers(source.routes, removed), removed,
                    heatmap=heat, topk=8, regret=True, deadline=clock.deadline,
                    implementation='vectorized', stats=meter.count, fallback=False)
            meter.count['complete_reconstructions'] += 1
            score = task.evaluate(candidate)
            with meter.timing('archive_admission_inclusive_s'):
                result = archive.submit(candidate, score, audit=lambda r: task.evaluate(r, audit=True),
                    deadline=clock.deadline, now=clock.now, emit=emit)
            event.update(result, completed_s=clock.elapsed())
            meter.count['archive_' + result['status'].lower()] += 1
            meter.count['archive_candidate_audits'] += int(result['audited'])
            if result['improved']:
                t = clock.elapsed()
                clock.events.append(dict(elapsed_s=t, completed_at_utc=(clock.utc + dt.timedelta(seconds=t)).isoformat(),
                    iteration=step + 1, routes=[list(r) for r in archive.best.routes], score=archive.best.score))
            if clock.elapsed() >= seconds:
                break
            completed += 1
    except BudgetExpired:
        pass
    except BaseException as exc:
        clock.failure = type(exc).__name__ + ': ' + str(exc)
        raise
    finally:
        # Preserve the core before spending any closing allowance.
        write(out / 'diagnostics' / (cell['id'] + '_core.json'), dict(history=clock.events,
            attempts=attempts, failure=clock.failure, quota=quota.snapshot(), counts=dict(meter.count),
            archive=None if archive is None else [dict(routes=m.routes, score=m.score) for m in archive.members]), new=True)
    quota.phase = 'closing'
    result = clock.finish(cell['arm'], completed, attempts=attempts,
        task=task.identity(), archive_capacity=capacity,
        removal_stream=dict(seed=cell['seed'], remove_count=10), archive_stream=dict(seed=cell['archive_seed']),
        archive=[dict(routes=m.routes, score=m.score) for m in archive.members])
    quota.end_cell()
    return result


def solve(cell, predictor, quota, out):
    from action_calibration_search import Meter
    from action_calibration_mechanism_v2 import Provider
    from completion_lookahead_accounting import instrument
    from profit_core import ProfitTask
    if cell['arm'] == 'B':
        from completion_lookahead_amended_worker import solve as frozen_b
        # Same B entry, same repair, same independent improvement audit policy.
        return frozen_b(cell, predictor, quota, out)
    start = time.perf_counter(); task = ProfitTask(cell['case'], fold=0, role='train')
    loading = time.perf_counter() - start; meter = Meter()
    if cell['arm'] == 'M-D':
        import numpy as np
        class Distance:
            def sync(self):
                pass
            def heatmap(self, task, routes, removed, variant, step):
                quota.require_core()
                with meter.timing('distance_order_input_s'):
                    return -np.asarray(task.ins['distance'], dtype=np.float64)
        provider = Distance()
    else:
        provider = Provider(cell['arm'], predictor, quota, meter)
    with ExitStack() as stack:
        cached = instrument(task, quota, meter, stack)
        result = solve_archive(task, cell, provider, quota, meter, out)
    result.update(cell, counts=dict(meter.count), phase_seconds=dict(meter.seconds),
        cache_info=cached.cache_info()._asdict(), task_loading_s=loading, quota=quota.snapshot())
    return result


def integrate(plan, predictor, quota, out, deadline):
    import copy
    import numpy as np
    from profit_core import ProfitTask
    from profit_search import repair, remove_customers
    from action_calibration_search import Meter
    from action_calibration_mechanism_v2 import Provider
    from completion_lookahead_accounting import instrument
    quota.mode('prep'); proofs = []
    for context in plan['integration_contexts']:
        task = ProfitTask(context['case'], fold=0, role='train'); meter = Meter()
        rng = np.random.default_rng(9510 + len(proofs)); before_rng = copy.deepcopy(rng.bit_generator.state)
        with ExitStack() as stack:
            instrument(task, quota, meter, stack)
            context_before = quota.snapshot()
            forward_start = time.perf_counter()
            heat = Provider('B', predictor, quota, meter).heatmap(task, context['routes'], context['removed'], 'maskco_base', 0)
            if not proofs:
                quota.ledger['JIT_first_authorized_H_s'] = time.perf_counter() - forward_start
                quota.ledger['load_seconds'] += quota.ledger['JIT_first_authorized_H_s']
                if quota.ledger['load_seconds'] > plan['time_limits']['load_s']:
                    raise TimeoutError('model load plus first H/JIT protection')
            initial_score = task.evaluate(context['routes'], audit=True)
            pool = Archive('M', member(context['routes'], initial_score), capacity=1)
            partial = remove_customers(context['routes'], context['removed']); before = quota.snapshot()
            quota.begin_rebuild('B_' + context['case'])
            base = repair(task, partial, context['removed'], heatmap=heat, topk=8, regret=True,
                deadline=deadline, implementation='vectorized', fallback=False)
            score = task.evaluate(base, audit=True); quota.end_rebuild(); base_cost = cost_delta(before, quota.snapshot())
            before = quota.snapshot(); quota.begin_rebuild('capacity1_' + context['case'])
            selected = pool.choose(rng)
            rebuilt = repair(task, remove_customers(selected.routes, context['removed']), context['removed'], heatmap=heat, topk=8, regret=True,
                deadline=deadline, implementation='vectorized', fallback=False)
            again = task.evaluate(rebuilt, audit=True)
            pool.submit(rebuilt, again, audit=lambda _: again, deadline=deadline)
            quota.end_rebuild()
        if base != rebuilt or abs(score['net_benefit_U'] - again['net_benefit_U']) > 1e-7 or before_rng != rng.bit_generator.state or selected.routes != tuple(tuple(r) for r in context['routes']):
            raise ValueError('capacity1 routes/amounts/RNG equivalence failed')
        proofs.append(dict(case=context['case'], status='PASS', B=base, archive=rebuilt,
            baseline_cost=base_cost, archive_cost=cost_delta(before, quota.snapshot()), counts=dict(meter.count)))
        write(out / 'integration.json', dict(status='IN_PROGRESS', contexts=proofs))
        append(out / 'receipts.jsonl', dict(kind='integration', case=context['case'], cost=cost_delta(context_before, quota.snapshot())))
    write(out / 'integration.json', dict(status='PASS_4_CONTEXTS_8_REBUILDS', contexts=proofs))


def run(plan, out):
    from economic_shortlist_phaseB import protection, bind_cpu, Telemetry
    from contextual_removal_worker import CapacityGuard, audit_states
    from economic_destroy_worker import load_frozen
    from experiment_scope import Scope, restricted_scope
    import completion_lookahead_accounting as accounting
    paths = binding(plan); journal = CellJournal(out); out = Path(out)
    ledger = dict(maskco_forwards=0, search_units_started=0, search_units_complete=0,
                  load_seconds=0., integration_seconds=0., post_seconds=0., online_seconds=0.)
    quota = quota_type()(ledger, limits=plan['request_limits']); stage = 'load'
    begin = time.perf_counter(); deadline = begin + (dt.datetime.fromisoformat(plan['worker_deadline_utc']) - dt.datetime.now(dt.timezone.utc)).total_seconds()
    guard = CapacityGuard(out, deadline); telemetry = Telemetry(plan['runtime']['cpu'], plan['runtime']['gpu_index'], out)
    guard.gpu_start = begin
    signal.signal(signal.SIGUSR1, lambda *_: (_ for _ in ()).throw(RuntimeError(guard.failure or 'owned control stop')))
    results = []; bind_cpu(plan['runtime']['cpu']); guard.thread.start(); telemetry.thread.start()
    try:
        with protection(deadline - begin, deadline), restricted_scope(Scope.from_dict(read(Path(paths['workspace']) / 'scope.json'))):
            start = time.perf_counter()
            with protection(plan['time_limits']['load_s'], deadline):
                import jax
                from profit_neural import CompiledPredictor, parameter_digest
                jax.config.update('jax_default_matmul_precision', 'highest')
                (out / 'frozen').mkdir(); model, digest = load_frozen(plan, out / 'frozen'); predictor = CompiledPredictor(model)
                # The first authorized integration H performs the only JIT warmup.
            ledger['load_seconds'] += time.perf_counter() - start
            stage = 'integration'; start = time.perf_counter()
            with protection(plan['time_limits']['integration_s'], deadline):
                integrate(plan, predictor, quota, out, min(deadline, start + plan['time_limits']['integration_s']))
            ledger['integration_seconds'] += time.perf_counter() - start - ledger.get('JIT_first_authorized_H_s', 0.)
            quota.mode('online'); stage = 'search'
            for cell in plan['cells']:
                telemetry.check(); journal.begin(cell); ledger['search_units_started'] += 1
                quota.limits['cell_core_strict'] = plan['cell_core_limits'][cell['arm']]
                before = quota.snapshot(); start = time.perf_counter()
                with protection(75, deadline):
                    if cell['arm'] == 'ALNS':
                        env = dict(os.environ, JAX_PLATFORMS='cpu', CUDA_VISIBLE_DEVICES='', STATIC_PROFIT_SCOPE_FILE=str(Path(paths['workspace']) / 'scope.json'))
                        result = accounting.launch_child(cell, quota, out, env, Path(__file__).resolve())
                        # Child has saved its original result; journal owns the final cell record.
                        child_file = out / 'cells' / (cell['id'] + '.json')
                        child_file.rename(out / 'diagnostics' / (cell['id'] + '_child_result.json'))
                    else:
                        result = solve(cell, predictor, quota, out)
                        # Frozen B's writer remains unchanged; move its saved original.
                        existing = out / 'cells' / (cell['id'] + '.json')
                        if existing.exists():
                            existing.rename(out / 'diagnostics' / (cell['id'] + '_B_result.json'))
                ledger['online_seconds'] += result['timing']['search_finished_s']
                ledger['online_budget_s'] = ledger.get('online_budget_s', 0) + 60
                ledger['post_seconds'] += result['timing']['closing_audit_s']
                if ledger['post_seconds'] > plan['time_limits']['audit_s']:
                    raise TimeoutError('closing and postprocessing time protection')
                if ledger['online_budget_s'] > 3600 or result['failure'] or not result['selected_incumbent_in_budget']:
                    raise RuntimeError('invalid or exhausted numerical cell')
                result.update(cost=cost_delta(before, quota.snapshot()), runtime=plan['runtime'])
                journal.complete(cell, result); results.append(result); ledger['search_units_complete'] += 1
                append(out / 'receipts.jsonl', dict(kind='cell', id=cell['id'], cost=result['cost'], wall_s=time.perf_counter()-start))
            for case in CASES:
                for seed in SEEDS:
                    block = [r for r in results if (r['case'], r['seed']) == (case, seed)]
                    if any(r['history'][0]['routes'] != block[0]['history'][0]['routes'] for r in block):
                        raise ValueError('online common initializer differs')
            stage = 'post'; before = quota.snapshot(); start = time.perf_counter()
            states = [dict(case=r['case'], routes=e['routes'], score=e['score']) for r in results for e in r['history']]
            states += [dict(case=r['case'], routes=r['routes'], score=r['final']) for r in results]
            with protection(plan['time_limits']['audit_s'] - ledger['post_seconds'], deadline):
                proof = audit_states(states, quota, out, 'independent_verification')
            ledger['post_seconds'] += time.perf_counter() - start
            append(out / 'receipts.jsonl', dict(kind='post', cost=cost_delta(before, quota.snapshot())))
            if parameter_digest(model) != digest:
                raise ValueError('frozen backbone changed')
            ledger.update(worker_wall_s=time.perf_counter()-begin,GPU_allocated_s=time.perf_counter()-begin)
            write(out / 'completion.json', dict(status='NUMERICAL_COMPLETE_PENDING_DELIVERY', ledger=ledger,
                quota=quota.snapshot(), audit=proof, frozen_before=digest, frozen_after=parameter_digest(model)), new=True)
    except BaseException as exc:
        journal.fail(exc)
        ledger.update(worker_wall_s=time.perf_counter()-begin,GPU_allocated_s=time.perf_counter()-begin)
        write(out / 'completion.json', dict(status='NOT_COMPLETE', phase=stage, error=str(exc),
            ledger=ledger, quota=quota.snapshot(), raw_error=traceback.format_exc()))
        raise
    finally:
        try:
            guard.close(); telemetry.close()
        except BaseException as exc:
            write(out/'completion.json',dict(status='NOT_COMPLETE',phase='resource_reclamation',error=str(exc),ledger=ledger,quota=quota.snapshot()))
            raise


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan'); p.add_argument('--out', required=True)
    p.add_argument('--alns'); a = p.parse_args()
    workspace = Path(__file__).resolve().parents[3] if a.alns else read(a.plan)['paths']['workspace']
    numerical_imports(workspace)
    if a.alns:
        import completion_lookahead_accounting as accounting
        with patch.object(accounting, 'Quota', quota_type()):
            accounting.child_main(read(a.alns), Path(a.out))
        return
    plan = read(a.plan)
    check_config(plan)
    if plan['authorization'] != 'AUTHORIZED_FEASIBLE_ARCHIVE_ONCE' or plan['cells'] != matrix():
        raise ValueError('explicit execution authorization and exact matrix required')
    run(plan, a.out)


if __name__ == '__main__':
    main()
