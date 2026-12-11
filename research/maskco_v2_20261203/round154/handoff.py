"""Commit strict economic improvements before the optional, cancellable graph."""

from copy import copy
from multiprocessing import get_context
from time import perf_counter
from types import SimpleNamespace

import midpoint as old
import v1_native
import v2_arms as base


def current(clock):
    event = clock.events[-1]
    return dict(routes=tuple(map(tuple, event['routes'])), U=event['score']['net_benefit_U'],
                global_elapsed_s=event['elapsed_s'])


def graph_worker(connection, row):
    from native_size import ProjectionTask

    task = ProjectionTask(row)
    with base.core.operation_scope(task):
        exact = base.exact_for(base.load_split(), task, base.core.JitOptions(task))
        old.graph_candidate(task, dict(routes=task.initial()), exact, perf_counter(), float('inf'))
        task.route.cache_clear()
        connection.send('ready')
        while True:
            request = connection.recv()
            if request is None:
                break
            parent, started, deadline = request
            task.route.cache_clear()
            reply = old.graph_candidate(task, parent, exact, started, deadline)
            connection.send(reply)
    connection.close()


class GraphProcess:
    """Run graph pricing on the same pinned CPU and stop it at its deadline."""

    def __init__(self, row):
        ctx = get_context('spawn')
        self.connection, other = ctx.Pipe()
        self.process = ctx.Process(target=graph_worker, args=(other, row))
        self.process.start()
        other.close()
        try:
            if not self.connection.poll(240) or self.connection.recv() != 'ready':
                raise RuntimeError('Two-layer graph preparation did not complete')
        except BaseException:
            self.stop()
            raise

    def propose(self, parent, started, deadline):
        if perf_counter() >= deadline:
            return None, 'no_time'
        self.connection.send((parent, started, deadline))
        if not self.connection.poll(max(0., deadline - perf_counter())):
            self.stop()
            return None, 'timeout'
        candidate = self.connection.recv()
        if candidate is None or perf_counter() > deadline:
            return None, 'timeout'
        return candidate, 'priced'

    def stop(self):
        if self.process.is_alive():
            self.process.kill()
        self.process.join()
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()


def intervene(clock, iteration, method, split, graph):
    opened = perf_counter()
    accepted_by = min(clock.deadline, opened + old.WINDOW)
    price_by = accepted_by - old.ACCEPTANCE
    pair_by = price_by - old.GRAPH_RESERVE if graph is not None else price_by
    parent = current(clock)
    task = clock.task
    exact = base.exact_for(split, task, base.core.JitOptions(task))
    economic = []

    def price_and_commit(target, order):
        row = exact(target, order)
        now = perf_counter()
        if now <= pair_by and row['strict_U'] > clock.events[-1]['score']['net_benefit_U'] + base.EPS:
            priced = dict(routes=row['routes'], U=row['strict_U'], global_elapsed_s=now-clock.start,
                          origin='economic')
            if old.offer(clock, priced, iteration, accepted_by, 'MIDPOINT_ECONOMIC'):
                economic.append(dict(priced, accepted_s=clock.events[-1]['elapsed_s']))
        return row

    with base.core.operation_scope(task):
        _, priced_tail, calls, late = base.call_tail(task, parent, price_and_commit,
                                                   clock.start, pair_by, base.proposals)
    graph_parent = current(clock)
    candidate, status = graph.propose(graph_parent, clock.start, price_by) if graph else (None, 'economic_only')
    graph_accepted = (candidate is not None and candidate['U'] > graph_parent['U'] + base.EPS
                      and old.offer(clock, candidate, iteration, accepted_by, 'MIDPOINT_GRAPH'))
    returned = current(clock)
    return dict(method=method, opened_s=opened-clock.start, deadline_s=accepted_by-clock.start,
                pricing_deadline_s=price_by-clock.start, economic_deadline_s=pair_by-clock.start,
                resumed_s=clock.elapsed(), parent=parent, economic=economic, history=priced_tail,
                graph_parent=graph_parent, candidate=candidate, graph_status=status, graph_accepted=graph_accepted,
                returned=returned, committed=bool(economic or graph_accepted),
                economic_calls=calls, economic_late=late)


def run(task, initial, seed, seconds, method, split, native, graph=None):
    receipt = {}

    def effect(clock, provider, index, iteration):
        receipt.update(intervene(clock, iteration, method, split, graph),
                       epoch=index, forwards_before=provider.forward_calls)
        return receipt['returned']['routes'] if receipt['committed'] else None

    namespace = dict(vars(native.pool), _trigger=45., _intervene=effect, _epoch=0,
                     _charged=0., _full_budget=seconds)
    exec(old.instrument(native.pool.__file__), namespace)
    variant = copy(native)
    variant.pool = SimpleNamespace(solve=namespace['solve'])
    result = v1_native.run(task, initial, seed, seconds, variant)
    if not receipt:
        raise ValueError('Native reconstruction missed the scheduled handoff')
    receipt['forwards_after'] = result['forwards'] - receipt['forwards_before']
    return dict(result, midpoint=receipt)
