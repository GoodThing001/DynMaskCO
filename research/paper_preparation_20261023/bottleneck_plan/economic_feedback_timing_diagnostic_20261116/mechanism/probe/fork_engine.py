"""Fixed-iteration forks of the pinned ALNS with a separate audited archive."""
from contextlib import contextmanager
import copy
import time

EPS = 1e-7


def phase_deadline(start, seconds, block_deadline):
    deadline=start+seconds
    if deadline > block_deadline-1:
        raise TimeoutError('Full phase and outer cleanup reserve unavailable')
    return deadline


def check(deadline, now=time.perf_counter):
    if now() >= deadline:
        raise TimeoutError('Fixed-iteration phase deadline reached')


class NativeAudit:
    def __init__(self, evaluate, origin, deadline, events=(), now=time.perf_counter):
        self.original = evaluate
        self.origin, self.deadline, self.now = origin, deadline, now
        self.events = list(events)
        self.iteration = 0

    def __call__(self, routes, *, audit=False):
        check(self.deadline, self.now)
        value = self.original(routes, audit=audit)
        if not self.events or value['net_benefit_U'] > self.events[-1]['score']['net_benefit_U']+EPS:
            verified = value if audit else self.original(routes, audit=True)
            check(self.deadline, self.now)
            if not verified['independently_audited']:
                raise ValueError('Native incumbent requires independent audit')
            if abs(verified['net_benefit_U']-value['net_benefit_U']) > EPS:
                raise ValueError('Native incumbent objective mismatch')
            self.events.append(dict(routes=tuple(map(tuple,routes)),score=verified,
                elapsed_s=self.now()-self.origin,iteration=self.iteration,source='ALNS_NATIVE'))
        check(self.deadline, self.now)
        return value


@contextmanager
def deadline_checks(profit_search, deadline, now=time.perf_counter, *, progress=None):
    original = profit_search.check_time
    def checked(internal_deadline):
        timestamp = now()
        if timestamp >= deadline:
            raise TimeoutError('Fixed-iteration phase deadline reached')
        if progress is not None:
            progress.heartbeat(timestamp)
        original(internal_deadline)
    profit_search.check_time = checked
    try:
        yield
    finally:
        profit_search.check_time = original


def capture(task, seed, deadline):
    """Construct frozen operators and state, stopping before the official loop."""
    import sys
    import profit_search
    sys.path.insert(0,str(profit_search.EXTENSION_ROOT/'comparisons/static_coldchain/upstream/ALNS'))
    from alns import ALNS
    holder={}
    class Captured(BaseException):
        pass
    def intercept(engine,initial,selector,accept,stop,**kwargs):
        holder.update(engine=engine,best=initial,current=initial,selector=selector,accept=accept)
        raise Captured()
    original = ALNS.iterate
    ALNS.iterate=intercept
    try:
        with deadline_checks(profit_search,deadline):
            try:
                profit_search.alns_search(task,seed=seed,iterations=128,seconds=86400.)
            except Captured:
                pass
    finally:
        ALNS.iterate=original
    check(deadline)
    if not holder:
        raise RuntimeError('Frozen ALNS engine capture failed')
    return holder


def plain(value):
    if isinstance(value,dict):
        return {str(k):plain(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):
        return [plain(v) for v in value]
    if hasattr(value,'tolist'):
        return value.tolist()
    if hasattr(value,'item'):
        return value.item()
    return value


def describe(engine,best,current,selector,accept,nominal):
    return dict(best_routes=plain(best.routes),current_routes=plain(current.routes),
        best_U=nominal-best.objective(),current_U=nominal-current.objective(),
        same_state=best is current,rng=plain(engine._rng.bit_generator.state),
        selector=plain(vars(selector)),accept=plain(vars(accept)))


def snapshot(engine,best,current,selector,accept):
    return dict(states=copy.deepcopy((best,current)),rng=copy.deepcopy(engine._rng.bit_generator.state),
                selector=copy.deepcopy(selector),accept=copy.deepcopy(accept))


def restore(engine,frozen,cached):
    cached.cache_clear()
    best,current=copy.deepcopy(frozen['states'])
    engine._rng.bit_generator.state=copy.deepcopy(frozen['rng'])
    return best,current,copy.deepcopy(frozen['selector']),copy.deepcopy(frozen['accept'])


def advance(engine,best,current,selector,accept,steps,tracker,nominal,deadline,*,offset=0,now=time.perf_counter,progress=None):
    trace=[]
    for index in range(steps):
        check(deadline,now)
        tracker.iteration=offset+index+1
        if progress is not None:
            progress.iteration_start(tracker.iteration)
        d_idx,r_idx=selector(engine._rng,best,current)
        d_name,destroy=engine.destroy_operators[d_idx]
        r_name,repair=engine.repair_operators[r_idx]
        if progress is not None:
            progress.mark('destroy')
        destroyed=destroy(current,engine._rng)
        if progress is not None:
            progress.mark('repair')
        candidate=repair(destroyed,engine._rng)
        check(deadline,now)
        if progress is not None:
            progress.mark('accept_and_update')
        best,current,outcome=engine._eval_cand(accept,best,current,candidate)
        selector.update(candidate,d_idx,r_idx,outcome)
        check(deadline,now)
        trace.append(dict(iteration=offset+index+1,destroy=d_name,repair=r_name,
            outcome=outcome.name,best_U=nominal-best.objective(),current_U=nominal-current.objective(),
            candidate_U=nominal-candidate.objective(),elapsed_s=now()-tracker.origin,
            temperature=float(accept._temperature)))
        if progress is not None:
            progress.iteration_complete(tracker.iteration)
    return best,current,trace
