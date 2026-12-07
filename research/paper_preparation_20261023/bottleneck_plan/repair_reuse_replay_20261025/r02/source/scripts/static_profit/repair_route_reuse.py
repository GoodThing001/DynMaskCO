"""Repair-local insertion reuse with the unchanged global B shortlist and oracle."""
import heapq
import itertools
import math

import numpy as np

from experiment_scope import require_operation
from profit_search import check_time


class ReuseInsertionIndex:
    def __init__(self, task, routes, heatmap, topk, deadline=math.inf, stats=None):
        self.task, self.routes, self.heatmap = task, routes, heatmap
        self.topk, self.deadline = topk, deadline
        self.stats = stats if stats is not None else {}
        self.geometry = [self._geometry(rid, r) for rid, r in enumerate(routes)]
        self.positions = {}; self.exact = {}

    def count(self, name, n=1):
        self.stats[name] = self.stats.get(name, 0) + n

    def _geometry(self, rid, route):
        load = sum(self.task.ins['nodes'][i][3] for i in route)
        edges = np.asarray([(rid, pos, a, b, load) for pos, (a, b) in
            enumerate(zip((0,) + tuple(route), tuple(route) + (0,)))], np.int64)
        return edges

    def route_positions(self, customer, rid):
        key = (customer, rid)
        if key in self.positions:
            self.count('position_rows_reused')
            return self.positions[key]
        edges = self.geometry[rid]
        if int(edges[0, 4]) + self.task.ins['nodes'][customer][3] > 20000:
            entries = ()
        else:
            rr, pos, a, b, _ = edges.T
            priority = self.heatmap[a, customer] + self.heatmap[customer, b] - self.heatmap[a, b]
            order = np.lexsort((pos, rr, -priority))
            entries = tuple((-float(priority[j]), int(rr[j]), int(pos[j]), int(a[j]), int(b[j])) for j in order)
            self.count('priorities_computed', len(entries))
        self.positions[key] = entries
        self.count('position_rows_built')
        return entries

    def shortlist(self, customer):
        lists = [self.route_positions(customer, rid) for rid in range(len(self.routes))]
        # Each input is sorted by the original (-priority, route_id, position).
        # Only the global first topk entries are evaluated, including newly entering entries.
        chosen = tuple(itertools.islice(heapq.merge(*lists), self.topk))
        self.last_top = chosen
        self.count('global_topk_merges')
        self.count('ranked_positions', sum(map(len, lists)))
        return chosen

    def options(self, customer):
        chosen = self.shortlist(customer); choices = []
        for neg_priority, rid, pos, a, b in chosen:
            check_time(self.deadline)
            self.count('exact_positions')
            key = (customer, rid, pos)
            if key in self.exact:
                result = self.exact[key]; self.count('exact_options_reused')
            else:
                old = self.routes[rid]; new = old[:pos] + (customer,) + old[pos:]
                score = self.task.route(new)
                result = (score.net_benefit - self.task.route(old).net_benefit, rid, pos, new) if score.feasible else None
                self.exact[key] = result; self.count('exact_options_computed')
            if result is not None:
                choices.append(result)
        single = self.task.route((customer,))
        if single.feasible and len(self.routes) < 100:
            choices.append((single.net_benefit, len(self.routes), 0, (customer,)))
        choices.sort(key=lambda v: (-v[0], v[1], v[2]))
        return choices

    def changed(self, customer, rid):
        if rid == len(self.geometry):
            self.geometry.append(self._geometry(rid, self.routes[rid]))
            self.count('new_routes')
        else:
            self.geometry[rid] = self._geometry(rid, self.routes[rid])
        old = [key for key in self.positions if key[0] == customer or key[1] == rid]
        for key in old:
            del self.positions[key]
        old_exact = [key for key in self.exact if key[0] == customer or key[1] == rid]
        for key in old_exact:
            del self.exact[key]
        self.count('invalidated_position_rows', len(old))
        self.count('invalidated_exact_options', len(old_exact))
        self.count('changed_route_updates')

    def close(self):
        self.positions.clear(); self.exact.clear(); self.geometry.clear()
        self.task = self.routes = self.heatmap = None


def repair_reuse(task, partial, removed, *, heatmap, topk=8, regret=True,
                 deadline=math.inf, stats=None, trace=None):
    require_operation('search')
    routes, pending = list(partial), sorted(removed)
    index = None
    try:
        while pending:
            check_time(deadline)
            if index is None:
                index = ReuseInsertionIndex(task, routes, heatmap, topk, deadline, stats)
            if trace is not None:
                trace.begin(routes)
            decisions = []
            for customer in pending:
                check_time(deadline)
                choices = index.options(customer)
                if not choices:
                    raise ValueError('singleton-feasible cohort must permit completion with K=n')
                priority = choices[0][0] - choices[1][0] if regret and len(choices) > 1 else choices[0][0]
                decisions.append((priority, -customer, customer, choices[0]))
                if trace is not None:
                    trace.option(routes, customer, choices, priority, index)
                if not regret:
                    break
            _, _, customer, (_, rid, pos, new) = max(decisions)
            if rid == len(routes):
                routes.append(new)
            else:
                routes[rid] = new
            pending.remove(customer)
            index.changed(customer, rid)
        result = tuple(routes)
        task.evaluate(result)
        return result
    finally:
        if index is not None:
            index.close()
