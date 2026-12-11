"""Select a complete fleet from routes seen before the terminal time reserve."""
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import pandas as pd
from scipy.sparse import csc_matrix

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path[:0] = list(map(str, (V2 / "round146", V2 / "round153", V2 / "round142",
                        V2.parents[1] / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask
from recombine import solve as binary_partition, warm


def select(task, history, stop=58., allowance=2.):
    start = perf_counter()
    deadline = start + allowance
    samples = {}
    for event in history:
        if event["elapsed_s"] > stop:
            break
        samples[int(event["elapsed_s"])] = event
    parent = list(samples.values())[-1]
    columns = {}
    seen = set()
    for event in reversed(samples.values()):
        for nodes in event["routes"]:
            route = tuple(nodes)
            if route in seen:
                continue
            seen.add(route)
            value = task.route(route)
            if not value.feasible:
                raise ValueError("Infeasible route in a strictly accepted fleet")
            coverage = tuple(sorted(route))
            old = columns.get(coverage)
            if old is None or value.net_benefit > old[1]:
                columns[coverage] = (route, value.net_benefit)
        if perf_counter() >= deadline:
            break
    result = dict(parent_U=parent["U"], chosen_U=parent["U"], columns=len(columns), examined=len(seen),
                  windows=len(samples), solver_status=None, paid_s=None, selected_routes=None)
    if perf_counter() < deadline and len(columns) > len(parent["routes"]):
        col_sizes = [len(nodes) for nodes in columns]
        ids = [customer - 1 for nodes in columns for customer in nodes]
        idx = np.repeat(np.arange(len(columns)), col_sizes)
        matrix = csc_matrix((np.ones(len(ids)), (ids, idx)), shape=(len(task.ins["nodes"])-1, len(columns)))
        cargo = [node[3] for node in task.ins["nodes"]]
        costs = [task.model.price * sum(cargo[i] for i in nodes) - value for nodes, (_, value) in columns.items()]
        remaining = deadline - perf_counter() - .02
        if remaining > .01:
            solved = binary_partition(costs, matrix, remaining)
            result["solver_status"] = int(solved.status)
            if solved.x is not None and perf_counter() < deadline:
                chosen = np.flatnonzero(solved.x > .5)
                if np.all(matrix[:, chosen].sum(axis=1) == 1):
                    choices = list(columns.values())
                    routes = tuple(choices[i][0] for i in chosen)
                    value = task.evaluate(routes, audit=True)["net_benefit_U"]
                    if perf_counter() <= deadline and value > parent["U"] + 1e-6:
                        result.update(chosen_U=value, selected_routes=routes)
    result["paid_s"] = perf_counter() - start
    return result


def main():
    warm()
    panel = json.loads((V2 / "external_scale01/panel.json").read_text())
    traces = HERE.parent / "combined/main01"
    results, fleets = [], []
    for row in panel:
        if row["N"] not in (500,1000):
            continue
        for f in sorted(traces.glob(f"{row['case']}_*_reuse_spatial18.json.gz")):
            with gzip.open(f, "rt") as stream:
                trace = json.load(stream)
            result = select(ProjectionTask(row), trace["history"])
            identity = {key:trace[key] for key in ("case","mother","source","N","seed")}
            fleet = result.pop("selected_routes")
            if fleet:
                fleets.append(dict(identity,routes=fleet,U=result["chosen_U"]))
            results.append(dict(identity, **result, terminal_U=trace["terminal_U"],
                                delta_U=result["chosen_U"]-trace["terminal_U"]))
    frame = pd.DataFrame(results)
    frame.to_csv(HERE / "paired.csv", index=False)
    with gzip.open(HERE / "selected_fleets.json.gz", "wt", encoding="utf-8") as out:
        json.dump(fleets, out)
    groups = frame.groupby(["N","source","mother"]).delta_U.mean()
    print(groups.to_string())
    for n, vals in groups.groupby(level=0):
        source = vals.groupby(level=1).mean()
        print(n, source.to_dict(), "wins", (vals>.01).sum(), "gate", min(source)>=10 and (vals>.01).sum()>=6)


if __name__=="__main__":
    main()
