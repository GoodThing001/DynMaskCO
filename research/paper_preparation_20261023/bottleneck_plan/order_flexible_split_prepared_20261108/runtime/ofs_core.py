"""Finite continuous-set ordering domain; no numerical imports or data I/O."""
from dataclasses import dataclass
import datetime as dt
import itertools
import math
import time

EPS = 1e-7
ARMS = ('OFS_C', 'OFS_P_FIXED_CUTS', 'OFS_E_ENUM', 'OFS_J_BOUND', 'ALNS')


class LocalDeadline(Exception):
    pass


@dataclass
class Window:
    start: float
    global_deadline: float
    now: object = time.perf_counter

    @property
    def deadline(self): return min(self.global_deadline, self.start + .5)

    def check(self):
        if self.now() >= self.deadline: raise LocalDeadline()


def fixed_partition(pi, routes):
    positions = {c: i for i, c in enumerate(pi)}
    ordered = sorted((tuple(r) for r in routes), key=lambda r: positions[r[0]])
    if tuple(c for r in ordered for c in r) != tuple(pi):
        raise ValueError('C returned routes do not partition the original canonical sequence')
    end = 0; cuts = []
    for r in ordered:
        cuts.append((end, end + len(r))); end += len(r)
    return tuple(cuts)


def shortest(n, weights, window):
    """Uncertified arithmetic shortest path; also used with exact feasible weights."""
    values = [math.inf] * (n + 1); paths = [None] * (n + 1)
    values[0], paths[0] = 0., ()
    incoming = [[] for _ in range(n + 1)]
    for (i, j), value in weights.items(): incoming[j].append((i, value))
    for j in range(1, n + 1):
        window.check()
        for i, value in sorted(incoming[j]):
            if paths[i] is None: continue
            candidate, path = values[i] + value, paths[i] + ((i, j),)
            if candidate < values[j] or (candidate == values[j] and (paths[j] is None or path < paths[j])):
                values[j], paths[j] = candidate, path
    return values[n], paths[n]


def economic_lower_bound(segment, features, window):
    """Real-arithmetic relaxation, used only as an ordering estimate in floats."""
    s, w, distance = features['service'], features['weight'], features['distance']
    cd, cr, speed = features['distance_price'], features['cold_price'], features['speed']
    parameters = [cd, cr, speed] + [s[i] for i in segment] + [w[i] for i in segment]
    if any(not math.isfinite(x) or x < 0 for x in parameters) or speed <= 0:
        raise ValueError('bound requires nonnegative finite parameters and positive speed')
    best = math.inf
    for order in itertools.permutations(segment):
        window.check(); age = quality = 0.
        for i in order: age += s[i]; quality += w[i] * age
        best = min(best, quality)
    remaining = set(segment); connected = {0}; length = 0.
    while remaining:
        window.check()
        edge, node = min((distance[a][b], b) for a in connected for b in remaining)
        if not math.isfinite(edge) or edge < 0: raise ValueError('nonnegative distance required')
        length += edge; connected.add(node); remaining.remove(node)
    return best + cd * length + cr * (sum(s[i] for i in segment) + length / speed)


def bounded_offer(clock, task, routes, iteration, window):
    """Audit, both deadlines, strict improvement, then append: never rollback."""
    window.check()
    score = task.evaluate(routes, audit=True)
    completed = window.now()
    if completed > window.deadline or completed > clock.deadline:
        clock.rejected_late += 1
        return False
    if not math.isfinite(score['net_benefit_U']): raise ValueError('nonfinite complete score')
    if clock.events and score['net_benefit_U'] <= clock.events[-1]['score']['net_benefit_U'] + EPS: return False
    elapsed = completed - clock.start
    clock.events.append(dict(elapsed_s=elapsed,
        completed_at_utc=(clock.utc + dt.timedelta(seconds=elapsed)).isoformat(),
        iteration=iteration, routes=[list(r) for r in routes], score=score,
        cause='OFS', local_deadline_s=window.deadline-clock.start))
    return True


def refine(mode, pi, c_routes, c_value, original, *, task, bounds, window,
           offer, features_factory, event, submitted=None):
    """Close whole arcs before exposing any new witness to the solution DAG."""
    if mode not in ARMS[1:4]: raise ValueError('unique OFS incremental arm required')
    incumbent = tuple(tuple(r) for r in c_routes); value = c_value
    event.update(module=mode, status='STARTED', truncated=False, gap='UNKNOWN',
        certified_bound=False, closed_arcs=0, submissions=0, accepted=0,
        permutation_requests=0, c_reused=0, internal_cache_hits=0,
        bound_queries=0, exact_s=0., bounds_s=0., dag_s=0., audit_s=0.,
        full_evaluation_s=0., log_s=0., adopted_permutations=[], arc_records=[])
    start = window.start; cache = {}; arcs = {}; pending = []; closed = set()
    seen = submitted if submitted is not None else set()
    seen.add(tuple(sorted(incumbent))); selected_orders = set()
    try:
        window.check(); pi = tuple(pi); n = len(pi)
        cuts = fixed_partition(pi, incumbent)
        for (i, j), u in original.items():
            cache[pi[i:j]] = u
            if u is not None: arcs[i, j] = (float(u), pi[i:j])
        for i, j in cuts:
            if (i, j) not in arcs: raise ValueError('C feasible witness missing')
        # Only proven order-independent load/service conditions exclude a set.
        for i in range(n):
            for j in range(i + 2, min(n, i + 4) + 1):
                window.check(); segment = pi[i:j]
                if mode == 'OFS_P_FIXED_CUTS' and (i, j) not in cuts: continue
                if bounds is not None:
                    if (sum(bounds.demands[c] for c in segment) > math.nextafter(bounds.capacity+bounds.eps, math.inf)
                        or sum(bounds.services[c] for c in segment) > bounds.maximum_age): continue
                pending.append((i, j))
        estimates = {}; features = None
        if mode == 'OFS_J_BOUND':
            before = window.now()
            try:
                features = features_factory(); window.check()
                for edge in pending:
                    estimates[edge] = economic_lower_bound(pi[edge[0]:edge[1]], features, window)
                    event['bound_queries'] += 1
            finally: event['bounds_s'] += window.now()-before
        while pending:
            window.check()
            edge = pending[0]
            if mode == 'OFS_J_BOUND':
                before = window.now()
                try:
                    nominal = lambda e: sum(features['nominal'][c] for c in pi[e[0]:e[1]])
                    weights = {e: nominal(e)-v[0] for e, v in arcs.items()}
                    weights.update({e: estimates[e] for e in pending})
                    _, path = shortest(n, weights, window)
                    on_path = [e for e in (path or ()) if e in pending]
                    edge = on_path[0] if on_path else min(pending, key=lambda e:(estimates[e],e))
                finally: event['dag_s'] += window.now()-before
            i, j = edge; base = pi[i:j]; best = arcs.get(edge)
            rec = dict(i=i,j=j,original=list(base),closed=False,requests=0,best_route=None,best_U=None)
            event['arc_records'].append(rec)
            orders = [base] + [p for p in itertools.permutations(sorted(base)) if p != base]
            for order in orders:
                window.check()
                if order in cache:
                    u = cache[order]
                    event['c_reused' if order == base else 'internal_cache_hits'] += 1
                else:
                    before = window.now(); event['permutation_requests'] += 1; rec['requests'] += 1
                    try:
                        score = task.route(order)
                        u = float(score.net_benefit) if score.feasible else None
                        if u is not None and not math.isfinite(u): raise ValueError('nonfinite route value')
                        cache[order] = u
                    finally: event['exact_s'] += window.now()-before
                    window.check()
                if u is not None and (best is None or u > best[0] or (u == best[0] and order < best[1])):
                    best = (u, order)
            window.check(); pending.remove(edge); closed.add(edge)
            rec.update(closed=True,best_route=list(best[1]) if best else None,best_U=best[0] if best else None)
            event['closed_arcs'] += 1
            prior = arcs.get(edge)
            if best is None or (prior is not None and best[0] <= prior[0]): continue
            arcs[edge] = best
            before = window.now()
            try:
                if mode == 'OFS_P_FIXED_CUTS': path = cuts
                else: _, path = shortest(n, {e:-v[0] for e,v in arcs.items()}, window)
                candidate = tuple(arcs[e][1] for e in path)
                candidate_value = math.fsum(arcs[e][0] for e in path)
            finally: event['dag_s'] += window.now()-before
            key = tuple(sorted(candidate))
            if candidate_value <= value+EPS or key in seen: continue
            seen.add(key); window.check(); event['submissions'] += 1
            before = window.now()
            try: exact = task.evaluate(candidate)['net_benefit_U']
            finally: event['full_evaluation_s'] += window.now()-before
            window.check()
            if not math.isclose(exact,candidate_value,rel_tol=0,abs_tol=EPS): raise ValueError('DAG/full objective mismatch')
            before = window.now()
            try: accepted = offer(candidate,window)
            finally: event['audit_s'] += window.now()-before
            if accepted:
                incumbent,value=candidate,exact;event['accepted'] += 1
                selected_orders={arcs[e][1] for e in path if arcs[e][1]!=pi[e[0]:e[1]]}
                event['adopted_permutations'].append(dict(routes=[list(r) for r in candidate],
                    new_orders=[list(r) for r in sorted(selected_orders)],U=exact))
            window.check()
        event['status']='EXHAUSTED';event['domain_exhausted']=True
    except LocalDeadline:
        event.update(status='TRUNCATED',truncated=True,domain_exhausted=False)
    except BaseException as exc:
        event.update(status='FAILED',error=type(exc).__name__+': '+str(exc));raise
    finally:
        event.update(elapsed_s=window.now()-start,overrun_s=max(0.,window.now()-window.deadline),
                     returned_U=value,final_new_orders=[list(r) for r in sorted(selected_orders)])
    return incumbent,value
