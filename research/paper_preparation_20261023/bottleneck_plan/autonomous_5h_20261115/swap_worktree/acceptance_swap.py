"""Artificial acceptance for complete-move economics and truncation handling."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

REFERENCE = Path(__file__).resolve().parents[2] / "paired_route_repair_20261115"
sys.path.insert(0, str(REFERENCE))

from ejection import SearchLimit
from economic_swap import MoveSearch, polish


class Task:
    def __init__(self, scores, allowed_lengths=None):
        self.scores = scores
        self.allowed_lengths = allowed_lengths
        self.ins = dict(distance=[[abs(i-j) for j in range(5)] for i in range(5)])
        self.cut = False
        self.cut_after = None
        self.audit_late = False
        self.clock = 0.0

    def route(self, route):
        if self.cut:
            raise SearchLimit("SOFT_REQUEST_LIMIT")
        route = tuple(route)
        if route == self.cut_after:
            self.cut = True
        return SimpleNamespace(feasible=self.allowed_lengths is None or len(route) in self.allowed_lengths,
                               net_benefit=self.scores.get(route, 0.0))

    def evaluate(self, routes, audit=False):
        if self.audit_late:
            self.clock = 3.0
        return dict(net_benefit_U=sum(self.scores.get(tuple(r), 0.0) for r in routes),
                    independently_audited=True)


def main():
    cases = []
    task = Task({(1,2,3): 25.0})
    result = polish(task, ((1,), (2,3)), 0, start=0, deadline=2, now=lambda:task.clock)
    assert result["history"][0]["gain_U"] == 25
    assert len(result["history"][0]["routes"]) == 1
    cases.append("singleton relocation")

    task = Task({(3,2): 40.0, (1,4): 60.0}, {1,2})
    result = polish(task, ((1,2), (3,4)), 0, start=0, deadline=2, now=lambda:task.clock)
    assert result["history"][0]["move"] == "SWAP_STAR"
    assert result["history"][0]["gain_U"] == 100
    assert sorted(c for r in result["history"][0]["routes"] for c in r) == [1,2,3,4]
    cases.append("strict two-sided independent insertion")

    task = Task({(1,2,3): 25.0})
    task.cut_after = (1,2,3)
    result = polish(task, ((1,), (2,3)), 0, start=0, deadline=2, now=lambda:task.clock)
    assert result["history"][0]["gain_U"] == 25
    assert result["history"][0]["retained_after_cut"]
    cases.append("complete relocation retained at next-request cutoff")

    task = Task({(3,2): 40.0, (1,4): 60.0}, {1,2})
    task.cut_after = (3,2)
    result = polish(task, ((1,2),(3,4)), 0, start=0, deadline=2, now=lambda:task.clock)
    assert result["history"][0]["gain_U"] == 100
    assert result["history"][0]["retained_after_cut"]
    cases.append("complete swap retained during second-side enumeration")

    task = Task({(3,2): 40.0, (1,4): 60.0}, {1,2})
    search = MoveSearch(task, 2, lambda:0)
    old = (0.0, 0.0)
    search.offer(((1,2),(3,4)), 0, old, 0,1,(3,2),(1,4),40,60,"SWAP_STAR",(1,3))
    search.counts["route_requests"] = 180_000
    try:
        search.score((2,))
        raise AssertionError("quota cutoff absent")
    except SearchLimit:
        assert search.best[0] == 100
    cases.append("complete swap persists at request limit")

    task = Task({(1,2,3): 25.0})
    result = polish(task, ((1,), (2,3)), 0, start=0, deadline=0, now=lambda:0)
    assert not result["history"]
    cases.append("deadline excludes unstarted search")

    task = Task({(1,2,3): 25.0})
    task.audit_late = True
    result = polish(task, ((1,), (2,3)), 0, start=0, deadline=2, now=lambda:task.clock)
    assert not result["history"] and result["late"]
    cases.append("late independent audit excluded")
    output = dict(status="PASS", cases=cases, real_route_evaluations=0,
                  total_soft_requests=180000, maximum_acceptances=2)
    Path(__file__).with_name("local_acceptance.json").write_text(json.dumps(output,indent=2),encoding="utf8")
    print(json.dumps(output))


if __name__ == "__main__":
    main()
