"""One fixed route-block neighborhood; explicit-sequence Split and timed ordering."""
from dataclasses import dataclass
import datetime as dt
import math
import random
import time
from rbs_budget import ARMS
from split_core import EPS, SplitWork, checked_routes, enumerate_arcs, dag_partition


class LocalDeadline(Exception):
    """Normal algorithm truncation, distinct from request and outer protections."""


@dataclass(frozen=True)
class Window:
    start: float
    global_deadline: float
    now: object = time.perf_counter
    duration: float = .5

    @property
    def deadline(self): return min(self.global_deadline, self.start + self.duration)

    def check(self):
        if self.now() >= self.deadline: raise LocalDeadline()

    def completed(self):
        if self.now() > self.deadline: raise LocalDeadline()


def local_rng(case_index, seed, ordinal, purpose):
    if not 0 <= case_index < 38 or seed not in (8400, 8401) or not 1 <= ordinal <= 8 or purpose not in (1, 2):
        raise ValueError('fixed local stream identity')
    return random.Random((case_index << 48) | (seed << 16) | (ordinal << 8) | purpose)


def recover_blocks(pi, routes):
    pi = tuple(pi)
    checked_routes(routes, pi)
    positions = {c: i for i, c in enumerate(pi)}
    blocks = tuple(sorted(map(tuple, routes), key=lambda r: positions[r[0]]))
    if tuple(c for r in blocks for c in r) != pi:
        raise ValueError('actual C return must partition the original canonical sequence')
    return blocks


def adjacency(order): return set(zip(order, order[1:]))


def candidate_pool(blocks, distance, *, case_index, seed, ordinal, window):
    """Distance top eight plus up to eight distinct uniformly sampled relocations."""
    window.check()
    original = tuple(range(len(blocks))); old_edges = adjacency(original)
    values = {}; all_candidates = {}
    def benefit(edge):
        if edge not in values:
            window.check(); r, s = (blocks[i] for i in edge)
            v = float(distance[r[-1]][0] + distance[0][s[0]] - distance[r[-1]][s[0]])
            if not math.isfinite(v): raise ValueError('finite directed distance score required')
            values[edge] = v
        return values[edge]
    for i in original:
        for j in original:
            window.check()
            moved = list(original); block = moved.pop(i); moved.insert(j, block); order = tuple(moved)
            if order == original: continue
            pi = tuple(c for b in order for c in blocks[b])
            if pi in all_candidates: continue
            edges = adjacency(order); added, removed = sorted(edges-old_edges), sorted(old_edges-edges)
            if len(added)+len(removed) > 6: raise ValueError('single relocation adjacency bound')
            score = math.fsum(benefit(e) for e in added)-math.fsum(benefit(e) for e in removed)
            all_candidates[pi] = dict(order=order, pi=pi, distance_score=score,
                                      added=added, removed=removed)
    ranked = sorted(all_candidates.values(), key=lambda c: (-c['distance_score'], c['pi']))
    top = ranked[:8]; rest = ranked[8:]
    selected = top + local_rng(case_index, seed, ordinal, 1).sample(rest, min(8, len(rest)))
    selected.sort(key=lambda c: (-c['distance_score'], c['pi']))
    for rank, c in enumerate(selected):
        c.update(id=rank, distance_rank=rank, pool_source='TOP8' if c in top else 'SAMPLE8',
                 economic_score=None, score_status='UNKNOWN')
    window.completed()
    return selected, len(ranked)


class SequenceOracle:
    def __init__(self, task, cache, event):
        self.task, self.cache, self.event = task, dict(cache), event

    def value(self, route, window, stage):
        window.check(); route = tuple(route); self.event['sequence_lookups'] += 1
        if route in self.cache:
            self.event['sequence_cache_hits'] += 1
            return self.cache[route]
        before = window.now(); self.event['strict_sequence_requests'] += 1
        self.event[stage+'_strict_requests'] += 1
        try:
            result = self.task.route(route)
            u = float(result.net_benefit) if result.feasible else None
            if u is not None and not math.isfinite(u): raise ValueError('nonfinite strict sequence value')
            self.cache[route] = u
        finally: self.event['route_evaluation_s'] += window.now()-before
        window.completed()
        return u


def explicit_split(blocks, oracle, *, window, bounds, stage, event):
    """Use the supplied customer order directly, for any covered customer subset."""
    window.check(); blocks = tuple(map(tuple, blocks)); pi = tuple(c for r in blocks for c in r)
    checked_routes(blocks, pi)
    cuts = []; end = 0
    for r in blocks: end += len(r); cuts.append(end)
    work = SplitWork()
    arcs = enumerate_arcs(pi, lambda i,j,r: oracle.value(r,window,stage),
                          budget=window, bounds=bounds, work=work)
    before = window.now()
    try: result = dag_partition(pi, arcs, cuts, budget=window, work=work)
    finally: event['dag_s'] += window.now()-before
    window.completed()
    return result


def pair_gain(edge, blocks, oracle, cache, *, window, bounds, event):
    window.check()
    if edge in cache:
        event['pair_cache_hits'] += 1
        return cache[edge]
    event['pair_split_attempts'] += 1
    r, s = (blocks[i] for i in edge)
    record = dict(edge=edge, status='STARTED', customers=len(r)+len(s), value=None)
    event['pair_records'].append(record)
    baseline = [oracle.value(route,window,'pair') for route in (r,s)]
    if any(u is None for u in baseline): raise ValueError('feasible C source route missing')
    result = explicit_split((r,s),oracle,window=window,bounds=bounds,stage='pair',event=event)
    value = result.value-math.fsum(baseline)
    window.completed()
    record.update(status='COMPLETE',value=value,routes=result.routes,baseline_U=math.fsum(baseline),split_U=result.value)
    event['pair_split_completed'] += 1; cache[edge] = value
    return value


def economic_order(pool, blocks, oracle, *, case_index, seed, ordinal, window, bounds, event):
    scoring = Window(window.start, window.deadline, window.now, .15)
    pair_cache = {}
    visit = local_rng(case_index,seed,ordinal,2).sample(list(range(len(pool))),len(pool))
    event['scoring_visit_order'] = visit
    start = window.now()
    try:
        for index in visit:
            scoring.check(); c = pool[index]
            added = [pair_gain(tuple(e),blocks,oracle,pair_cache,window=scoring,bounds=bounds,event=event) for e in c['added']]
            removed = [pair_gain(tuple(e),blocks,oracle,pair_cache,window=scoring,bounds=bounds,event=event) for e in c['removed']]
            score = math.fsum(added)-math.fsum(removed)
            scoring.completed(); c.update(economic_score=score,score_status='COMPLETE')
            event['scored_candidates'] += 1
    except LocalDeadline:
        event['scoring_truncated'] = True
    finally: event['scoring_s'] = window.now()-start
    positive = sorted((c for c in pool if c['economic_score'] is not None and c['economic_score']>EPS),
                      key=lambda c:(-c['economic_score'],c['distance_rank']))
    rest = [c for c in pool if c not in positive]
    event['positive_candidates'] = len(positive)
    event['fallback_candidates'] = len(rest)
    return positive + rest


def bounded_offer(clock, task, routes, iteration, window):
    window.check(); score = task.evaluate(routes,audit=True); completed = window.now()
    if completed>window.deadline or completed>clock.deadline:
        clock.rejected_late += 1
        return False
    if not math.isfinite(score['net_benefit_U']): raise ValueError('nonfinite complete score')
    if clock.events and score['net_benefit_U']<=clock.events[-1]['score']['net_benefit_U']+EPS: return False
    elapsed = completed-clock.start
    clock.events.append(dict(elapsed_s=elapsed,completed_at_utc=(clock.utc+dt.timedelta(seconds=elapsed)).isoformat(),
        iteration=iteration,routes=[list(r) for r in routes],score=score,cause='RBS',
        local_deadline_s=window.deadline-clock.start))
    return True


def refine(mode, pi, routes, value, original, *, task, bounds, window,
           case_index, seed, ordinal, distance_factory, offer, event):
    if mode not in ARMS[1:3]: raise ValueError('unique RBS incremental identity required')
    incumbent = tuple(map(tuple,routes)); best = value
    event.update(status='STARTED',truncated=False,pool_complete=False,pool=[],pool_size=0,
        scoring_truncated=False,scored_candidates=0,positive_candidates=0,fallback_candidates=0,
        pair_split_attempts=0,pair_split_completed=0,pair_cache_hits=0,pair_records=[],
        sequence_lookups=0,sequence_cache_hits=0,strict_sequence_requests=0,pair_strict_requests=0,
        full_strict_requests=0,route_evaluation_s=0.,dag_s=0.,generation_s=0.,scoring_s=0.,
        full_split_s=0.,full_evaluation_s=0.,audit_s=0.,log_s=0.,
        full_candidates_started=0,full_candidates_completed=0,submissions=0,accepted=0,
        priority_order_changed=False,mechanism_exposed=False,traversed_ids=[],candidate_records=[])
    try:
        window.check(); blocks = recover_blocks(pi,incumbent)
        cache = {}
        for record in original:
            window.check()
            if record.get('status') in ('FEASIBLE','INFEASIBLE'):
                cache[tuple(pi[record['i']:record['j']])] = record['U']
        oracle = SequenceOracle(task,cache,event)
        before = window.now()
        try: pool,total = candidate_pool(blocks,distance_factory(),case_index=case_index,seed=seed,ordinal=ordinal,window=window)
        finally: event['generation_s'] = window.now()-before
        event.update(pool_complete=True,pool=pool,pool_size=len(pool),distinct_relocations=total,
                     blocks=blocks,original_sequence=tuple(pi),distance_order=[c['id'] for c in pool])
        order = pool
        if mode==ARMS[2]:
            order=economic_order(pool,blocks,oracle,case_index=case_index,seed=seed,ordinal=ordinal,
                                 window=window,bounds=bounds,event=event)
        else: event['fallback_candidates']=len(pool)
        event['traversal_order']=[c['id'] for c in order]
        event['priority_order_changed']=event['traversal_order']!=event['distance_order']
        for c in order:
            window.check(); event['full_candidates_started']+=1; event['traversed_ids'].append(c['id'])
            event['mechanism_exposed']=event['traversed_ids']!=event['distance_order'][:len(event['traversed_ids'])]
            record=dict(id=c['id'],status='STARTED',accepted=False,economic_score=c['economic_score'],score_status=c['score_status'])
            event['candidate_records'].append(record); before=window.now()
            try: result=explicit_split(tuple(blocks[i] for i in c['order']),oracle,window=window,bounds=bounds,stage='full',event=event)
            finally: event['full_split_s']+=window.now()-before
            event['full_candidates_completed']+=1
            record.update(status='COMPLETE',routes=result.routes,cuts=result.cuts,split_U=result.value)
            if result.value<=best+EPS: continue
            window.check(); event['submissions']+=1; before=window.now()
            try: score=task.evaluate(result.routes)['net_benefit_U']
            finally: event['full_evaluation_s']+=window.now()-before
            window.completed()
            if not math.isclose(score,result.value,rel_tol=0,abs_tol=EPS): raise ValueError('explicit Split/full objective mismatch')
            before=window.now()
            try: accepted=offer(result.routes,window)
            finally: event['audit_s']+=window.now()-before
            record['accepted']=accepted
            if accepted:
                incumbent,best=result.routes,score; event['accepted']+=1
                record['accepted_U']=best
            window.completed()
        event['status']='EXHAUSTED'
    except LocalDeadline:
        event.update(status='TRUNCATED',truncated=True)
    except BaseException as exc:
        event.update(status='FAILED',error=type(exc).__name__+': '+str(exc)); raise
    finally:
        event.update(elapsed_s=window.now()-window.start,overrun_s=max(0.,window.now()-window.deadline),
                     returned_U=best,returned_routes=incumbent)
    return incumbent,best
