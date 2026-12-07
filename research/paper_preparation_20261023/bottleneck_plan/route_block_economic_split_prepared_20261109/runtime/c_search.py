"""Post-acceptance economic Split adapter. No numerical dependencies at import."""
from dataclasses import asdict, dataclass
import datetime as dt
import math
import time
import traceback

from split_core import (EPS, Budget, NecessaryBounds, SplitDeadline, SplitWork,
                        StrictArcProvider, economic_split)


TRIGGER_LIMIT = 8


def new_dispersal_ordinal(before, after):
    return after if after == before + 1 and 1 <= after <= TRIGGER_LIMIT else None


@dataclass(frozen=True)
class OnlineOrigin:
    start: float
    utc: object
    sync_used: bool = False


def anchored_clock_factory(factory, origin):
    """Charge task construction to the clock captured after the pre-solve GPU sync."""
    def create(task, seconds, *, sync=None):
        clock = factory(task, seconds, sync=None)
        clock.start, clock.utc = origin.start, origin.utc
        clock.deadline = origin.start + seconds
        clock.sync_used = origin.sync_used
        return clock
    return create


def run_online_cell(task_factory, provider, variant, *, bindings=None,
                    now=time.perf_counter, **kwargs):
    """Start before task/input construction; loading and JIT must already be finished."""
    bindings = frozen_bindings() if bindings is None else bindings
    provider.sync()
    origin = OnlineOrigin(now(), dt.datetime.now(dt.timezone.utc), sync_used=True)
    try:
        task = task_factory()
        if kwargs['mode'] != 'B' and 'bounds' not in kwargs:
            kwargs['bounds'] = frozen_bounds(task)
        if kwargs['mode'] == 'S_D' and 'distance' not in kwargs:
            kwargs['distance'] = lambda a, b: task.ins['distance'][a][b]
        if kwargs['mode'] in ('T', 'F') and 'distance' not in kwargs:
            kwargs['distance'] = task.ins['distance']
    except Exception:
        kwargs['recorder'].fail(traceback.format_exc(), [], split_count=0,
                               consumption=kwargs['snapshot_consumption']())
        raise
    return run_guided(task, provider, variant, bindings=bindings, now=now,
                      online_origin=origin, **kwargs)


@dataclass(frozen=True)
class Bindings:
    require_search: object
    clock_factory: object
    rng_factory: object
    sample_removed: object
    remove_customers: object
    repair: object
    budget_errors: tuple
    serialize_heatmap: object


def frozen_bindings():
    """Resolve existing operators when a separately authorized caller supplies a task."""
    import numpy as np
    import timed_search
    import profit_search
    from experiment_scope import require_operation
    return Bindings(lambda: require_operation('search'), timed_search.SearchClock,
                    np.random.default_rng,
                    lambda rng, count: tuple(int(i) for i in rng.choice(
                        np.arange(1, 101), size=count, replace=False)),
                    profit_search.remove_customers, profit_search.repair,
                    (profit_search.BudgetExpired,), lambda matrix: matrix.tolist())


def frozen_bounds(task):
    """Parameters and customer services come from the caller's frozen task."""
    return NecessaryBounds({i: row[3] for i, row in enumerate(task.ins['nodes']) if i},
                           {i: row[6] for i, row in enumerate(task.ins['nodes']) if i},
                           task.c['routing']['capacity_kg'], task.model.rate,
                           task.model.minimum, EPS)


class AfterBAccept:
    def __init__(self, mode, task, clock, recorder, *, expected, bounds,
                 distance, snapshot_consumption, serialize_heatmap, now):
        if mode not in ('S_C', 'S_D', 'S_H', 'T', 'F', 'M', 'J'):
            raise ValueError('one fixed Split arm required')
        self.mode, self.task, self.clock, self.recorder = mode, task, clock, recorder
        self.expected, self.bounds, self.distance = expected, bounds, distance
        self.snapshot_consumption = snapshot_consumption
        self.serialize_heatmap, self.now = serialize_heatmap, now
        self.triggered = self.completed = self.accepted = self.timeouts = 0
        self.output_seconds = 0.0
        self.events = []
        self.dispersal_events = []
        self.current_swap_routes = set()

    def summary(self):
        events = []
        for event in self.events:
            summary = {k: v for k, v in event.items() if k not in ('reused_heatmap', 'work')}
            if 'work' in event:
                summary['work'] = {k: v for k, v in event['work'].items() if k != 'records'}
            summary['full_record'] = 'events.jsonl.gz#line=' + str(event['ordinal'])
            events.append(summary)
        return dict(trigger_limit=TRIGGER_LIMIT, triggered=self.triggered,
                    completed=self.completed, accepted=self.accepted,
                    timeouts=self.timeouts, events=events,
                    output_seconds=self.output_seconds, extra_backbone_forwards=0,
                    final_selected_swap_routes=[list(r) for r in sorted(self.current_swap_routes)],
                    final_selected_swaps=len(self.current_swap_routes),
                    dispersal_events=self.dispersal_events)

    def retain(self, routes):
        self.current_swap_routes.intersection_update(tuple(tuple(r) for r in routes))

    def on_accept(self, routes, value, *, source_routes, removed, heatmap, iteration):
        if self.triggered >= TRIGGER_LIMIT:
            return routes, value
        self.triggered += 1
        budget = Budget(self.clock.deadline, self.now)
        work = SplitWork()
        record = dict(origin='SPLIT_AFTER_AUDITED_B', arm=self.mode,
                      ordinal=self.triggered, iteration=iteration, status='STARTED',
                      source_routes=[list(r) for r in source_routes], removed=list(removed),
                      heatmap_origin='B_REPAIR_PRE_SOURCE_STATE_AND_REMOVED_SET',
                      input_routes=[list(r) for r in routes], input_U=value,
                      started_s=self.clock.elapsed(), completed_s=None,
                      accepted=False, candidate_U=None, original_partition_U=None)
        self.events.append(record)
        start = self.now()
        try:
            budget.check()
            if self.mode == 'S_H':
                if heatmap is None:
                    raise ValueError('accepted B repair heatmap unavailable')
                record['reused_heatmap'] = self.serialize_heatmap(heatmap)
                endpoint = lambda a, b: heatmap[a, b]
            elif self.mode == 'S_D':
                endpoint = self.distance
            else:
                endpoint = None
            provider = StrictArcProvider(self.task.route, budget, work)
            if self.mode in ('T', 'F'):
                from swap_split_core import joint_split, after_split
                operation = joint_split if self.mode == 'T' else after_split
                ordered, permutation, result, swap = operation(
                    routes, provider, expected=self.expected, budget=budget,
                    work=work, bounds=self.bounds, distance=self.distance)
                input_original_U = swap['input_original_U']
                record['swap'] = swap
            else:
                ordered, permutation, result = economic_split(
                    routes, 'S_C' if self.mode in ('M', 'J') else self.mode,
                    provider, expected=self.expected, budget=budget,
                    work=work, bounds=self.bounds, endpoint_value=endpoint)
                input_original_U = result.original_value
            if not math.isclose(input_original_U, value, rel_tol=0, abs_tol=EPS):
                raise ValueError('input audited U disagrees with original arc partition')
            record.update(ordered_input_routes=[list(r) for r in ordered],
                          permutation=list(permutation), cuts=list(result.cuts),
                          original_partition_U=input_original_U, dag_U=result.value,
                          candidate_routes=[list(r) for r in result.routes])
            budget.check()
            work.strict_full_evaluations += 1
            before = self.now()
            score = self.task.evaluate(result.routes)['net_benefit_U']
            work.full_evaluation_seconds += self.now() - before
            record['candidate_U'] = score
            if not math.isfinite(score) or score < value - EPS:
                raise ValueError('full evaluation violates finite nondegradation')
            if not math.isclose(score, result.value, rel_tol=0, abs_tol=EPS):
                raise ValueError('DAG/full-state objective mismatch')
            if not budget.completed():
                raise SplitDeadline()
            self.completed += 1
            if score > value + EPS:
                budget.check()
                work.acceptance_audit_offers += 1
                before = self.now()
                accepted = self.clock.offer(result.routes, iteration)
                work.acceptance_audit_seconds += self.now() - before
                if accepted:
                    routes, value = result.routes, score
                    self.accepted += 1
                    self.clock.events[-1]['cause'] = 'SPLIT'
                    if self.mode in ('T', 'F'):
                        retained = self.current_swap_routes.intersection(tuple(tuple(r) for r in routes))
                        self.current_swap_routes = set(retained) | {tuple(r) for r in swap['selected_swap_routes']}
                        self.clock.events[-1]['selected_swaps'] = len(self.current_swap_routes)
                        self.clock.events[-1]['changed_boundaries'] = swap['changed_boundaries']
                    record['accepted'] = True
                elif not budget.completed():
                    raise SplitDeadline()
            record['status'] = 'COMPLETE'
            return routes, value
        except SplitDeadline:
            self.timeouts += 1
            record['status'] = 'DEADLINE_WITH_INPUT_B_RETAINED'
            return routes, value
        except Exception as exc:
            record.update(status='FAILED', error=type(exc).__name__ + ': ' + str(exc))
            raise
        finally:
            record.update(completed_s=self.clock.elapsed(), total_s=self.now() - start,
                          work=asdict(work))
            output_start = self.now()
            self.recorder.event(record)
            self.recorder.progress(self.clock.events, status=record['status'],
                                   split_count=self.triggered,
                                   consumption=self.snapshot_consumption())
            self.output_seconds += self.now() - output_start


def run_guided(task, provider, variant, *, seconds, iterations, seed,
               mode, recorder, snapshot_consumption, enter_closing,
               expected=tuple(range(1, 101)), bounds=None, distance=None,
               bindings=None, now=time.perf_counter, remove_count=10, topk=8,
               online_origin=None):
    """Original B loop, plus one nonrecursive hook after each of its first 8 accepts."""
    if mode not in ('B', 'S_C', 'S_D', 'S_H', 'T', 'F', 'M', 'J'):
        raise ValueError('unregistered research arm')
    bindings = frozen_bindings() if bindings is None else bindings
    bindings.require_search()
    clock_factory = bindings.clock_factory if online_origin is None else anchored_clock_factory(
        bindings.clock_factory, online_origin)
    clock = clock_factory(task, seconds, sync=provider.sync)
    stats, completed, attempts = {}, 0, []
    hook = None if mode == 'B' else AfterBAccept(
        mode, task, clock, recorder, expected=expected, bounds=bounds, distance=distance,
        snapshot_consumption=snapshot_consumption,
        serialize_heatmap=bindings.serialize_heatmap, now=now)

    def persist(status):
        recorder.progress(clock.events, status=status,
                          split_count=hook.triggered if hook else 0,
                          consumption=snapshot_consumption())

    try:
        if online_origin is not None and clock.elapsed() >= seconds:
            raise RuntimeError('online task preparation exhausted the initial-solution budget')
        routes = clock.initialize()
        value = task.evaluate(routes)['net_benefit_U']
        persist('INITIALIZED')
        rng = bindings.rng_factory(seed)
        for step in range(iterations):
            if clock.elapsed() >= seconds:
                break
            removed = bindings.sample_removed(rng, remove_count)
            attempt = dict(iteration=step + 1, removed=list(removed),
                           started_s=clock.elapsed(), completed_s=None)
            attempts.append(attempt)
            source_routes = routes
            heatmap = provider.heatmap(task, routes, removed, variant, step)
            partial = bindings.remove_customers(routes, removed)
            candidate = bindings.repair(task, partial, removed, heatmap=heatmap,
                        topk=topk, regret=True, deadline=clock.deadline,
                        implementation='vectorized', stats=stats, fallback=False)
            score = task.evaluate(candidate)['net_benefit_U']
            if score > value + EPS and clock.offer(candidate, step + 1):
                routes, value = candidate, score
                if hook:
                    clock.events[-1]['cause'] = 'B'
                    if mode in ('T', 'F'):
                        hook.retain(routes)
                # Persistence of the already accepted B state precedes all Split work.
                persist('B_ACCEPTED')
                if hook:
                    prior_split_ordinal = hook.triggered
                    routes, value = hook.on_accept(routes, value,
                        source_routes=source_routes, removed=removed,
                        heatmap=heatmap, iteration=step + 1)
                    split_ordinal = new_dispersal_ordinal(prior_split_ordinal, hook.triggered)
                    if mode in ('M', 'J') and split_ordinal is not None:
                        from dispersal_core import disperse
                        event = dict(ordinal=split_ordinal, iteration=step + 1,
                                     input_U=value, started_s=clock.elapsed(), invoked=False)
                        try:
                            if clock.elapsed() >= seconds:
                                event.update(status='SKIPPED_NO_TIME', accepted=False,
                                             truncated=True, full_candidates=0,
                                             feasible_full_candidates=0, elapsed_s=0.,
                                             changed_receivers=0)
                            else:
                                event['invoked'] = True
                                moved = disperse(routes, task, width=16 if mode == 'M' else 1,
                                    deadline=clock.deadline,
                                    requests=lambda: snapshot_consumption()['core_strict'], now=now,
                                    input_U=value,
                                    accept=lambda candidate: clock.offer(candidate, step + 1))
                                if moved['accepted']:
                                    routes, value = moved['routes'], moved['candidate_U']
                                    clock.events[-1]['cause'] = 'DISPERSAL'
                                event.update({k: v for k, v in moved.items() if k != 'routes'})
                        except Exception as exc:
                            event.update(status='FAILED', error=type(exc).__name__ + ': ' + str(exc))
                            raise
                        finally:
                            event['completed_s'] = clock.elapsed()
                            hook.dispersal_events.append(event)
                            recorder.event(dict(origin='AFTER_SPLIT_DISPERSAL', arm=mode, **event))
                            persist('DISPERSAL_' + event['status'])
            attempt.update(completed_s=clock.elapsed(), candidate_net_benefit_U=score,
                           within_budget=clock.elapsed() <= seconds)
            if clock.elapsed() >= seconds:
                break
            completed += 1
    except bindings.budget_errors + (SplitDeadline,):
        pass
    except Exception:
        clock.failure = traceback.format_exc()
        recorder.fail(clock.failure, clock.events, split_count=hook.triggered if hook else 0,
                      consumption=snapshot_consumption())
        raise
    # The caller switches the existing global quota into its closing pool here.
    try:
        enter_closing()
        result = clock.finish(provider.arm, completed, operator_counts=stats,
                  task=task.identity(), attempts=attempts,
                  removal_stream=dict(seed=seed, remove_count=remove_count,
                    policy='same seeded customer-mask prefix across arms; adaptive routes diverge'))
        eligible = [e for e in clock.events if e['elapsed_s'] <= 30]
        result['anytime']['30'] = dict(status='VALID' if eligible else 'NO_VALID_INCUMBENT',
                                      incumbent=eligible[-1] if eligible else None)
        result['split'] = hook.summary() if hook else dict(triggered=0, enabled=False)
        result['research_arm'] = mode
        from swap_split_core import solution_mileage
        result['distance_decomposition'] = solution_mileage(
            result['routes'], task.ins['distance'], result['final']['distance_km'])
        result['consumption'] = snapshot_consumption()
        recorder.finish(result)
        persist('FINISHED')
        return result
    except Exception:
        recorder.fail(traceback.format_exc(), clock.events,
                      split_count=hook.triggered if hook else 0,
                      consumption=snapshot_consumption())
        raise
