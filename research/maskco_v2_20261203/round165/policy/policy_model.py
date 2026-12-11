"""Select a route group with a frozen, strict-benefit regression ensemble."""
from time import perf_counter
import numpy as np
from scipy.stats import rankdata


def ensemble(x, trees, base):
    result = np.full(len(x), base)
    for tree in trees:
        for i in range(len(x)):
            node = 0
            while tree[node, 0] >= 0:
                feature = int(tree[node, 0])
                branch = 2 if x[i, feature] <= tree[node, 1] else 3
                node = int(tree[node, branch])
            result[i] += tree[node, 4]
    return result


class Selector:
    def __init__(self, task, spec, compiled, mode):
        self.task, self.mode = task, mode
        self.trees, self.base = np.array(spec["trees"]), spec["base"]
        self.compiled = compiled
        self.nodes = np.asarray(task.ins["nodes"])
        self.parent = None
        self.calls = self.seconds = 0

    def describe(self, ids):
        selected = set(ids)
        affected = sorted({self.owner[i] for i in ids})
        released = saved = internal = complete = 0
        for j in affected:
            route = self.parent[j]
            kept = tuple(i for i in route if i not in selected)
            after = self.task.route(kept) if kept else None
            if after and not after.feasible:
                raise ValueError("Strict partial route infeasible")
            released += (after.net_benefit if after else 0.) - self.task.route(tuple(route)).net_benefit
            complete += not kept
            for i in route:
                if i in selected:
                    saved += self.savings[i]
                    released += self.task.model.price * self.nodes[i, 3]
                    internal += int(self.successor[i] in selected)
        return (saved, released, len(affected), internal, complete, self.nodes[ids, 3].sum(),
                (self.nodes[ids, 5] - self.nodes[ids, 4]).mean(), self.distance[0, ids].mean())

    def choose(self, rng, near, peers, distance, parent):
        tick = perf_counter()
        self.distance = distance
        if self.parent is not parent:
            n = len(distance)
            self.parent = parent
            self.owner = np.zeros(n, dtype=int)
            pred = np.zeros(n, dtype=int)
            self.successor = np.zeros(n, dtype=int)
            for j, route in enumerate(parent):
                ids = list(route)
                self.owner[ids] = j
                pred[ids] = (0, *route[:-1])
                self.successor[ids] = (*route[1:], 0)
            idx = np.arange(n)
            self.savings = distance[pred, idx] + distance[idx, self.successor] - distance[pred, self.successor]
        anchors = rng.choice(len(distance) - 1, size=8, replace=False) + 1
        groups = []
        for a in anchors:
            current = self.owner[a]
            minima = np.full(len(parent), np.inf)
            np.minimum.at(minima, self.owner[1:], distance[a, 1:])
            minima[current] = -1.
            ids = [int(a)]
            for rr in np.argsort(minima, kind="stable"):
                ordered = sorted((v for v in parent[rr] if v != a), key=lambda v:(distance[a, v],v))
                ids.extend(ordered[:18 - len(ids)])
                if len(ids) == 18:
                    break
            groups.append(ids)
        x = (rankdata([self.describe(ids) for ids in groups], method="average", axis=0) - 1.) / 7.
        best = int(self.compiled(x, self.trees, self.base).argmax())
        self.calls += 1
        self.seconds += perf_counter() - tick
        return groups[best if self.mode == "economic_policy" else 0]
