"""Artificial reproduction of a complete candidate lost at a donor request limit."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "route_ejection_prepared_20261113"))
import ejection
import reinsertion


class Task:
    ins = dict(distance=[[0, 1, 1], [1, 0, 1], [1, 1, 0]],
               nodes=[(i, 0, 0, 1, 0, 20, 0) for i in range(3)])
    model = SimpleNamespace(price=100.)

    def route(self, route):
        return SimpleNamespace(feasible=True, net_benefit=190. if len(route)==2 else 80.)

    def evaluate(self, routes, *, audit):
        assert audit and sorted(c for route in routes for c in route) == [1, 2]
        return dict(net_benefit_U=sum(self.route(r).net_benefit for r in routes),
                    independently_audited=True)


def main():
    task = Task()
    routes = ((1,), (2,))
    args = dict(start=0., deadline=3., now=lambda: 0.)
    original_check = ejection.Search.check

    def request_cap(self):
        if self.counts["route_requests"]-self.donor_requests >= 2:
            raise ejection.SearchLimit("DONOR_REQUEST_LIMIT")
        original_check(self)

    with patch.object(ejection.Search, "check", request_cap):
        old = ejection.polish(task, routes, 160., 0, **args)
        fixed = reinsertion.polish(task, routes, 160., 0, **args)
    assert not old["history"]
    assert fixed["history"][0]["gain_U"] == 30.
    assert fixed["history"][0]["retained_after_cut"]
    assert fixed["cuts"][0]["customer_step"] == fixed["cuts"][0]["pending_total"] == 1
    assert fixed["cuts"][0]["best_complete_U"] == 190.
    without_cut = reinsertion.polish(task, routes, 160., 0, **args)
    assert without_cut["history"][0]["routes"] == fixed["history"][0]["routes"]
    assert not without_cut["cuts"]
    many = tuple((i,) for i in range(1, 21))
    distance = [[abs(i-j) for j in range(21)] for i in range(21)]
    original = reinsertion.donor_order(many, distance, False)
    expanded = reinsertion.donor_order(many, distance, True)
    assert expanded[:4] == original
    assert len({entry[2] for entry in expanded}) == 12
    print("PASS: retained and independently audited +30 U under the original request limit.")


if __name__ == "__main__":
    main()
