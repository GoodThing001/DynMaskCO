"""Artificial segment and deadline checks for the fixed T/F comparison."""
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_core import Budget, SplitWork, StrictArcProvider
from swap_split_core import after_split, joint_split, select_swap
from split_search import AfterBAccept


@dataclass
class Route:
    feasible: bool
    net_benefit: float = 0.0
    reason: str = "ARTIFICIAL"


def artificial():
    d = [[20.0] * 5 for _ in range(5)]
    for i in range(5):
        d[i][i] = 0.0
    d[0][1], d[0][2], d[3][0], d[2][0] = 10.0, 1.0, 1.0, 10.0
    for a, b in ((1, 2), (2, 3), (2, 1), (1, 3)):
        d[a][b] = 1.0
    values = {(1, 2): 10.0, (3, 4): 10.0, (4,): 1.0,
              (2, 1, 3): 30.0}
    def route(r):
        r = tuple(r)
        if r == (1, 2, 3):
            return Route(False)
        return Route(True, values.get(r, -100.0))
    return d, route


def test_core():
    d, route = artificial()
    assert select_swap((1, 2, 3), d)["route"] == (2, 1, 3)
    tie = [[20.0] * 4 for _ in range(4)]
    for i in range(4):
        tie[i][i] = 0.0
    tie[0][1], tie[0][2] = 10.0, 5.0
    tie[3][0], tie[2][0] = 10.0, 5.0
    for a, b in ((1, 2), (2, 3), (2, 1), (1, 3), (3, 2)):
        tie[a][b] = 1.0
    assert select_swap((1, 2, 3), tie)['end'] == 'first'
    budget = Budget(float("inf"))
    work_t = SplitWork()
    t = joint_split(((1, 2), (3, 4)), StrictArcProvider(route, budget, work_t),
                    expected=(1, 2, 3, 4), budget=budget, work=work_t,
                    bounds=None, distance=d)
    work_f = SplitWork()
    f = after_split(((1, 2), (3, 4)), StrictArcProvider(route, budget, work_f),
                    expected=(1, 2, 3, 4), budget=budget, work=work_f,
                    bounds=None, distance=d)
    assert t[2].routes == ((2, 1, 3), (4,)) and t[2].value == 31.0
    assert f[2].routes == ((1, 2), (3, 4)) and f[2].value == 20.0
    assert t[3]["original_infeasible_variant_feasible"] >= 1
    assert t[3]["changed_boundaries"] == 2 and f[3]["changed_boundaries"] == 0
    assert t[3]["selected_swaps"] == 1 and f[3]["selected_swaps"] == 0


def test_deadline():
    class Clock:
        deadline = 0.0
        events = []
        def elapsed(self):
            return 60.0
    class Recorder:
        def __init__(self):
            self.events = []
        def event(self, event):
            self.events.append(event)
        def progress(self, *args, **kwargs):
            pass
    recorder = Recorder()
    hook = AfterBAccept("T", None, Clock(), recorder, expected=(1, 2, 3),
                        bounds=None, distance=None, snapshot_consumption=lambda: {},
                        serialize_heatmap=lambda _: None, now=lambda: 1.0)
    routes = ((1, 2, 3),)
    assert hook.on_accept(routes, 10.0, source_routes=routes, removed=(),
                          heatmap=None, iteration=1) == (routes, 10.0)
    assert recorder.events[0]["status"] == "DEADLINE_WITH_INPUT_B_RETAINED"


def test_acceptance_hook():
    d, route = artificial()
    class Task:
        def route(self, r):
            return route(r)
        def evaluate(self, routes):
            return dict(net_benefit_U=sum(route(r).net_benefit for r in routes))
    class Clock:
        deadline = float('inf')
        events = []
        def elapsed(self):
            return 10.0
        def offer(self, routes, iteration):
            self.events.append(dict(routes=routes, iteration=iteration))
            return True
    class Recorder:
        def __init__(self):
            self.events = []
        def event(self, event):
            self.events.append(event)
        def progress(self, *args, **kwargs):
            pass
    recorder, clock = Recorder(), Clock()
    hook = AfterBAccept('T', Task(), clock, recorder, expected=(1, 2, 3, 4),
                        bounds=None, distance=d, snapshot_consumption=lambda: {},
                        serialize_heatmap=lambda _: None, now=lambda: 1.0)
    routes, benefit = hook.on_accept(((1, 2), (3, 4)), 20.0,
                                     source_routes=((1, 2), (3, 4)), removed=(),
                                     heatmap=None, iteration=1)
    assert routes == ((2, 1, 3), (4,)) and benefit == 31.0
    assert recorder.events[0]['accepted'] and recorder.events[0]['swap']['changed_boundaries'] == 2
    assert hook.summary()['final_selected_swaps'] == 1


if __name__ == "__main__":
    test_core()
    test_deadline()
    test_acceptance_hook()
    print("PASS directed order, infeasible original, T/F cuts, accepted full solution, deadline incumbent")
