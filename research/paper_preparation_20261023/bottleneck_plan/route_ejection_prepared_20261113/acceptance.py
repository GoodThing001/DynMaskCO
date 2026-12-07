"""Artificial acceptance for the route kernel and campaign decisions."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from ejection import Search, polish
from make_plan import HERE, read
from report import decision
from stage_plan import save, stage_plan


class Task:
    def __init__(self, routes, legal, value, *, late=None):
        n = max(x for route in routes for x in route)
        self.ins = dict(nodes=[(i, 0, 0, 1, 0, 100+i, 0) for i in range(n+1)],
                        distance=[[float(i!=j) for j in range(n+1)] for i in range(n+1)])
        self.model = SimpleNamespace(price=100.)
        self.legal, self.value = set(legal), value
        self.coverage = sorted(x for r in routes for x in r)
        self.late = late
        self.audits = 0

    def route(self, route):
        return SimpleNamespace(feasible=route in self.legal, net_benefit=self.value(route))

    def evaluate(self, routes, *, audit):
        assert sorted(c for route in routes for c in route)==self.coverage
        assert all(route in self.legal for route in routes)
        assert audit
        self.audits += 1
        if self.late is not None:
            self.late[0] = 10.
        return dict(net_benefit_U=sum(self.value(r) for r in routes), independently_audited=True)


def kernel():
    original = ((1, 2, 3, 4, 5), (6, 7), (8, 9), (10,))
    legal = {*original, (1, 7), (6, 9), (8, 10), (8, 10, 2), (8, 10, 2, 3),
             (8, 10, 2, 3, 4), (8, 10, 2, 3, 4, 5)}
    expected = ((1, 7), (6, 9), (8, 10, 2, 3, 4, 5))
    value = lambda route: 100*len(route)-10-(15 if route==(1, 7) else 0)+(30 if route==expected[-1] else 0)
    task = Task(original, legal, value)
    for depth in (0, 1):
        assert Search(task, 10, lambda: 0.).eliminate(original, 0, depth)==[]
    closed = Search(task, 10, lambda: 0.).eliminate(original, 0, 2)
    assert closed==[(985, expected, ((1, 6, 6, 8),))]
    gain = polish(task, original, 960, 2, start=0., deadline=10., now=lambda: 0.)
    assert gain["history"][0]["routes"]==expected and gain["history"][0]["gain_U"]==25
    assert task.audits==1
    lower = Task(original, legal, lambda r: value(r)-(50 if r==expected[-1] else 0))
    assert not polish(lower, original, 960, 2, start=0., deadline=10., now=lambda: 0.)["history"]
    clock = [0.]
    late = Task(original, legal, value, late=clock)
    result = polish(late, original, 960, 2, start=0., deadline=5., now=lambda: clock[0])
    assert result["late"] and not result["history"] and late.audits==1
    assert not polish(task, original, 960, 2, start=0., deadline=.05, now=lambda: 0.)["history"]


def stages():
    probe = {(f"XTW-n{i}", str(i), seed): {
        "INPUT": dict(U=0, depot_km=100, ejection=False),
        "E0": dict(U=30, depot_km=90, ejection=False),
        "E1": dict(U=145, depot_km=80, ejection=True),
        "E2": dict(U=150, depot_km=80, ejection=True)}
        for i, seed in product(range(11), range(3))}
    assert decision("probe", probe)["selected"]=="E2"
    for row in probe.values():
        row["E1"]["ejection"] = row["E2"]["ejection"] = False
    assert decision("probe", probe)["decision"]=="STOP_MECHANISM_SCREEN"
    online = {(geo, geo, 1): {arm: dict(U=u, depot_km=100-u/10, ejection=arm=="EJECTION")
              for arm, u in (("EJECTION", 60), ("ALNS", 30), ("OFS_C", 20),
                             ("TAIL_LABELLED", 25), ("E0", 30))}
              for geo in ["R", "RC", *(f"XTW-n{i}" for i in range(11))]}
    assert decision("dev", online)["decision"]=="RUN_CONFIRMATION"
    online["XTW-n0", "XTW-n0", 1]["OFS_C"]["U"] = 100
    assert decision("dev", online)["decision"]=="STOP_DEVELOPMENT"


def main():
    kernel()
    stages()
    resource = dict(cpu=0, gpu=None, threads=1)
    with TemporaryDirectory(dir=HERE) as tmp:
        for phase, length in (("probe", 213), ("dev", 355)):
            folder = Path(tmp)/phase
            folder.mkdir()
            plan = stage_plan(phase, folder, 2, resource)
            assert len(plan["cells"])==length
            scope = read(folder/"scope.json")
            assert len(scope["artifacts"])==(phase!="probe")
            assert "train" not in scope["operations"]
    save(HERE/"local_acceptance.json", dict(status="PASS", checked=[
        "five-customer donor requires two ejections",
        "partial negative contribution can close at a net gain",
        "whole-solution loss, late audit and exhausted time",
        "matching replay and development gates",
        "213 replay slots and 355 development slots, scope and request pools"]))
    print("Artificial acceptance PASS")


if __name__=="__main__":
    main()
