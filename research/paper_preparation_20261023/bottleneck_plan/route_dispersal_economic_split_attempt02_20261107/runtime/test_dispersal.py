"""Artificial result-changing cases for the fixed whole-route dispersal."""
from types import SimpleNamespace
import time

from dispersal_core import disperse, retain_state
from phase_a_replay import ReplayQuota


class Task:
    def __init__(self):
        self.ins = {'distance': [[0 if i == j else 1 for j in range(7)] for i in range(7)]}
        self.calls = 0
        self.audits = 0

    def route(self, route):
        self.calls += 1
        nodes = set(route)
        if route == (1, 2):
            return SimpleNamespace(feasible=True, net_benefit=10.)
        if {3, 4} <= nodes and not ({5, 6} & nodes):
            return SimpleNamespace(feasible=True, net_benefit=100. - 15*(1 in nodes) + 10*(2 in nodes))
        if {5, 6} <= nodes and not ({3, 4} & nodes):
            return SimpleNamespace(feasible=True, net_benefit=100. - 5*(1 in nodes) + 30*(2 in nodes))
        return SimpleNamespace(feasible=False, net_benefit=0.)

    def evaluate(self, routes, *, audit=False):
        flat = [v for route in routes for v in route]
        if sorted(flat) != list(range(1, 7)):
            raise ValueError('coverage')
        scores = [self.route(tuple(route)) for route in routes]
        if not all(r.feasible for r in scores):
            raise ValueError('infeasible')
        if audit:
            self.audits += 1
        return {'net_benefit_U': sum(r.net_benefit for r in scores)}


def test_beam_and_full_solution():
    initial = ((1, 2), (3, 4), (5, 6))
    task = Task()
    m = disperse(initial, task, width=16, deadline=float('inf'), requests=lambda: task.calls,
                 expected=range(1, 7), input_U=210.)
    assert m['accepted'] and m['candidate_U'] == 215.
    assert len(m['routes']) == 2 and {1, 2} <= {v for route in m['routes'] for v in route}
    assert all(any(x in route for x in (1, 2)) for route in m['routes'])
    assert task.audits >= 2
    task = Task()
    j = disperse(initial, task, width=1, deadline=float('inf'), requests=lambda: task.calls,
                 expected=range(1, 7), input_U=210.)
    assert not j['accepted'] and j['routes'] == initial


def test_deadline_reverts_and_counts():
    initial = ((1, 2), (3, 4), (5, 6))
    task = Task()
    result = disperse(initial, task, width=16, deadline=time.perf_counter(),
                      requests=lambda: task.calls, expected=range(1, 7))
    assert result['truncated'] and not result['accepted'] and result['routes'] == initial
    quota = ReplayQuota(); quota.route(); quota.independent_route()
    try:
        quota.route()
        raise RuntimeError('artificial audit failure')
    except RuntimeError:
        assert quota.snapshot()['stage_a_strict'] == 2
        assert quota.snapshot()['independent'] == 1


def test_two_customers_same_receiver():
    class ThreeCustomerTask(Task):
        def __init__(self):
            super().__init__()
            self.ins['distance'] = [[0 if i == j else 1 for j in range(8)] for i in range(8)]

        def route(self, route):
            self.calls += 1
            nodes = set(route)
            if route == (1, 2, 7):
                return SimpleNamespace(feasible=True, net_benefit=10.)
            if {3, 4} <= nodes and not ({5, 6, 7} & nodes):
                return SimpleNamespace(feasible=True,
                    net_benefit=100. - 5*(1 in nodes) - 5*(2 in nodes) + 30*({1, 2} <= nodes))
            if {5, 6} <= nodes and not ({1, 2, 3, 4} & nodes):
                return SimpleNamespace(feasible=True, net_benefit=100. - 5*(7 in nodes))
            return SimpleNamespace(feasible=False, net_benefit=0.)

        def evaluate(self, routes, *, audit=False):
            flat = [v for route in routes for v in route]
            if sorted(flat) != list(range(1, 8)):
                raise ValueError('coverage')
            scores = [self.route(tuple(route)) for route in routes]
            if not all(r.feasible for r in scores):
                raise ValueError('infeasible')
            if audit:
                self.audits += 1
            return {'net_benefit_U': sum(r.net_benefit for r in scores)}

    task = ThreeCustomerTask()
    result = disperse(((1, 2, 7), (3, 4), (5, 6)), task, width=16,
        deadline=float('inf'), requests=lambda: task.calls, expected=range(1, 8), input_U=210.)
    assert result['accepted'] and result['candidate_U'] == 215.
    assert any({1, 2, 3, 4} == set(route) for route in result['routes'])
    assert any({5, 6, 7} == set(route) for route in result['routes'])
    assert len(result['routes']) == 2


def test_duplicate_state_keeps_best_delta():
    routes = ((3, 1, 4), (5, 6))
    used = frozenset({1})
    states = {}
    assert not retain_state(states, (routes, used, -5.))
    assert retain_state(states, (routes, used, -7.))
    assert retain_state(states, (routes, used, -3.))
    assert len(states) == 1 and states[routes, used][2] == -3.


def test_audit_crosses_deadline():
    class SlowAudit(Task):
        def evaluate(self, routes, *, audit=False):
            result = super().evaluate(routes, audit=audit)
            if audit and self.audits == 2:
                time.sleep(.51)
            return result
    task = SlowAudit()
    initial = ((1, 2), (3, 4), (5, 6))
    result = disperse(initial, task, width=16, deadline=float('inf'),
                      requests=lambda: task.calls, expected=range(1, 7), input_U=210.)
    assert task.audits >= 2 and result['truncated']
    assert not result['accepted'] and result['routes'] == initial


if __name__ == '__main__':
    test_beam_and_full_solution()
    test_deadline_reverts_and_counts()
    test_two_customers_same_receiver()
    test_duplicate_state_keeps_best_delta()
    test_audit_crosses_deadline()
    print('PASS_DISPERSAL_ARTIFICIAL')
