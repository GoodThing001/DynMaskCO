"""Evaluate joint cross-route exchanges with independently optimized economic insertions."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round21", "round16")]
from swap_opportunities import registered, parent, FreightDevTask, JitOptions, local_split_value, np, exact, psutil, write


def candidates(task, routes):
    engine = JitOptions(task)
    prices = [task.route(route).net_benefit for route in routes]
    total = sum(prices)
    cached = {}

    def best_insertion(remainder, customer):
        best, selected, selected_pos = -np.inf, None, None
        for pos in range(len(remainder) + 1):
            order = remainder[:pos] + (customer,) + remainder[pos:]
            if order not in cached:
                cached[order] = float(local_split_value(engine.nodes, engine.distances, engine.params,
                                                        np.asarray(order, dtype=np.int32)))
            value = cached[order]
            if value > best + 1e-7:
                best, selected, selected_pos = value, order, pos
        return best, selected, selected_pos

    base = tuple(node for route in routes for node in route)
    dist = np.asarray(task.ins["distance"])
    initial_length = sum(dist[a, b] for a, b in zip((0, *base), (*base, 0)))
    records = []
    for i, left in enumerate(routes):
        for j in range(i + 1, len(routes)):
            right = routes[j]
            for ia, a in enumerate(left):
                lrem = left[:ia] + left[ia + 1:]
                for ib, b in enumerate(right):
                    rrem = right[:ib] + right[ib + 1:]
                    lvalue, lroute, lpos = best_insertion(lrem, b)
                    rvalue, rroute, rpos = best_insertion(rrem, a)
                    blocks = list(routes)
                    blocks[i], blocks[j] = lroute, rroute
                    order = tuple(node for route in blocks for node in route)
                    length = sum(dist[x, y] for x, y in zip((0, *order), (*order, 0)))
                    records.append(dict(customers=[a, b], route_indices=[i, j], insertion_positions=[lpos, rpos],
                                        order=order, bound_U=total - prices[i] - prices[j] + lvalue + rvalue,
                                        distance_gain=initial_length - length))
    return base, records, len(cached)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    cases, inputs, native_records = registered()
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "plan.json", dict(cases=cases, parent_kinds=["bound", "v1"], seed=72344,
                                           pool=dict(economic=128, distance=64, random=64), cpu=[5]))
    started = perf_counter()
    reports = []
    for kind_index, kind in enumerate(("bound", "v1")):
        for index, case in enumerate(cases):
            task = FreightDevTask(case)
            routes, audit, source, _ = parent(task, case, kind, inputs[case], native_records[case])
            begin = perf_counter()
            base, proposals, cache_count = candidates(task, routes)
            reference = exact(task, base)
            bounds = np.asarray([row["bound_U"] for row in proposals])
            distances = np.asarray([row["distance_gain"] for row in proposals])
            first = np.argsort(-bounds, kind="stable")[:128].tolist()
            used = set(first)
            second = [int(i) for i in np.argsort(-distances, kind="stable") if i not in used][:64]
            used.update(second)
            remaining = [i for i in range(len(proposals)) if i not in used]
            rng = np.random.default_rng([72344, kind_index, index])
            selected = first + second + list(map(int, rng.choice(remaining, 64, replace=False)))
            audited_orders = {}
            actions = []
            for slot in selected:
                row = proposals[slot]
                order = row["order"]
                if sorted(order) != list(range(1, 101)):
                    raise ValueError("Joint exchange changed original customer coverage")
                if order not in audited_orders:
                    audited_orders[order] = exact(task, order)
                value = audited_orders[order]
                if row["bound_U"] > value["strict_U"] + 1e-7:
                    raise ValueError("Feasible economic exchange bound exceeds whole-order optimum")
                actions.append(dict(row, **value, gain_over_parent_U=value["strict_U"] - audit["net_benefit_U"],
                                    gain_U=value["strict_U"] - reference["strict_U"]))
            best = max(actions, key=lambda row: row["strict_U"])
            report = dict(case=case, parent_kind=kind, source_parent=source,
                          identity=task.identity(), source_node_ids=task.source_node_ids,
                          parent_routes=routes, parent_U=audit["net_benefit_U"], reference_U=reference["strict_U"],
                          proposed_customer_pairs=len(proposals), cached_local_orders=cache_count,
                          certified_positive_pairs=int((bounds > reference["strict_U"] + 1e-7).sum()),
                          independently_audited_orders=len(audited_orders),
                          best_edit_gain_U=max(0.0, best["gain_U"]), best_action=best,
                          positive_selected_pairs=sum(row["gain_U"] > 1e-7 for row in actions),
                          elapsed_s=perf_counter() - begin, actions=actions)
            write(args.output / f"{kind}_{case}.json", report)
            reports.append({k: v for k, v in report.items() if k not in ("actions", "best_action", "parent_routes", "source_node_ids", "identity")})
            print(kind, case, "best", report["best_edit_gain_U"], "certificates", report["certified_positive_pairs"], flush=True)
            task.route.cache_clear()
    write(args.output / "summary.json", dict(status="COMPLETE", parents=len(reports), cases=reports,
                                              elapsed_s=perf_counter() - started))


if __name__ == "__main__":
    main()
