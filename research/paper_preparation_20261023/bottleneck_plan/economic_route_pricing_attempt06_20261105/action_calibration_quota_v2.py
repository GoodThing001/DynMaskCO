"""Conserved core, closing and postprocessing request pools for one fixed panel."""
from copy import deepcopy


class QuotaExceeded(RuntimeError):
    pass


class Quota:
    CELL = 3000000
    CELL_CLOSE = 200
    ONLINE = 90000000
    CLOSE = 12800
    TOTAL = 92000000
    POST = 1600000

    def __init__(self):
        self.phase = 'setup'
        self.core = self.closing = self.post_requests = 0
        self.cell_core = self.cell_closing = 0
        self.forwards = 0
        self.cell_id = None
        self.cell_active = False
        self.first_failure = None

    @property
    def online(self):
        return self.core + self.closing

    @property
    def total(self):
        return self.online + self.post_requests

    @property
    def cell_requests(self):
        return self.cell_core + self.cell_closing

    def record_failure(self, reason):
        if self.first_failure is None:
            self.first_failure = str(reason)

    def reject(self, reason):
        self.record_failure(reason)
        raise QuotaExceeded(reason)

    def begin_cell(self, cell_id):
        if self.first_failure or self.cell_active or self.phase not in ('setup', 'between'):
            self.reject('cannot launch a cell after failure or from an active/closed phase')
        if self.forwards < 1:
            self.reject('the single registered warmup must precede search')
        self.cell_id = cell_id
        self.cell_core = self.cell_closing = 0
        self.cell_active = True
        self.phase = 'core'

    def require_core(self):
        if self.phase != 'core' or self.first_failure:
            self.reject('search cannot use closing/postprocessing or resume after failure')

    def begin_closing(self):
        if self.phase != 'core' or not self.cell_active:
            self.reject('closing is a one-way transition from the active core')
        self.phase = 'closing'

    def end_cell(self):
        if not self.cell_active:
            self.reject('no active cell to close')
        self.cell_active = False
        self.phase = 'between'

    def begin_post(self):
        if self.first_failure or self.cell_active or self.phase != 'between':
            self.reject('postprocessing cannot restart a failed or active panel')
        self.phase = 'post'

    def route(self, n=1):
        if not isinstance(n, int) or n < 0:
            raise ValueError('nonnegative integer route request count required')
        if self.total + n > self.TOTAL:
            self.reject('all-process request protection reached')
        if self.phase in ('setup', 'core'):
            if self.first_failure:
                self.reject('no core request after the first failure')
            if self.core + n > self.ONLINE - self.CLOSE:
                self.reject('online core protection reached; closing reserve unavailable to core')
            if self.cell_active and self.cell_core + n > self.CELL - self.CELL_CLOSE:
                self.reject('cell core protection reached; closing reserve unavailable to core')
            self.core += n
            if self.cell_active:
                self.cell_core += n
        elif self.phase == 'closing':
            if self.cell_closing + n > self.CELL_CLOSE or self.closing + n > self.CLOSE:
                self.reject('closing-only request reserve reached')
            self.closing += n
            self.cell_closing += n
        elif self.phase == 'post':
            if self.post_requests + n > self.POST:
                self.reject('postprocessing request protection reached')
            self.post_requests += n
        else:
            self.reject('route request outside setup/core/closing/postprocessing')

    def forward(self):
        if self.phase == 'setup':
            if self.forwards != 0 or self.first_failure:
                self.reject('only one setup warmup is authorized')
        else:
            self.require_core()
        if self.forwards >= 60000:
            self.reject('one warmup plus 59999 search forwards exhausted')
        self.forwards += 1

    def snapshot(self):
        return dict(phase=self.phase, cell_id=self.cell_id, core_requests=self.core,
            closing_requests=self.closing, post_requests=self.post_requests,
            online_requests=self.online, total_requests=self.total,
            cell_core_requests=self.cell_core, cell_closing_requests=self.cell_closing,
            cell_requests=self.cell_requests, forward_attempts=self.forwards,
            first_failure=self.first_failure)


def core_record(clock, cell, meter, quota, extra):
    """Save existing values and timestamps without evaluating a route."""
    failure = quota.first_failure or clock.failure
    return deepcopy(dict(cell=cell, history=clock.events, initial_score=clock.initial_score,
        fallback=clock.fallback, first_failure=failure, counts=dict(meter.count),
        phase_seconds=dict(meter.seconds), quota=quota.snapshot(),
        core_elapsed_s=clock.elapsed(), rejected_late_candidates=clock.rejected_late,
        cutoff_qualification='DIAGNOSTIC_ONLY_FAILED_UNIT' if failure else 'HISTORY_AUDIT_OUTPUT_COMPLETION_TIMESTAMPS',
        original_loop_records=extra))


def close_clock(clock, cell, meter, quota, extra, persist, finish):
    if clock.failure:
        quota.record_failure(clock.failure)
    persist('core', core_record(clock, cell, meter, quota, extra))
    quota.begin_closing()
    try:
        return finish()
    except BaseException as exc:
        quota.record_failure(type(exc).__name__ + ': ' + str(exc))
        persist('closing_failure', core_record(clock, cell, meter, quota, extra))
        raise


def disqualify(result, first_failure):
    """A prematurely failed cell never supplies a valid 60-second endpoint."""
    result['diagnostic_final'] = result.get('final')
    result['diagnostic_anytime'] = result.get('anytime')
    result['final'] = None
    result['anytime'] = {str(t): dict(status='FAILED_UNIT_NOT_A_VALID_ENDPOINT', incumbent=None) for t in (1,10,60)}
    result['selected_incumbent_in_budget'] = False
    result['status'] = 'NOT_COMPLETE'
    result['failure'] = first_failure
    return result
