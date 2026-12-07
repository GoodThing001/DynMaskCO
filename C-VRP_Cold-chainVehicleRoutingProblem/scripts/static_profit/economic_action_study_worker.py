"""One authorized frozen-backbone P1 study, with conditionally admitted P2."""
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
from economic_action_runtime import CASES, ARMS, save, run_p1, logprob
from economic_action_readout_quota import PreparedReadoutQuota
from economic_shortlist_phaseB import (resource_probe, resource_admitted, Telemetry,
    protection, bind_cpu, tree_affinity)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def validate(plan, policy):
    from experiment_scope import Scope
    if plan.get('authorization') != 'AUTHORIZED_ECONOMIC_READOUT_P1_CONDITIONAL_P2_ONCE':
        raise ValueError('explicit finite P1/conditional P2 authorization required')
    expected = {(case, seed, regime, arm) for case in CASES for seed in (1004, 1005)
                for regime in ('fixed32', 'wall60') for arm in ARMS}
    observed = [(c['case'], c['seed'], c['regime'], c['arm']) for c in plan['cells']]
    if len(observed) != 64 or set(observed) != expected or [c['id'] for c in plan['cells']] != plan['locked_matrix_order']:
        raise ValueError('the original fixed 64-unit order is required')
    for cell in plan['cells']:
        if (cell['seconds'], cell['iterations']) != ((180, 32) if cell['regime'] == 'fixed32' else (60, 1000000)):
            raise ValueError('core limits changed')
    if plan['resource_request']['online_full_backbone_forwards_including_warmup'] != 100000 or plan['resource_request']['route_requests_online_max'] != 150000000 or plan['resource_request']['route_requests_all_max'] != 152000000:
        raise ValueError('the locked new resource envelope is required')
    if len(plan['contexts']) != 16 or any(len(c['removed']) != 10 for c in plan['contexts']):
        raise ValueError('sixteen original mask10 contexts required')
    for phase, operations in (('P1', {'infer', 'train'}), ('P2', {'initialize', 'infer', 'search', 'warmup'})):
        scope = Scope.from_dict(policy[phase])
        if scope.allowed != frozenset((0, 'train', c) for c in CASES) or scope.operations != frozenset(operations):
            raise ValueError('phase access roles changed')
    if plan['current_budget_unchanged'] != '16/5/4/4' or plan['resource_request']['new_validation_runs'] != 0:
        raise ValueError('validation/formal budget must remain closed')


class ReadoutProvider:
    def __init__(self, arm, bundle, quota, meter):
        self.arm, self.bundle, self.quota, self.meter = arm, bundle, quota, meter

    def sync(self):
        self.bundle['inference'].sync()

    def heatmap(self, task, routes, removed, variant, step):
        from profit_core import partial_batch
        self.quota.require_core()
        with self.meter.timing('neural_input_s'):
            batch, _ = partial_batch(task, routes, removed, variant)
        self.quota.forward()
        self.meter.count['forward_attempts'] += 1
        group = 'R' if task.ins['name'].lower().startswith('rc') else 'RC'
        parameters = None if self.arm == 'B' else self.bundle['heads'][self.arm, group]
        with self.meter.timing('forward_sync_logprob_s'):
            heat = logprob(self.bundle['inference'].forward(batch, parameters))
        self.meter.count['forward_completed'] += 1
        return heat


def solve(cell, bundle, quota, out):
    import action_calibration_mechanism_v2 as retained
    from action_calibration_search import index_class
    # All four arms use the exact B position-score/index code, never a calibration ranker.
    def original_index(original, arm, unused_model, meter):
        return index_class(original, 'B', None, meter)
    with patch.object(retained, 'Provider', ReadoutProvider), patch.object(retained, 'index_class', original_index):
        return retained.solve(cell, bundle, None, quota, out)


def independent_post(results, quota, out):
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    from action_calibration_search import required_states, Meter
    def candidates():
        for file in sorted((out / 'candidates').glob('*.jsonl')):
            with file.open(encoding='utf-8') as stream:
                for line in stream:
                    yield json.loads(line)
    for case in CASES:
        for seed in (1004, 1005):
            for regime in ('fixed32', 'wall60'):
                rows = [r for r in results if (r['case'], r['seed'], r['regime']) == (case, seed, regime)]
                initial = rows[0]['history'][0]['routes']
                prefix = min(len(r['attempts']) for r in rows)
                if any(r['history'][0]['routes'] != initial for r in rows):
                    raise ValueError('shared online initializer mismatch')
                if any([a['removed'] for a in r['attempts'][:prefix]] != [a['removed'] for a in rows[0]['attempts'][:prefix]] for r in rows):
                    raise ValueError('paired removal stream mismatch')
    states = required_states(results, candidates())
    quota.begin_post(); limits = Meter(); limits.count['independent_route_recomputations'] = 0
    def request(name):
        if limits.count['independent_route_recomputations'] >= 800000:
            raise RuntimeError('independent route limit reached')
        quota.route()
    limits.request = request
    tasks = {case: ProfitTask(case, fold=0, role='train') for case in CASES}
    maximum = 0.; started = time.perf_counter()
    with (out / 'independent_routes.jsonl').open('x', encoding='utf-8') as stream:
        for index, state in enumerate(states):
            routes, task = state['routes'], tasks[state['case']]
            if sorted(i for route in routes for i in route) != list(range(1, 101)) or not 0 < len(routes) <= 100:
                raise ValueError('independent coverage/vehicle-count failure')
            records = []
            for rid, route in enumerate(routes):
                quota.route(); score = task.route(tuple(route))
                if not score.feasible:
                    raise ValueError('infeasible required complete state')
                actual, error = independent_route(task, tuple(route), score, limits, stream,
                    dict(state=index, case=state['case'], route=rid))
                records.append(actual); maximum = max(maximum, error)
            actual = dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),
                quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
                distance_km=math.fsum(r['distance'] for r in records),
                refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records))
            for name, value in actual.items():
                error = abs(value - state['score'][name]); maximum = max(maximum, error)
                if error > 1e-7:
                    raise ValueError('independent amount failure: ' + name)
            if len(routes) != state['score']['used_vehicles']:
                raise ValueError('independent vehicle-count mismatch')
    proof = dict(status='PASS_REQUIRED_STATES', required_states=len(states),
        independent_routes=limits.count['independent_route_recomputations'],
        max_absolute_error=maximum, seconds=time.perf_counter()-started,
        includes=['initial', 'all_valid_incumbents', 'final', 'all_fixed32_complete_candidates'],
        wall_nonaccepted='retained but not claimed as post-audited',
        state_sources=[dict(case=s['case'], sources=s['sources']) for s in states])
    save(out / 'independent_verification.json', proof)
    return proof


def p2_summary(results, audit_ok, resource_ok):
    per = {regime: {case: {} for case in CASES} for regime in ('fixed32', 'wall60')}
    complete = len(results) == 64 and all(r.get('final') is not None and not r.get('failure') for r in results)
    for regime in per:
        for case in CASES:
            for arm in ARMS:
                rows = [r for r in results if (r['regime'], r['case'], r['arm']) == (regime, case, arm)]
                per[regime][case][arm] = None if len(rows) != 2 else {
                    **{name: float(np.mean([r['final'][name] for r in rows])) for name in
                       ('net_benefit_U', 'quality_loss_value_U', 'distance_km', 'refrigeration_cost_U', 'used_vehicles')},
                    'completed': float(np.mean([r['completed_reconstructions_in_budget'] for r in rows])),
                    'ranking_s': float(np.mean([r['phase_seconds'].get('feature_summary_score_sort_s', 0.) for r in rows]))}
    if not complete:
        return dict(status='NOT_COMPLETE', per_case=per, primary_delta_U=None)
    aggregate = {regime: {arm: float(np.mean([per[regime][case][arm]['net_benefit_U'] for case in CASES])) for arm in ARMS} for regime in per}
    throughput = {arm: float(np.mean([per['wall60'][c][arm]['completed'] for c in CASES])) for arm in ARMS}
    ranking = {arm: float(np.mean([per['wall60'][c][arm]['ranking_s'] for c in CASES])) for arm in ARMS}
    forward = {}
    for arm in ARMS:
        rows = [r for r in results if r['arm'] == arm and r['regime'] == 'wall60']
        forward[arm] = sum(r['phase_seconds'].get('forward_sync_logprob_s', 0.) for r in rows) / sum(r['counts']['forward_attempts'] for r in rows)
    fixed, wall = aggregate['fixed32'], aggregate['wall60']
    improved = sum(per['wall60'][c]['T']['net_benefit_U'] > per['wall60'][c]['B']['net_benefit_U'] for c in CASES)
    gates = dict(complete_64=True, independent_audit=audit_ok, resources=resource_ok,
        fixed_T_B=fixed['T'] >= fixed['B'], fixed_T_Q=fixed['T'] > fixed['Q'], fixed_T_S=fixed['T'] > fixed['S'],
        wall_T_B=wall['T']-wall['B'] > 1, wall_improved_cases=improved >= 3,
        wall_T_Q=wall['T'] > wall['Q'], wall_T_S=wall['T'] > wall['S'],
        throughput=throughput['T'] >= .9*throughput['B'], ranking_cost=ranking['T'] <= 1.25*ranking['B'],
        forward_cost=forward['T'] <= 1.10*forward['B'])
    return dict(status='COMPLETE', decision='PASS_TRAIN_MECHANISM_ONLY' if all(gates.values()) else 'STOP_ECONOMIC_ACTION_READOUT_P2_RULE',
        primary_delta_U=wall['T']-wall['B'], gates=gates, aggregate=aggregate, per_case=per,
        throughput=throughput, ranking=ranking, forward_seconds_per_attempt=forward, improved_cases=improved,
        throughput_T_B=throughput['T']/throughput['B'], ranking_T_B=ranking['T']/ranking['B'], forward_T_B=forward['T']/forward['B'])


def progress_recorder(out, begin):
    def progress(phase, **data):
        row = dict(phase=phase, elapsed_s=time.perf_counter()-begin,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **data)
        with (out / 'progress.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row) + '\n'); stream.flush()
        print(json.dumps(row), flush=True)
    return progress


def run(plan, policy, out):
    import psutil
    from experiment_scope import Scope, restricted_scope
    validate(plan, policy)
    begin = time.perf_counter(); deadline = begin + 18000
    bundle = {}; results = []; telemetry = None; stage = 'resource_admission'
    progress = progress_recorder(out, begin)
    try:
        resource = resource_probe(plan['runtime']['cpu'], plan['runtime']['gpu_index'], out)
        passed = resource_admitted(resource) and resource['gpu_uuid'] == plan['runtime']['gpu_uuid'] and '5090' in resource['gpu_name']
        save(out / 'resource_admission.json', dict(resource, passed=passed, single_admission=True))
        if not passed:
            save(out / 'completion.json', dict(status='NOT_COMPLETE', reason='WAITING_RESOURCE', retry=False, P2_started=False))
            return
        telemetry = Telemetry(plan['runtime']['cpu'], plan['runtime']['gpu_index'], out); telemetry.thread.start()
        stage = 'P1'; progress('P1_begin')
        with restricted_scope(Scope.from_dict(policy['P1'])):
            admission = run_p1(plan, bundle, out, deadline, progress)
        telemetry.check(); progress('P1_complete', passed=admission['passed'], macro=admission['macro'])
        save(out / 'dependencies.json', {n: importlib.metadata.version(n) for n in ('jax', 'jaxlib', 'flax', 'optax', 'numpy', 'psutil')})
        if not admission['passed']:
            save(out / 'completion.json', dict(status='COMPLETE_P1_STOP', decision='STOP_ECONOMIC_ACTION_READOUT_P1_RULE',
                P1=admission, P2_started=False, P2_unstarted=[c['id'] for c in plan['cells']],
                full_offline_forwards=bundle.get('offline_forwards', 0), inherited_offline_forwards=16 if 'cache_reuse' in plan else 0, head_updates=3600, heads=6,
                seconds=time.perf_counter()-begin, route_evaluations=0, validation_added=0, retry=False))
            return
        stage = 'P2'; p2 = out / 'P2'; p2.mkdir()
        for name in ('cells', 'candidates', 'diagnostics'):
            (p2 / name).mkdir()
        quota = PreparedReadoutQuota()
        with restricted_scope(Scope.from_dict(policy['P2'])):
            with protection(1200, deadline):
                progress('P2_load_JIT_warmup_begin'); warm_start = time.perf_counter()
                if 'model' not in bundle:
                    from economic_action_cached_p1 import prepare_online
                    prepare_online(plan, bundle, out)
                warm = bundle['caches'][plan['contexts'][0]['id']]['inputs']
                names = ['B'] + [f'{a}_fit_{g}' for g in ('R', 'RC') for a in ('Q', 'T', 'S')]
                parameters = [None] + [bundle['heads'][a, g] for g in ('R', 'RC') for a in ('Q', 'T', 'S')]
                for name, values in zip(names, parameters):
                    quota.forward(); bundle['inference'].forward(warm, values)
                save(p2 / 'warmup.json', dict(models=names, complete_forwards=7, seconds=time.perf_counter()-warm_start,
                    context=plan['contexts'][0]['id'], no_route_evaluations=True))
            for cell in plan['cells']:
                telemetry.check(); progress('cell_begin', id=cell['id'])
                with protection(210 if cell['regime'] == 'fixed32' else 90, deadline):
                    result = solve(cell, bundle, quota, p2)
                if result['failure'] or not result['selected_incumbent_in_budget'] or (cell['regime'] == 'fixed32' and result['completed_reconstructions_in_budget'] != 32):
                    raise RuntimeError('main unit incomplete: ' + cell['id'])
                results.append(result); progress('cell_end', id=cell['id'], completed=len(results))
            stage = 'P2_independent_post'
            with protection(1200, deadline):
                audit = independent_post(results, quota, p2)
            from profit_neural import parameter_digest
            if parameter_digest(bundle['model']) != bundle['digest_before']:
                raise ValueError('frozen backbone/final_norm changed after search')
            telemetry.close(); telemetry = None
            tree_affinity(plan['runtime']['cpu'], psutil.Process())
            summary = p2_summary(results, audit['status'] == 'PASS_REQUIRED_STATES', True)
            save(p2 / 'RESULTS.json', summary)
            save(out / 'completion.json', dict(status=summary['status'], decision=summary['decision'],
                P1_passed=True, P2_started=True, completed_cells=64,
                full_offline_forwards=bundle.get('offline_forwards', 0), inherited_offline_forwards=16 if 'cache_reuse' in plan else 0, head_updates=3600, heads=6,
                online_forwards=quota.forwards, quota=quota.snapshot(),
                seconds=time.perf_counter()-begin, primary_delta_U=summary['primary_delta_U'],
                validation_added=0, no_automatic_next_stage=True))
            progress('completed', decision=summary['decision'])
    except BaseException as exc:
        (out / 'failure.log').write_text(traceback.format_exc(), encoding='utf-8')
        completed_heads = [p.parent.name for p in (out / 'P1/heads').glob('*/metadata.json')]
        save(out / 'completion.json', dict(status='NOT_COMPLETE', stage=stage,
            error=type(exc).__name__+': '+str(exc), completed_heads=completed_heads,
            completed_cells=len(results), full_offline_forwards=bundle.get('offline_forwards', 0),
            missing_cells=[c['id'] for c in plan['cells'] if c['id'] not in {r['id'] for r in results}],
            quota=quota.snapshot() if 'quota' in locals() else None,
            seconds=time.perf_counter()-begin, retry=False))
        raise
    finally:
        if telemetry is not None:
            telemetry.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execution', required=True, type=Path)
    parser.add_argument('--scope', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(); plan, policy = read(args.execution), read(args.scope)
    validate(plan, policy); bind_cpu(plan['runtime']['cpu'])
    args.out.mkdir(parents=True, exist_ok=False)
    with protection(18000, time.perf_counter()+18000):
        run(plan, policy, args.out)


if __name__ == '__main__':
    main()
