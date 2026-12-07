"""Isolated H/D/E reconstruction study; execution requires a separate authorization."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import copy
import csv
import datetime as dt
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT, validate_layout
from economic_shortlist_phaseA import propagate_fixed_departure, rank

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('H', 'D', 'E')
EPS = 1e-7


class Deadline(Exception):
    pass


def frozen_routes(routes):
    return tuple(tuple(int(i) for i in route) for route in routes)


class Meter:
    """Inclusive envelopes: route calls nest in repair, features and audits."""
    def __init__(self, now=time.perf_counter):
        self.now = now
        self.counts = Counter()
        self.seconds = defaultdict(float)
        self.role = 'unclassified'

    @contextmanager
    def timing(self, name):
        start = self.now()
        try:
            yield
        finally:
            self.seconds[name] += self.now() - start

    @contextmanager
    def route_role(self, name):
        previous, self.role = self.role, name
        try:
            yield
        finally:
            self.role = previous

    def instrument(self, task):
        cached = task.route

        # The online initializer also makes direct model calls outside the task cache.
        model = getattr(task, 'model', None)
        if model is not None:
            original = model.route

            def direct(nodes, *args, **kwargs):
                self.counts['direct_model_route_requests'] += 1
                self.counts['total_route_requests'] += 1
                with self.timing('direct_model_route_envelope_nested_s'):
                    return original(tuple(nodes), *args, **kwargs)

            model.route = direct

        def route(nodes):
            before = cached.cache_info()
            self.counts['route_requests'] += 1
            self.counts['total_route_requests'] += 1
            self.counts['route_requests_' + self.role] += 1
            with self.timing('route_call_envelope_nested_s'):
                value = cached(tuple(nodes))
            hit = cached.cache_info().hits > before.hits
            self.counts['route_cache_hits' if hit else 'route_cache_misses'] += 1
            return value

        task.route = route
        return cached


class PositionIndex:
    """One immutable partial state, rebuilt after every inserted customer."""
    def __init__(self, routes, fits, priorities, oracle, check, meter):
        self.routes = frozen_routes(routes)
        self.fits, self.priorities, self.oracle = fits, priorities, oracle
        self.check, self.meter = check, meter
        self.edges = [(rid, pos, a, b) for rid, route in enumerate(self.routes)
                      for pos, (a, b) in enumerate(zip((0,) + route, route + (0,)))]

    def options(self, customer):
        self.check()
        meter = self.meter
        with meter.timing('capacity_index_nested_s'):
            entries = [edge for edge in self.edges if self.fits(customer, edge[0])]
        meter.counts['ranked_positions'] += len(entries)
        with meter.timing('score_sort_nested_s'):
            values = self.priorities(customer, entries)
            if len(values) != len(entries):
                raise ValueError('one priority per capacity-admitted position required')
            order = rank(entries, values)
        self.check()
        choices = []
        for index in order[:8]:
            self.check()
            rid, pos, _, _ = entries[index]
            old = self.routes[rid]
            new = old[:pos] + (customer,) + old[pos:]
            meter.counts['top8_position_requests'] += 1
            with meter.route_role('exact_position'):
                score = self.oracle(new)
            self.check()
            if score.feasible:
                with meter.route_role('old_route_baseline'):
                    base = self.oracle(old)
                self.check()
                choices.append((score.net_benefit - base.net_benefit, rid, pos, new))
        self.check()
        meter.counts['singleton_requests'] += 1
        with meter.route_role('singleton'):
            single = self.oracle((customer,))
        self.check()
        if single.feasible and len(self.routes) < 100:
            choices.append((single.net_benefit, len(self.routes), 0, (customer,)))
        choices.sort(key=lambda item: (-item[0], item[1], item[2]))
        return choices


def make_index(task, routes, arm, heat, check, meter):
    if arm not in ARMS:
        raise ValueError('unknown ranking arm')
    rows, dist = task.ins['nodes'], task.ins['distance']
    with meter.timing('capacity_index_nested_s'):
        loads = [sum(rows[i][3] for i in route) for route in routes]
    bases = []
    if arm == 'E':
        with meter.timing('E_baseline_summary_nested_s'), meter.route_role('E_baseline_summary'):
            for route in routes:
                check()
                score = task.route(route)
                check()
                if not score.feasible:
                    raise ValueError('infeasible visible partial route')
                bases.append(score)

    def priorities(customer, entries):
        check()
        if arm == 'H':
            return [float(heat[a, customer] + heat[customer, b] - heat[a, b])
                    for _, _, a, b in entries]
        if arm == 'D':
            return [-(dist[a][customer] + dist[customer][b] - dist[a][b])
                    for _, _, a, b in entries]
        result = []
        for rid, pos, _, _ in entries:
            check()
            result.append(propagate_fixed_departure(
                routes[rid], customer, pos, bases[rid], rows, dist,
                task.c['routing']['speed_km_per_min'], task.model.price,
                task.model.rate, task.model.cold, task.c['money']['distance_U_per_km']))
        return result

    return PositionIndex(routes, lambda customer, rid: loads[rid] + rows[customer][3] <= 20000,
                         priorities, task.route, check, meter)


def reconstruct(partial, removed, index_factory, check, meter):
    routes = list(frozen_routes(partial))
    pending = sorted(removed)
    while pending:
        check()
        index = index_factory(tuple(routes))
        meter.counts['repair_indices'] += 1
        decisions = []
        for customer in pending:
            check()
            choices = index.options(customer)
            if not choices:
                raise ValueError('no feasible shortlisted/singleton insertion')
            priority = choices[0][0] - choices[1][0] if len(choices) > 1 else choices[0][0]
            decisions.append((priority, -customer, customer, choices[0]))
        check()
        _, _, customer, (_, rid, _, new) = max(decisions)
        if rid == len(routes):
            routes.append(tuple(new))
        else:
            routes[rid] = tuple(new)
        pending.remove(customer)
        meter.counts['inserted_customers'] += 1
    return frozen_routes(routes)


class Incumbents:
    def __init__(self, seconds, regime, now, start):
        self.seconds, self.regime, self.now, self.start = seconds, regime, now, start
        self.events = []
        self.rejected_late = 0

    def elapsed(self):
        return self.now() - self.start

    def offer(self, routes, score, audit, iteration):
        if not math.isfinite(score['net_benefit_U']):
            raise ValueError('nonfinite candidate benefit')
        if self.events and score['net_benefit_U'] <= self.events[-1]['score']['net_benefit_U'] + EPS:
            return False
        if self.elapsed() > self.seconds:
            self.rejected_late += 1
            return False
        verified = audit(routes)
        if not verified.get('independently_audited'):
            raise ValueError('completed independent audit required')
        if not math.isfinite(verified['net_benefit_U']):
            raise ValueError('nonfinite audited benefit')
        if abs(verified['net_benefit_U'] - score['net_benefit_U']) > EPS:
            raise ValueError('candidate versus audit benefit mismatch')
        completed = self.elapsed()
        if completed > self.seconds:
            self.rejected_late += 1
            return False
        self.events.append(dict(iteration=iteration, elapsed_s=completed,
                                routes=frozen_routes(routes), score=copy.deepcopy(verified)))
        return True

    def endpoints(self):
        result = {}
        for endpoint in (1, 10, 60):
            eligible = [e for e in self.events if e['elapsed_s'] <= endpoint]
            requested = self.regime == 'wall60'
            result[str(endpoint)] = dict(status='NOT_REQUESTED' if not requested else
                                         'VALID' if eligible else 'NO_VALID_INCUMBENT',
                                         incumbent=copy.deepcopy(eligible[-1]) if requested and eligible else None)
        return result


def solve_cell(cell, task_factory, provider, removal_stream, emit, *, now=time.perf_counter,
               index_builder=make_index, health=lambda: None):
    """Dependencies are supplied so the state/clock contract is testable without data."""
    provider.sync()
    start = now()
    meter = Meter(now)
    clock = Incumbents(float(cell['seconds']), cell['regime'], now, start)

    def check():
        health()
        if clock.elapsed() >= clock.seconds:
            raise Deadline()

    # Task construction (including instance loading) belongs to the online clock.
    with meter.timing('instance_prepare_s'):
        task = task_factory()
        cached = meter.instrument(task)
    with meter.timing('initialization_s'), meter.route_role('initialization'):
        routes = frozen_routes(task.initial())
        initial = task.evaluate(routes)
        with meter.timing('accept_audit_nested_s'):
            clock.offer(routes, initial, lambda r: task.evaluate(r, audit=True), 0)
    if not clock.events:
        raise TimeoutError('initial solution not independently admitted within core budget')
    initial_time = clock.elapsed()
    emit(dict(kind='initial', routes=routes, score=initial, completed_s=initial_time))
    attempts = 0
    complete = 0
    status = 'COMPLETE'
    try:
        for iteration in range(1, int(cell['complete_reconstruction_limit']) + 1):
            check()
            removed = tuple(int(i) for i in next(removal_stream))
            if len(removed) != 10 or len(set(removed)) != 10 or not set(removed) <= set(range(1, 101)):
                raise ValueError('exactly ten original distinct customer masks required')
            attempts += 1
            with meter.timing('reconstruction_inclusive_s'):
                check()
                heat = provider.forward(task, routes, removed, cell['arm'], meter)
                check()
                partial = tuple(part for r in routes if (part := tuple(i for i in r if i not in removed)))
                with meter.timing('repair_inclusive_nested_s'):
                    candidate = reconstruct(partial, removed,
                                            lambda state: index_builder(task, state, cell['arm'], heat, check, meter),
                                            check, meter)
                    with meter.route_role('repair_terminal_evaluate'), meter.timing('repair_terminal_evaluate_nested_s'):
                        task.evaluate(candidate)
                check()
                with meter.route_role('terminal_evaluate'), meter.timing('terminal_evaluate_nested_s'):
                    score = task.evaluate(candidate)
                complete += 1
                audited = False
                audit_times = dict(started_s=None, completed_s=None)

                def audit(value):
                    nonlocal audited
                    audit_times['started_s'] = clock.elapsed()
                    with meter.route_role('accept_audit'), meter.timing('accept_audit_nested_s'):
                        result = task.evaluate(value, audit=True)
                    audited = True
                    audit_times['completed_s'] = clock.elapsed()
                    return result

                accepted = clock.offer(candidate, score, audit, iteration)
                if accepted:
                    routes = frozen_routes(candidate)
                # Persist all completed reconstructions, including late/non-improving ones.
                emit(dict(kind='candidate', iteration=iteration, removed=removed, routes=candidate,
                          score=score, accepted=accepted, independently_audited_online=audited,
                          acceptance_audit=audit_times,
                          incumbent_admission_s=clock.events[-1]['elapsed_s'] if accepted else None,
                          completed_s=clock.elapsed(), in_budget=clock.elapsed() <= clock.seconds))
            if cell['regime'] == 'fixed32' and complete == 32:
                if clock.elapsed() > clock.seconds:
                    status = 'FIXED32_TIMEOUT'
                break
    except Deadline:
        status = 'FIXED32_TIMEOUT' if cell['regime'] == 'fixed32' else 'COMPLETE'
    if cell['regime'] == 'fixed32' and complete != 32:
        status = 'FIXED32_TIMEOUT'
    health()
    search_end = clock.elapsed()
    best = clock.events[-1]
    # Closing audit cannot change credited endpoints or the selected best solution.
    with meter.timing('closing_audit_s'), meter.route_role('closing_audit'):
        closing_score = task.evaluate(best['routes'], audit=True)
    if abs(closing_score['net_benefit_U'] - best['score']['net_benefit_U']) > EPS:
        raise ValueError('closing audit disagrees with credited incumbent')
    result = dict(unit_id=cell['unit_id'], cell=cell, status=status, initial=initial,
                  routes=best['routes'], final=best['score'], incumbents=clock.events,
                  anytime=clock.endpoints(), attempts=attempts, complete_reconstructions=complete,
                  improvements=len(clock.events) - 1, counts=dict(meter.counts), seconds=dict(meter.seconds),
                  timing=dict(core_limit_s=clock.seconds, initialization_completed_s=initial_time,
                              search_finished_s=search_end, total_measured_s=clock.elapsed(),
                              overrun_s=max(0., search_end - clock.seconds),
                              rejected_late_candidates=clock.rejected_late,
                              gpu_sync_before_clock=True),
                  route_cache=dict(cached.cache_info()._asdict()),
                  timing_hierarchy='reconstruction includes features, forward, repair, terminal evaluation, admission audit and trajectory export; repair includes capacity/index, E summaries, scoring and exact route calls; do not add nested envelopes',
                  route_count_scope='route_requests counts all cached task-interface requests, including hits; direct_model_route_requests additionally captures uncached initializer calls; total_route_requests is their sum',
                  pure_device_and_transfer_exclusive_s=None, validation_added=0, formal_test=False)
    distance = result['final'].get('distance_km')
    result['cost_decomposition'] = dict(
        quality_loss_value_U=result['final'].get('quality_loss_value_U'),
        distance_cost_U=distance * task.c['money']['distance_U_per_km'] if distance is not None else None,
        refrigeration_cost_U=result['final'].get('refrigeration_cost_U'),
        equivalent_loss_cost_U=result['final'].get('equivalent_loss_cost_U'),
        used_vehicles=result['final'].get('used_vehicles'), minimum_quality=result['final'].get('minimum_quality'))
    if status != 'COMPLETE':
        result['failure'] = 'fixed32 did not finish 32 complete reconstructions within 180 seconds'
    return result


class Predictor:
    def __init__(self, compiled):
        self.compiled = compiled

    def sync(self):
        import jax
        jax.block_until_ready(self.compiled.state)

    def forward(self, task, routes, removed, arm, meter):
        from profit_core import partial_batch
        from profit_neural import predict
        from experiment_scope import require_operation
        import numpy as np
        with meter.timing('features_inclusive_nested_s'), meter.route_role('features'):
            batch, _ = partial_batch(task, routes, removed, 'maskco_base')
            inputs = {k: batch[k] for k in ('features', 'adjacency', 'timestep')}
        require_operation('infer')
        meter.counts['forward_attempts'] += 1
        with meter.timing('forward_transfer_sync_nested_s'):
            logits = predict(self.compiled, inputs)
        meter.counts['forward_completions'] += 1
        if arm != 'H':
            return None
        with meter.timing('H_logprob_nested_s'):
            shifted = logits - logits.max(axis=1, keepdims=True)
            return shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))


def validate_execution(plan, scope_data):
    """Reject unapproved drafts before resource probes, model imports or data I/O."""
    if plan.get('status') != 'AUTHORIZED_PHASE_B_ONCE' or plan.get('execution_authorized') is not True:
        raise PermissionError('phaseB execution has not been explicitly authorized')
    from experiment_scope import Scope
    scope = Scope.from_dict(scope_data)
    expected = frozenset((0, 'train', c) for c in CASES)
    if scope.allowed != expected or scope.operations != frozenset(('initialize', 'warmup', 'infer', 'search')):
        raise ValueError('phaseB requires only the four fold0 train cases and fixed operations')
    cells = plan['cells']
    expected_cells = {(c, s, a, r) for c in CASES for s in (1000, 1001) for a in ARMS for r in ('fixed32', 'wall60')}
    observed = [(c['case'], c['search_seed'], c['arm'], c['regime']) for c in cells]
    if len(cells) != 48 or set(observed) != expected_cells:
        raise ValueError('the fixed 48-cell matrix is required exactly once')
    sequence = []
    for block, (case, seed) in enumerate((c, s) for c in CASES for s in (1000, 1001)):
        regimes = ('fixed32', 'wall60') if block % 2 == 0 else ('wall60', 'fixed32')
        arm_order = ('HDE', 'DEH', 'EHD', 'HED', 'EDH', 'DHE', 'HDE', 'DEH')[block]
        sequence.extend((case, seed, arm, regime) for regime in regimes for arm in arm_order)
    if observed != sequence:
        raise ValueError('the preregistered block/arm/regime order changed')
    for cell in cells:
        if cell['fold'] != 0 or cell['role'] != 'train':
            raise ValueError('phaseB case role outside training scope')
        expected_limit = 32 if cell['regime'] == 'fixed32' else 1000000
        if cell['seconds'] != (180 if cell['regime'] == 'fixed32' else 60) or cell['complete_reconstruction_limit'] != expected_limit:
            raise ValueError('phaseB core limits changed')
    if plan['main_budget_unchanged'] != [16, 5, 4, 4] or plan['formal_test'] or plan['new_validation_access']:
        raise ValueError('closed budget or formal boundary changed')
    return scope


def bind_cpu(cpu):
    if type(cpu) is not int:
        raise ValueError('a specific admitted logical CPU is required')
    os.sched_setaffinity(0, {cpu})
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        os.environ[name] = '1'


def tree_affinity(cpu, process):
    members = [process] + process.children(recursive=True)
    observed = []
    for member in members:
        affinity = member.cpu_affinity()
        observed.append(dict(pid=member.pid, affinity=affinity))
        if affinity != [cpu]:
            raise RuntimeError('owned process-tree affinity outside the registered single CPU')
    return observed


def bound_command(command, cpu, *, popen=subprocess.Popen):
    if os.sched_getaffinity(0) != {cpu}:
        raise RuntimeError('parent must be single-CPU bound before child creation')
    # Linux exec inherits the parent's CPU mask, including the taskset wrapper.
    child = popen(['taskset', '-c', str(cpu), *command], stdout=subprocess.PIPE,
                  stderr=subprocess.PIPE, text=True, env=dict(os.environ))
    try:
        stdout, stderr = child.communicate(timeout=10)
    except BaseException:
        child.kill()
        child.communicate()
        raise
    if child.returncode:
        raise RuntimeError('owned resource command failed: ' + stderr)
    return stdout


def resource_probe(cpu, gpu, directory):
    import psutil
    output = bound_command(['nvidia-smi', '--query-gpu=index,uuid,name,memory.free,utilization.gpu',
                            '--format=csv,noheader,nounits'], cpu)
    rows = list(csv.reader(output.splitlines()))
    chosen = next(row for row in rows if int(row[0].strip()) == gpu)
    process = psutil.Process()
    members = tree_affinity(cpu, process)
    return dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(), gpu_index=gpu,
                gpu_uuid=chosen[1].strip(), gpu_name=chosen[2].strip(),
                gpu_free_mib=float(chosen[3]), shared_gpu_utilization_percent=float(chosen[4]),
                available_ram_gib=psutil.virtual_memory().available / 2**30,
                free_disk_gib=psutil.disk_usage(directory).free / 2**30, own_process_tree=members,
                main_process_sampled_rss_mib=process.memory_info().rss / 2**20,
                own_device_memory_peak_mib=None,
                cpu_model=Path('/proc/cpuinfo').read_text().split('model name')[1].splitlines()[0].split(':', 1)[1].strip())


def resource_admitted(snapshot):
    return (snapshot['gpu_free_mib'] >= 5120 and snapshot['available_ram_gib'] >= 4
            and snapshot['free_disk_gib'] >= 5)


class Telemetry:
    def __init__(self, cpu, gpu, out):
        self.cpu, self.gpu, self.out = cpu, gpu, out
        self.stop = threading.Event()
        self.failure = None
        self.thread = threading.Thread(target=self.sample, name='phaseB-resource-sampler', daemon=True)

    def sample(self):
        try:
            with (self.out / 'shared_resources.jsonl').open('x', encoding='utf-8') as f:
                while not self.stop.is_set():
                    value = resource_probe(self.cpu, self.gpu, self.out)
                    f.write(json.dumps(value) + '\n')
                    f.flush()
                    self.stop.wait(5)
        except BaseException as exc:
            self.failure = type(exc).__name__ + ': ' + str(exc)

    def check(self):
        if self.failure:
            raise RuntimeError('resource telemetry/affinity failure: ' + self.failure)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=12)
        if self.thread.is_alive():
            raise RuntimeError('owned telemetry did not finish')
        self.check()


@contextmanager
def protection(seconds, global_deadline):
    remaining = min(seconds, global_deadline - time.perf_counter())
    if remaining <= 0:
        raise TimeoutError('phaseB global protection exhausted')
    previous = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    entered = time.perf_counter()

    def timeout(*_):
        raise TimeoutError('phaseB protected stage exceeded its limit')

    signal.signal(signal.SIGALRM, timeout)
    signal.setitimer(signal.ITIMER_REAL, remaining)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if previous_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, max(1e-6, previous_timer[0] - (time.perf_counter() - entered)), previous_timer[1])


def save(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def independent_postprocess(plan, out):
    """Read saved complete states after search; never return labels to a solver."""
    from profit_core import ProfitTask
    from economic_shortlist_phaseA import independent_route
    limits = Meter()
    limits.start = limits.now()

    def request(name):
        limits.counts[name] += 1

    limits.request = request
    limits.count = limits.counts
    states = {}
    max_error = 0.
    with (out / 'independent_routes.jsonl').open('x', encoding='utf-8') as log:
        for cell in plan['cells']:
            task = ProfitTask(cell['case'], fold=0, role='train', **plan['condition'])
            paths = [out / 'cells' / (cell['unit_id'] + '.jsonl')]
            saved = json.loads((out / 'cells' / (cell['unit_id'] + '.json')).read_text())
            records = []
            for path in paths:
                with path.open(encoding='utf-8') as f:
                    records.extend(json.loads(line) for line in f)
            records.extend(dict(routes=x['routes'], score=x['score']) for x in saved['incumbents'])
            for record in records:
                routes = frozen_routes(record['routes'])
                key = (cell['case'], routes)
                if sorted(i for r in routes for i in r) != list(range(1, 101)):
                    raise ValueError('independent complete-state coverage mismatch')
                if key in states:
                    for name, value in states[key].items():
                        error = abs(value - record['score'][name])
                        if error > EPS:
                            raise ValueError('repeated state report differs from independent result')
                        max_error = max(max_error, error)
                    continue
                actual = task.evaluate(routes, audit=True)
                independent_scores = []
                for rid, route in enumerate(routes):
                    score, error = independent_route(task, route, task.route(route), limits, log,
                                                     [cell['unit_id'], len(states), rid])
                    max_error = max(max_error, error)
                    independent_scores.append(score)
                components = dict((
                    ('net_benefit_U', math.fsum(x['net_benefit'] for x in independent_scores)),
                    ('quality_loss_value_U', math.fsum(x['quality_loss_value'] for x in independent_scores)),
                    ('distance_km', math.fsum(x['distance'] for x in independent_scores)),
                    ('refrigeration_cost_U', math.fsum(x['refrigeration_cost'] for x in independent_scores)),
                    ('minimum_quality', min(x['min_quality'] for x in independent_scores)),
                    ('used_vehicles', len(routes)),
                    ('equivalent_loss_cost_U', math.fsum(x['quality_loss_value'] + task.c['money']['distance_U_per_km'] * x['distance'] + x['refrigeration_cost'] for x in independent_scores))))
                for name, value in components.items():
                    error = max(abs(value - actual[name]), abs(value - record['score'][name]))
                    if error > EPS:
                        raise ValueError('independent full-solution component mismatch: ' + name)
                    max_error = max(max_error, error)
                states[key] = components
    return dict(status='PASS_ALL_RETAINED_COMPLETE_STATES', unique_states=len(states),
                max_absolute_error=max_error, counts=dict(limits.counts), seconds=dict(limits.seconds))


def summarize(results, audit, resource_compliant):
    keys = {(r['cell']['case'], r['cell']['search_seed'], r['cell']['arm'], r['cell']['regime']) for r in results}
    expected = {(c, s, a, g) for c in CASES for s in (1000, 1001) for a in ARMS for g in ('fixed32', 'wall60')}
    if keys != expected or len(results) != 48 or any(r['status'] != 'COMPLETE' for r in results):
        return dict(status='NOT_COMPLETE', decision='STOP_NO_RETRY', primary_mean_E_minus_H_U=None)
    values = {(r['cell']['case'], r['cell']['search_seed'], r['cell']['arm'], r['cell']['regime']): r['final']['net_benefit_U'] for r in results}
    differences = {}
    for regime, reference in [('fixed32', 'H'), ('wall60', 'H'), ('wall60', 'D')]:
        per_case = {case: math.fsum(values[case, seed, 'E', regime] - values[case, seed, reference, regime]
                                   for seed in (1000, 1001)) / 2 for case in CASES}
        differences[regime + '_E_minus_' + reference] = dict(per_case=per_case,
                                                            mean_U=math.fsum(per_case.values()) / 4)
    wall = differences['wall60_E_minus_H']
    gates = dict(complete_audited_and_scope_resource_compliant=bool(audit and resource_compliant),
                 fixed32_E_minus_H_ge_0=differences['fixed32_E_minus_H']['mean_U'] >= 0,
                 wall60_E_minus_H_gt_1=wall['mean_U'] > 1,
                 wall60_positive_cases_ge_3=sum(v > 0 for v in wall['per_case'].values()) >= 3,
                 wall60_E_minus_D_gt_0=differences['wall60_E_minus_D']['mean_U'] > 0)
    by_key = {(r['cell']['case'], r['cell']['search_seed'], r['cell']['arm'], r['cell']['regime']): r for r in results}
    paired_rows = []
    for regime in ('fixed32', 'wall60'):
        for case in CASES:
            for seed in (1000, 1001):
                candidate = by_key[case, seed, 'E', regime]
                for reference in ('H', 'D'):
                    control = by_key[case, seed, reference, regime]
                    row = dict(case=case, search_seed=seed, regime=regime, reference=reference,
                               delta_U=candidate['final']['net_benefit_U'] - control['final']['net_benefit_U'])
                    for key in ('quality_loss_value_U', 'distance_cost_U', 'refrigeration_cost_U',
                                'equivalent_loss_cost_U', 'used_vehicles', 'minimum_quality'):
                        ca = candidate.get('cost_decomposition', {}).get(key)
                        co = control.get('cost_decomposition', {}).get(key)
                        row['delta_' + key] = ca - co if ca is not None and co is not None else None
                    loss = control['final'].get('equivalent_loss_cost_U')
                    other = candidate['final'].get('equivalent_loss_cost_U')
                    row['equivalent_loss_reduction_fraction'] = (loss - other) / loss if loss and loss > 0 and other is not None else None
                    paired_rows.append(row)
    anytime = {}
    for arm in ARMS:
        anytime[arm] = {}
        for endpoint in ('1', '10', '60'):
            endvalues = [by_key[case, seed, arm, 'wall60'].get('anytime', {}).get(endpoint, {}).get('incumbent')
                         for case in CASES for seed in (1000, 1001)]
            anytime[arm][endpoint] = dict(valid_units=sum(v is not None for v in endvalues), expected_units=8,
                mean_U=math.fsum(v['score']['net_benefit_U'] for v in endvalues) / 8 if all(v is not None for v in endvalues) else None)
    return dict(status='COMPLETE', primary_mean_E_minus_H_U=wall['mean_U'], differences=differences,
                paired_case_seed_differences=paired_rows, wall60_anytime=anytime,
                gates=gates, decision='WORTH_PROPOSING_FURTHER_VALIDATION' if all(gates.values()) else 'STOP_PHASE_B_RULE',
                validation_authorized=False, validation_added=0, formal_test=False)


def _execute(plan, scope, out, global_start):
    cpu, gpu = plan['runtime']['logical_cpu'], plan['runtime']['gpu_index']
    bind_cpu(cpu)
    if type(gpu) is not int:
        raise ValueError('one explicitly selected GPU required')
    global_deadline = global_start + 9000
    out.mkdir(parents=True, exist_ok=False)
    telemetry = None
    results = []
    started = []
    phases = {}
    try:
        with protection(120, global_deadline):
            validate_layout()
            resource = resource_probe(cpu, gpu, out)
            save(out / 'resource_admission.json', resource)
            if not resource_admitted(resource):
                save(out / 'completion.json', dict(status='WAITING_RESOURCE', started_units=0,
                                                    remaining=[c['unit_id'] for c in plan['cells']], polling=False))
                return
        phases['preflight_s'] = time.perf_counter() - global_start
        os.environ['JAX_PLATFORMS'] = 'cuda'
        os.environ['CUDA_VISIBLE_DEVICES'] = str(gpu)
        os.environ['XLA_PYTHON_CLIENT_PREALLOCATE'] = 'false'
        os.environ['XLA_PYTHON_CLIENT_MEM_FRACTION'] = '0.125'
        telemetry = Telemetry(cpu, gpu, out)
        telemetry.thread.start()
        from experiment_scope import restricted_scope, require_operation
        with restricted_scope(scope):
            loading = time.perf_counter()
            with protection(600, global_deadline):
                import jax
                import numpy as np
                import importlib.metadata as md
                from profit_core import ProfitTask, partial_batch
                from profit_neural import load_checkpoint, CompiledPredictor, predict
                jax.config.update('jax_default_matmul_precision', 'highest')
                trainer, metadata = load_checkpoint(Path(plan['checkpoint']['path']))
                if trainer.steps != 1440 or metadata['model']['variant'] != 'maskco_base':
                    raise ValueError('phaseA checkpoint identity/step mismatch')
                if metadata['files'] != {k: v for k, v in plan['checkpoint']['sha256'].items() if k != 'checkpoint.json'}:
                    raise ValueError('phaseA checkpoint file identity mismatch')
                provider = Predictor(CompiledPredictor(trainer.model))
                warm = plan['warmup_context']
                warm_task = ProfitTask(warm['case'], fold=0, role='train', **plan['condition'])
                batch, _ = partial_batch(warm_task, frozen_routes(warm['before_routes']), warm['removed'], 'maskco_base')
                require_operation('warmup')
                require_operation('infer')
                predict(provider.compiled, {k: batch[k] for k in ('features', 'adjacency', 'timestep')})
                provider.sync()
                del warm_task, batch
                save(out / 'identity.json', dict(checkpoint=plan['checkpoint'], steps=1440, optimizer_updates=0,
                                                warmup_forwards=1, warmup_context_id=warm['id'],
                                                inference_precision='highest', cpu=cpu, gpu=resource,
                                                versions={x: md.version(x) for x in ('jax','jaxlib','flax','optax','numpy','psutil')}))
            phases['loading_JIT_one_warmup_s'] = time.perf_counter() - loading
            (out / 'cells').mkdir()
            closing_used = 0.
            unit_walls = []
            for cell in plan['cells']:
                telemetry.check()
                before = time.perf_counter()
                started_utc = dt.datetime.now(dt.timezone.utc).isoformat()
                started.append(cell['unit_id'])
                with protection(cell['seconds'] + 720 - closing_used, global_deadline):
                    rng = np.random.default_rng(cell['search_seed'])
                    removals = (rng.choice(np.arange(1, 101), 10, replace=False) for _ in range(cell['complete_reconstruction_limit']))
                    with (out / 'cells' / (cell['unit_id'] + '.jsonl')).open('x', encoding='utf-8') as stream:
                        def emit(record):
                            stream.write(json.dumps(record, allow_nan=False) + '\n')
                            stream.flush()
                        require_operation('search')
                        result = solve_cell(cell, lambda: ProfitTask(cell['case'], fold=0, role='train', **plan['condition']),
                                            provider, removals, emit, health=telemetry.check)
                    result['unit_start_utc'] = started_utc
                    save(out / 'cells' / (cell['unit_id'] + '.json'), result)
                process_elapsed = time.perf_counter() - before
                unit_walls.append(process_elapsed)
                result['process_measured_s'] = process_elapsed
                closing_used += max(0., process_elapsed - min(result['timing']['search_finished_s'], cell['seconds']))
                results.append(result)
                with (out / 'cell_lifecycle.jsonl').open('a', encoding='utf-8') as f:
                    f.write(json.dumps(dict(unit_id=cell['unit_id'], start_utc=started_utc,
                                            finished_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                                            process_measured_s=process_elapsed,
                                            cumulative_closing_export_s=closing_used)) + '\n')
                if closing_used > 720 or result['status'] != 'COMPLETE':
                    raise TimeoutError('primary cell failure or closing/export protection exceeded')
                print(json.dumps(dict(unit=cell['unit_id'], completed=len(results), status=result['status'])), flush=True)
            phases['closing_export_allowance_used_s'] = closing_used
            phases['unit_process_inclusive_s'] = math.fsum(unit_walls)
            phases['fixed32_core_s'] = math.fsum(min(r['timing']['search_finished_s'], 180) for r in results if r['cell']['regime'] == 'fixed32')
            phases['wall60_core_s'] = math.fsum(min(r['timing']['search_finished_s'], 60) for r in results if r['cell']['regime'] == 'wall60')
            audit_start = time.perf_counter()
            with protection(900, global_deadline):
                audit = independent_postprocess(plan, out)
                save(out / 'independent_verification.json', audit)
                summary = summarize(results, audit['status'] == 'PASS_ALL_RETAINED_COMPLETE_STATES', True)
            phases['independent_audit_report_s'] = time.perf_counter() - audit_start
        telemetry.close()
        telemetry = None
        phases['other_process_reserve_s'] = (time.perf_counter() - global_start -
            math.fsum(phases[k] for k in ('preflight_s', 'loading_JIT_one_warmup_s', 'unit_process_inclusive_s', 'independent_audit_report_s')))
        if phases['other_process_reserve_s'] > 900:
            raise TimeoutError('other process reserve exceeded')
        summary.update(phases=phases, full_wall_s=time.perf_counter() - global_start,
                       total_completed_cells=len(results), attempts_and_work=[dict(unit_id=r['unit_id'],
                       attempts=r['attempts'], complete=r['complete_reconstructions'], counts=r['counts']) for r in results])
        save(out / 'RESULTS.json', summary)
        save(out / 'completion.json', dict(status='COMPLETE', cells=48, wall_s=time.perf_counter()-global_start))
    except BaseException as exc:
        save(out / 'failure.json', dict(status='NOT_COMPLETE_STOP_NO_RETRY', error=type(exc).__name__ + ': ' + str(exc),
                                       started=started,
                                       completed=[r['unit_id'] for r in results if r['status'] == 'COMPLETE'],
                                       failed=[unit for unit in started if unit not in {r['unit_id'] for r in results if r['status'] == 'COMPLETE'}],
                                       not_started=[c['unit_id'] for c in plan['cells'] if c['unit_id'] not in started],
                                       primary_mean_E_minus_H_U=None, phases=phases,
                                       wall_s=time.perf_counter() - global_start))
        raise
    finally:
        if telemetry is not None:
            telemetry.close()


def run_authorized(plan, scope_data, out):
    start = time.perf_counter()
    scope = validate_execution(plan, scope_data)
    with protection(9000, start + 9000):
        _execute(plan, scope, out, start)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execution', type=Path, required=True)
    parser.add_argument('--scope', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.execution.read_text(encoding='utf-8'))
    # An unapproved draft never reaches the scope reader or any runtime dependency.
    if plan.get('status') != 'AUTHORIZED_PHASE_B_ONCE' or plan.get('execution_authorized') is not True:
        raise PermissionError('phaseB draft is not an execution permission')
    scope = json.loads(args.scope.read_text(encoding='utf-8'))
    run_authorized(plan, scope, args.out)


if __name__ == '__main__':
    main()
