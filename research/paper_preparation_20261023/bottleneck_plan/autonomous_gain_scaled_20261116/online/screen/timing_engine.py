"""Scheduled economic improvements within one uninterrupted ALNS session."""
import datetime as dt
import math
import time
from contextlib import contextmanager
from unittest.mock import patch
from feedback import MODES, apply_feedback, best_source, output_frontier


WINDOWS = {'SPLIT': ((29, 30), (58, 59))}


class Schedule:
    """Visit absolute windows at complete-iteration boundaries."""
    def __init__(self, task, clock, pipeline, recipe, quota, cached, feedback_mode,
                 *, evaluate, state, policy="SPLIT", intervention="STANDARD", now=time.perf_counter):
        self.task, self.clock, self.pipeline = task, clock, pipeline
        self.recipe, self.quota, self.cached = recipe, quota, cached
        self.evaluate, self.state, self.now = evaluate, state, now
        if feedback_mode != "RESET_BOTH":
            raise ValueError("Registered scheduling study keeps RESET_BOTH")
        if intervention not in ("STANDARD", "REHEAT", "GAIN_REHEAT"):
            raise ValueError("Unknown continuation intervention")
        self.intervention = intervention
        self.policy = policy
        self.windows, self.index, self.records = WINDOWS[policy], 0, []
        self.mode, self.economic_events = feedback_mode, []

    def boundary(self, best, current):
        clock = self.clock
        while self.index < len(self.windows):
            begin, end = self.windows[self.index]
            actual = self.now() - clock.start
            if actual < begin:
                break
            self.index += 1
            record = dict(call=self.index, scheduled_start_s=begin,
                          scheduled_end_s=end, actual_boundary_s=actual,
                          delay_s=actual-begin, skipped=actual >= end)
            self.records.append(record)
            if actual >= end:
                record.update(status='MISSED_WINDOW', actual_start_s=None,
                              actual_end_s=None, gain_U=0., accepted=0)
                continue
            if not clock.events:
                raise RuntimeError('Economic window has no audited incumbent')
            source = best_source(clock.events, self.economic_events)
            value = source['score']['net_benefit_U']
            if not source['score']['independently_audited']:
                raise ValueError('Economic source is not independently audited')
            record.update(actual_start_s=actual, source_elapsed_s=source['elapsed_s'],
                          source_net_benefit_U=value,
                          source_origin='ECONOMIC' if source.get('cause', '').startswith('ECONOMIC_') else 'ALNS_NATIVE')
            previous_cap = self.quota.strict_cap
            previous_mode = self.quota.mode
            self.quota.mode = 'economic'
            try:
                # Components already audit complete improvements. The classical
                # auto-offer wrapper would duplicate those audits and could
                # admit intermediate states beyond this particular window.
                with patch.object(self.task, 'evaluate', self.evaluate):
                    result = self.pipeline(
                        self.task, tuple(map(tuple, source['routes'])), value,
                        self.recipe, self.quota, self.cached, start=clock.start,
                        window_start=clock.start+begin,
                        deadline=min(clock.start+end, clock.deadline),
                        state=self.state)
            finally:
                self.quota.strict_cap = previous_cap
                self.quota.mode = previous_mode
                self.cached.cache_clear()
            last_value, last_elapsed = value, source['elapsed_s']
            for entry in result['history']:
                elapsed = entry['elapsed_s']
                score = entry['score']
                if (not score['independently_audited'] or elapsed > end
                        or elapsed < actual or elapsed < last_elapsed
                        or score['net_benefit_U'] <= last_value+1e-7):
                    raise ValueError('Invalid scheduled economic incumbent')
                self.economic_events.append(dict(
                    elapsed_s=elapsed,
                    completed_at_utc=(clock.utc+dt.timedelta(seconds=elapsed)).isoformat(),
                    iteration=source['iteration'], routes=entry['routes'], score=score,
                    cause='ECONOMIC_'+entry['component'], economic_call=self.index))
                last_value, last_elapsed = score['net_benefit_U'], elapsed
            clock.rejected_late += int(bool(result.get('late')))
            record.update(status='COMPLETE', actual_end_s=self.now()-clock.start,
                          gain_U=last_value-value,
                          accepted=len(result['history']), result=result,
                          cache_cleared_after_call=True)
            event = self.economic_events[-1] if result['history'] else None
            nominal = self.task.model.price*sum(row[3] for row in self.task.ins['nodes'])
            best, current, receipt = apply_feedback(best, current, event, nominal, self.mode)
            record['feedback'] = receipt
        return best, current

    def close(self):
        """Account for windows not reached when a work limit ends the loop."""
        while self.index < len(self.windows):
            begin, end = self.windows[self.index]
            self.index += 1
            actual = self.now()-self.clock.start
            self.records.append(dict(call=self.index, scheduled_start_s=begin,
                scheduled_end_s=end, actual_boundary_s=actual,
                delay_s=max(0., actual-begin), skipped=True,
                status='SEARCH_ENDED_BEFORE_WINDOW', actual_start_s=None,
                actual_end_s=None, gain_U=0., accepted=0))


def iterate_scheduled(engine, initial_solution, op_select, accept, stop,
                      *, schedule, statistics_type, result_type, **kwargs):
    """Frozen upstream loop order with one hook before its stop predicate."""
    if not engine.destroy_operators or not engine.repair_operators:
        raise ValueError('Missing destroy or repair operators.')
    current = best = initial_solution
    stats = statistics_type()
    stats.collect_objective(initial_solution.objective())
    stats.collect_runtime(time.perf_counter())
    completed_iterations = 0
    while True:
        before_count = len(schedule.records)
        before_temperature = float(accept._temperature)
        before_destroy = list(map(float, op_select.destroy_weights))
        before_repair = list(map(float, op_select.repair_weights))
        before_cpu = time.process_time()
        best, current = schedule.boundary(best, current)
        for record in schedule.records[before_count:]:
            reheated = (schedule.intervention in ('REHEAT', 'GAIN_REHEAT') and record['call'] == 1
                        and record['status'] == 'COMPLETE'
                        and record.get('feedback', {}).get('injected', False))
            base_reset_temperature = max(1.0, 0.02 * best.objective()) if schedule.intervention == 'GAIN_REHEAT' else None
            target_temperature = float(accept._temperature) if schedule.intervention == 'GAIN_REHEAT' else None
            economic_gain = float(record.get('gain_U', 0.0)) if schedule.intervention == 'GAIN_REHEAT' else None
            if reheated:
                target = max(1.0, 0.02 * best.objective())
                if schedule.intervention == 'GAIN_REHEAT':
                    target = max(before_temperature, min(target, economic_gain / math.log(2.0)))
                    target_temperature = target
                accept = type(accept)(target, accept.end_temperature, accept.step, accept.method)
            record['continuation'] = dict(
                intervention=schedule.intervention,
                completed_iterations=completed_iterations,
                before_temperature=before_temperature,
                after_temperature=float(accept._temperature),
                reheated=bool(reheated),
                base_reset_temperature=base_reset_temperature,
                target_temperature=target_temperature,
                economic_gain_U=economic_gain,
                acceptance_probability_scale=0.5 if schedule.intervention == 'GAIN_REHEAT' else None,
                destroy_weights_before=before_destroy,
                destroy_weights_after=list(map(float, op_select.destroy_weights)),
                repair_weights_before=before_repair,
                repair_weights_after=list(map(float, op_select.repair_weights)),
                process_time_before_s=before_cpu,
                process_time_after_s=time.process_time())
        if stop(engine._rng, best, current):
            break
        d_idx, r_idx = op_select(engine._rng, best, current)
        d_name, destroy = engine.destroy_operators[d_idx]
        r_name, repair = engine.repair_operators[r_idx]
        destroyed = destroy(current, engine._rng, **kwargs)
        candidate = repair(destroyed, engine._rng, **kwargs)
        best, current, outcome = engine._eval_cand(accept, best, current, candidate, **kwargs)
        op_select.update(candidate, d_idx, r_idx, outcome)
        stats.collect_objective(current.objective())
        stats.collect_destroy_operator(d_name, outcome)
        stats.collect_repair_operator(r_name, outcome)
        stats.collect_runtime(time.perf_counter())
        completed_iterations += 1
    before_close_count = len(schedule.records)
    schedule.close()
    for record in schedule.records[before_close_count:]:
        temperature = float(accept._temperature)
        cpu = time.process_time()
        destroy_weights = list(map(float, op_select.destroy_weights))
        repair_weights = list(map(float, op_select.repair_weights))
        record['continuation'] = dict(
            intervention=schedule.intervention,
            completed_iterations=completed_iterations,
            before_temperature=temperature, after_temperature=temperature,
            reheated=False,
            base_reset_temperature=max(1.0, 0.02 * best.objective()) if schedule.intervention == 'GAIN_REHEAT' else None,
            target_temperature=temperature if schedule.intervention == 'GAIN_REHEAT' else None,
            economic_gain_U=float(record.get('gain_U', 0.0)) if schedule.intervention == 'GAIN_REHEAT' else None,
            acceptance_probability_scale=0.5 if schedule.intervention == 'GAIN_REHEAT' else None,
            destroy_weights_before=destroy_weights,
            destroy_weights_after=list(destroy_weights),
            repair_weights_before=repair_weights,
            repair_weights_after=list(repair_weights),
            process_time_before_s=cpu, process_time_after_s=cpu)
    return result_type(best, stats)


@contextmanager
def bind_session(task, holder, *, timed, search, alns_class, statistics_type,
                 result_type, pipeline, create_state, recipe, feedback_mode, quota, cached,
                 origin, origin_utc, enter_closing, policy="SPLIT", intervention="STANDARD", now=time.perf_counter):
    """Keep the frozen operator closures, RNG, selection and acceptance objects."""
    old_clock, old_search = timed.SearchClock, search.alns_search
    original_evaluate = task.evaluate

    class Clock(old_clock):
        def __init__(self, *args, **kwargs):
            kwargs['now'] = now
            super().__init__(*args, **kwargs)
            self.start, self.utc = origin, origin_utc
            self.seconds, self.deadline = 60., origin+60.
            holder['clock'] = self

        def finish(self, *args, **kwargs):
            holder['alns_native_history'] = list(self.events)
            schedule = holder.get('schedule')
            economic = schedule.economic_events if schedule is not None else []
            holder['economic_events'] = list(economic)
            self.events = output_frontier(self.events, economic, seconds=self.seconds)
            enter_closing()
            return super().finish(*args, **kwargs)

    def bounded(task, **kwargs):
        remaining = origin+60.-now()
        if remaining <= 0:
            raise TimeoutError('ALNS initialization consumed the global budget')
        kwargs['seconds'] = remaining
        return old_search(task, **kwargs)

    def iterate(engine, initial_solution, op_select, accept, stop, **kwargs):
        schedule = Schedule(task, holder['clock'], pipeline, recipe, quota, cached,
                            feedback_mode, evaluate=original_evaluate, state=create_state(), policy=policy,
                            intervention=intervention, now=now)
        holder['schedule'] = schedule
        return iterate_scheduled(engine, initial_solution, op_select, accept, stop,
                                 schedule=schedule, statistics_type=statistics_type,
                                 result_type=result_type, **kwargs)

    with patch.object(timed, 'SearchClock', Clock), \
         patch.object(search, 'alns_search', bounded), \
         patch.object(alns_class, 'iterate', iterate):
        yield
