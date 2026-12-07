"""Independent vectorized B/C/N/A panel with reserved closing and durable failures."""
import argparse
from contextlib import ExitStack
import datetime
import importlib.metadata
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT
from action_calibration_search import (ARMS, CASES, EPS, Meter, matrix,
    audited_offer, required_states, summary)
from action_calibration_vectorized import prepare_models, index_class
from action_calibration_quota_v2 import Quota, core_record, close_clock, disqualify
from economic_shortlist_phaseB import (resource_probe, resource_admitted, Telemetry,
    protection, save, bind_cpu, tree_affinity)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def validate(plan, policy):
    if plan['authorization'] != 'AUTHORIZED_VECTORIZED_V2_T3_T4_ONCE' or plan['cells'] != matrix():
        raise ValueError('authorized fixed 64-cell matrix required')
    if plan['budgets'] != dict(total_seconds=13500, load_JIT_warmup_seconds=300,
            warmup_forwards=1, search_forwards=59999, online_route_requests=90000000,
            per_cell_route_requests=3000000, all_route_requests=92000000,
            cell_closing_reserve=200, all_closing_reserve=12800, post_requests=1600000,
            post_states=8000, independent_routes=800000, post_seconds=1200):
        raise ValueError('registered quantity or protection changed')
    expected = {(0, 'train', c) for c in CASES}
    if {(x['fold'], x['role'], x['case']) for x in policy['allowed']} != expected:
        raise ValueError('train-only allowlist changed')
    if set(policy['operations']) != {'initialize', 'infer', 'search', 'warmup'}:
        raise ValueError('operation scope changed')
    cp = plan['checkpoint']
    if (cp['id'], cp['train_seed'], cp['steps']) != ('f0_r0', 2000, 1440):
        raise ValueError('fixed checkpoint changed')


def instrument(task, quota, meter, stack):
    cached, direct, evaluate = task.route, task.model.route, task.evaluate
    task.last_evaluation = None
    def route(r, *args, **kwargs):
        quota.route()
        meter.count['route_requests'] += 1
        old = cached.cache_info().misses
        with meter.timing('route_oracle_inclusive_s'):
            result = cached(r, *args, **kwargs)
        miss = cached.cache_info().misses - old
        meter.count['cache_miss' if miss else 'cache_hit'] += 1
        return result
    def direct_route(*args, **kwargs):
        quota.route()
        meter.count['direct_model_requests'] += 1
        with meter.timing('direct_model_s'):
            return direct(*args, **kwargs)
    def evaluation(routes, *, audit=False):
        with meter.timing('evaluation_with_audit_s' if audit else 'evaluation_s'):
            result = evaluate(routes, audit=audit)
        task.last_evaluation = result
        return result
    import profit_core as core
    audit = core.independent_audit
    def independent(model, scores, *args, **kwargs):
        quota.route(len(scores))
        meter.count['online_independent_routes'] += len(scores)
        meter.count['online_independent_calls'] += 1
        with meter.timing('online_independent_audit_s'):
            return audit(model, scores, *args, **kwargs)
    stack.enter_context(patch.object(task, 'route', route))
    stack.enter_context(patch.object(task.model, 'route', direct_route))
    stack.enter_context(patch.object(task, 'evaluate', evaluation))
    stack.enter_context(patch.object(core, 'independent_audit', independent))
    return cached


class Provider:
    def __init__(self, arm, predictor, quota, meter):
        self.arm, self.predictor, self.quota, self.meter = arm, predictor, quota, meter

    def sync(self):
        import jax
        jax.block_until_ready(self.predictor.state)

    def heatmap(self, task, routes, removed, variant, step):
        self.quota.require_core()
        from profit_core import partial_batch
        from profit_neural import predict
        with self.meter.timing('neural_input_s'):
            batch, _ = partial_batch(task, routes, removed, variant)
        self.quota.forward()
        self.meter.count['forward_attempts'] += 1
        with self.meter.timing('forward_sync_logprob_s'):
            logits = predict(self.predictor, batch)
            shifted = logits - logits.max(axis=1, keepdims=True)
            heat = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
        self.meter.count['forward_completed'] += 1
        return heat


def solve(cell, predictor, model, quota, out):
    import profit_core as core
    import profit_search as search
    import timed_search as timed
    meter = Meter()
    load_start = time.perf_counter()
    task = core.ProfitTask(cell['case'], fold=0, role='train')
    task_loading_s = time.perf_counter() - load_start
    provider = Provider(cell['arm'], predictor, quota, meter)
    original_clock, original_repair = timed.SearchClock, timed.repair
    holder = {}
    quota.begin_cell(cell['id'])
    filename = out / 'candidates' / (cell['id'] + '.jsonl')
    with filename.open('x', encoding='utf-8') as stream, ExitStack() as stack:
        def emit(row):
            with meter.timing('online_output_s'):
                stream.write(json.dumps(dict(id=cell['id'], case=cell['case'], regime=cell['regime'],
                    **row), allow_nan=False) + '\n')
                stream.flush()
        cached = instrument(task, quota, meter, stack)
        original_initial = task.initial
        def initial():
            quota.require_core()
            return original_initial()
        stack.enter_context(patch.object(task, 'initial', initial))
        def persist(stage, record):
            with meter.timing('online_output_s'):
                save(out / 'diagnostics' / (cell['id'] + '_' + stage + '.json'), record)
        class Clock(original_clock):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                holder['clock'] = self

            def offer(self, routes, iteration):
                return audited_offer(self, routes, iteration, emit)

            def finish(self, method, iterations, **extra):
                if cell['regime'] == 'fixed32' and meter.count['complete_reconstructions_in_budget'] != 32:
                    quota.record_failure(self.failure or 'fixed32 did not complete 32 reconstructions within core budget')
                if not self.events:
                    quota.record_failure(self.failure or 'no independently audited incumbent within core budget')
                return close_clock(self, cell, meter, quota, extra, persist,
                    lambda: super(Clock, self).finish(method, iterations, **extra))

        def repair(*args, **kwargs):
            quota.require_core()
            with meter.timing('repair_inclusive_s'):
                routes = original_repair(*args, **kwargs)
            meter.count['complete_reconstructions_returned'] += 1
            emit(dict(kind='candidate', reconstruction=meter.count['complete_reconstructions_returned'],
                routes=[list(r) for r in routes], score=task.last_evaluation,
                completed_before_output_s=holder['clock'].elapsed()))
            if holder['clock'].elapsed() <= cell['seconds']:
                meter.count['complete_reconstructions_in_budget'] += 1
            return routes
        stack.enter_context(patch.object(search, 'InsertionIndex',
            index_class(search.InsertionIndex, cell['arm'], model, meter)))
        stack.enter_context(patch.object(timed, 'SearchClock', Clock))
        stack.enter_context(patch.object(timed, 'repair', repair))
        # The original loop, RNG, regret repair and strict-improvement work solution remain authoritative.
        try:
            result = timed.guided_search(task, provider, 'maskco_base', seconds=cell['seconds'],
                iterations=cell['iterations'], seed=cell['seed'], remove_count=10, topk=8)
        except BaseException as exc:
            quota.record_failure(type(exc).__name__ + ': ' + str(exc))
            clock = holder.get('clock')
            if clock is not None:
                persist('uncaught_failure', core_record(clock, cell, meter, quota, {}))
            raise
        result.update(cell, counts=dict(meter.count), phase_seconds=dict(meter.seconds),
            completed_reconstructions_in_budget=meter.count['complete_reconstructions_in_budget'],
            cache_info=cached.cache_info()._asdict(), task_loading_s=task_loading_s,
            route_requests_in_cell=quota.cell_requests, quota=quota.snapshot())
        if quota.first_failure or result['failure']:
            disqualify(result, quota.first_failure or result['failure'])
    quota.end_cell()
    if cell['regime'] == 'fixed32':
        result['anytime'] = {str(t): dict(status='NOT_REQUESTED', incumbent=None) for t in (1, 10, 60)}
    save(out / 'cells' / (cell['id'] + '.json'), result)
    return result


def postprocess(results, quota, out):
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    def candidates():
        for path in sorted((out / 'candidates').glob('*.jsonl')):
            with path.open(encoding='utf-8') as f:
                for line in f:
                    yield json.loads(line)
    for case in CASES:
        for seed in (1002, 1003):
            for regime in ('fixed32', 'wall60'):
                group = [r for r in results if (r['case'], r['seed'], r['regime']) == (case, seed, regime)]
                first = next(e['routes'] for e in group[0]['history'] if e['iteration'] == 0)
                for r in group:
                    initial = next(e['routes'] for e in r['history'] if e['iteration'] == 0)
                    if initial != first:
                        raise ValueError('paired online initializer differs')
                length = min(len(r['attempts']) for r in group)
                if any([a['removed'] for a in r['attempts'][:length]] !=
                       [a['removed'] for a in group[0]['attempts'][:length]] for r in group):
                    raise ValueError('paired removal prefix differs')
    states = required_states(results, candidates())
    quota.begin_post()
    limits = Meter()
    limits.count['independent_route_recomputations'] = 0
    def request(name):
        if limits.count['independent_route_recomputations'] >= 800000:
            raise RuntimeError('independent replay exceeds 800000 routes')
        quota.route()
    limits.request = request
    tasks = {case: ProfitTask(case, fold=0, role='train') for case in CASES}
    maximum = 0.0
    start = time.perf_counter()
    with (out / 'independent_routes.jsonl').open('x', encoding='utf-8') as log:
        for index, state in enumerate(states):
            task, routes = tasks[state['case']], state['routes']
            if sorted(i for r in routes for i in r) != list(range(1, 101)) or len(routes) > 100:
                raise ValueError('independent coverage/vehicle-count mismatch')
            records = []
            for rid, route in enumerate(routes):
                quota.route()
                score = task.route(tuple(route))
                if not score.feasible:
                    raise ValueError('required complete state infeasible')
                actual, error = independent_route(task, tuple(route), score, limits, log,
                    dict(state=index, case=state['case'], route=rid))
                records.append(actual)
                maximum = max(maximum, error)
            actual = dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),
                quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
                distance_km=math.fsum(r['distance'] for r in records),
                refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records))
            for key, value in actual.items():
                error = abs(value - state['score'][key])
                maximum = max(maximum, error)
                if error > EPS:
                    raise ValueError('independent state amount differs: ' + key)
            if len(routes) != state['score']['used_vehicles']:
                raise ValueError('independent vehicle count differs')
    proof = dict(status='PASS_REQUIRED_STATES', required_states=len(states),
        independent_route_recomputations=limits.count['independent_route_recomputations'],
        elapsed_s=time.perf_counter() - start, max_absolute_error=maximum,
        includes=['all_initial', 'all_counted_incumbents', 'all_final', 'all_fixed32_complete_candidates'],
        wall_nonaccepted_candidates='saved; not claimed as post-audited',
        state_sources=[dict(case=s['case'], sources=s['sources']) for s in states])
    save(out / 'independent_verification.json', proof)
    return proof


def run(plan, policy, out):
    from experiment_scope import Scope, restricted_scope
    import psutil
    validate(plan, policy)
    begin = time.perf_counter()
    deadline = begin + 13500
    quota = Quota()
    results = []
    telemetry = None
    def progress(phase, **data):
        row = dict(phase=phase, elapsed_s=time.perf_counter() - begin,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **data)
        with (out / 'progress.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(row) + '\n')
            f.flush()
        print(json.dumps(row), flush=True)
    try:
        resource = resource_probe(plan['runtime']['cpu'], plan['runtime']['gpu_index'], out)
        resource['passed'] = (resource_admitted(resource) and resource['gpu_uuid'] == plan['runtime']['gpu_uuid']
                              and '5090' in resource['gpu_name'])
        save(out / 'resource_admission.json', resource)
        if not resource['passed']:
            save(out / 'completion.json', dict(status='WAITING_RESOURCE', completed_cells=0, retry=False))
            return
        telemetry = Telemetry(plan['runtime']['cpu'], plan['runtime']['gpu_index'], out)
        telemetry.thread.start()
        with restricted_scope(Scope.from_dict(policy)):
            with protection(300, deadline):
                progress('load_JIT_one_warmup_begin')
                start = time.perf_counter()
                parameters = prepare_models(read(plan['parameters_path']))
                import jax
                from profit_core import ProfitTask, partial_batch, digest
                from profit_neural import load_checkpoint, CompiledPredictor, predict
                jax.config.update('jax_default_matmul_precision', 'highest')
                cp = plan['checkpoint']
                if digest(Path(cp['remote_directory']) / 'checkpoint.json') != cp['metadata_sha256']:
                    raise ValueError('fixed checkpoint metadata changed')
                trainer, metadata = load_checkpoint(Path(cp['remote_directory']))
                if trainer.steps != 1440 or metadata['model']['seed'] != 2000 or metadata['files'] != cp['files']:
                    raise ValueError('f0_r0 final checkpoint identity changed')
                predictor = CompiledPredictor(trainer.model)
                warm = plan['warmup_context']
                task = ProfitTask(warm['case'], fold=0, role='train')
                meter = Meter()
                with ExitStack() as stack:
                    instrument(task, quota, meter, stack)
                    batch, _ = partial_batch(task, warm['before_routes'], warm['removed'], 'maskco_base')
                    quota.forward()
                    predict(predictor, batch)
                save(out / 'load_and_warmup.json', dict(seconds=time.perf_counter()-start,
                    warmup_forwards=1, search_forwards_remaining=59999, context=warm['id'],
                    optimizer_updates=0, fits=0, weights_read_only=True,
                    checkpoint=cp, dependency_versions={n: importlib.metadata.version(n)
                        for n in ('jax', 'jaxlib', 'numpy', 'flax', 'optax', 'psutil')},
                    backend=jax.default_backend(), resource=resource, setup_counts=dict(meter.count)))
                del trainer, task, batch
                progress('load_JIT_one_warmup_complete')
            (out / 'cells').mkdir()
            (out / 'candidates').mkdir()
            (out / 'diagnostics').mkdir()
            for cell in plan['cells']:
                telemetry.check()
                progress('cell_begin', id=cell['id'])
                with protection(210 if cell['regime'] == 'fixed32' else 90, deadline):
                    result = solve(cell, predictor, parameters.get((cell['case'], cell['arm'])), quota, out)
                progress('cell_end', id=cell['id'], status=result['status'],
                    completed=result['completed_reconstructions_in_budget'], U=result['final']['net_benefit_U'] if result['final'] else None)
                if (result['failure'] or not result['selected_incumbent_in_budget'] or
                    (cell['regime'] == 'fixed32' and result['completed_reconstructions_in_budget'] != 32)):
                    raise RuntimeError('main cell incomplete or failed: ' + cell['id'])
                results.append(result)
            progress('independent_postprocess_begin')
            with protection(1200, deadline):
                audit = postprocess(results, quota, out)
            telemetry.close()
            telemetry = None
            tree_affinity(plan['runtime']['cpu'], psutil.Process())
            aggregate = summary(results, audit['status'] == 'PASS_REQUIRED_STATES', True)
            save(out / 'RESULTS.json', aggregate)
            save(out / 'completion.json', dict(status=aggregate['status'], decision=aggregate['decision'],
                completed_cells=len(results), total_measured_s=time.perf_counter()-begin,
                forward_attempts=quota.forwards, search_forwards=quota.forwards-1,
                online_route_requests=quota.online, all_route_requests=quota.total,
                quota=quota.snapshot(),
                optimizer_updates=0, fits=0, validation_added=0, no_auto_next_stage=True))
            progress('completed', decision=aggregate['decision'])
    except BaseException as exc:
        (out / 'failure.log').write_text(traceback.format_exc(), encoding='utf-8')
        save(out / 'completion.json', dict(status='NOT_COMPLETE', completed_cells=len(results),
            error=type(exc).__name__ + ': ' + str(exc), total_measured_s=time.perf_counter()-begin,
            forward_attempts=quota.forwards, online_route_requests=quota.online,
            all_route_requests=quota.total, missing=[c['id'] for c in plan['cells'] if c['id'] not in {r['id'] for r in results}],
            quota=quota.snapshot(), first_failure=quota.first_failure or type(exc).__name__ + ': ' + str(exc),
            retry=False))
        raise
    finally:
        if telemetry is not None:
            telemetry.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--execution', type=Path, required=True)
    p.add_argument('--scope', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    plan, policy = read(args.execution), read(args.scope)
    validate(plan, policy)
    bind_cpu(plan['runtime']['cpu'])
    args.out.mkdir(parents=True, exist_ok=False)
    with protection(13500, time.perf_counter() + 13500):
        run(plan, policy, args.out)


if __name__ == '__main__':
    main()
