"""Run the four-neighbour V2 from the archived Solomon P4 starts."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BUNDLE = HERE.parent / "round142_round157/bundle"
V2 = BUNDLE / "research/maskco_v2_20261203"
sys.path[:0] = [str(V2 / "round155"), str(V2 / "round142"),
                str(BUNDLE / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
import run_fast
from run_fast import core, trial
from native_size import ProjectionTask, SizedProvider, prepare
import compact_graph
import handoff
import v1_native
import v2_arms

def work(index, row):
    cpu = row["cpu"]
    os.sched_setaffinity(0, {cpu})
    task = ProjectionTask(row)
    initial, u0 = trial.common(row, task)
    start = perf_counter()
    prepared = prepare(task, HERE.parent / "external_scale01/model_native/n100", False)
    split = v2_arms.prepare(task, initial)
    propose = handoff.GraphProcess.propose

    def bounded(graph, parent, started, deadline):
        tick = perf_counter()
        candidate, status = propose(graph, parent, started, min(deadline, tick + .15))
        if candidate is not None:
            candidate["roundtrip_s"] = perf_counter() - tick
        return candidate, status

    with (patch.object(handoff, "graph_worker", compact_graph.graph_worker),
          patch.object(handoff.GraphProcess, "propose", bounded),
          patch.object(v1_native, "RepairProvider", SizedProvider),
          handoff.GraphProcess(row) as graph):
        setup_s = perf_counter() - start
        task.route.cache_clear()
        tick = perf_counter()
        result = handoff.run(task, initial, row["seed"], 60, "economic_first", split, prepared, graph)
        wall_s = perf_counter() - tick
    result.update(managed_wall_s=wall_s, cpu_affinity=sorted(os.sched_getaffinity(0)), budget_s=60)
    block = dict(case=row["case"], seed=row["seed"], key=str(index), cpu=cpu, N=100, seconds=60)
    fresh = ProjectionTask(row)
    checked = core.audit_arm(fresh, block, "v1", result, initial, u0)
    checked["module"] = trial.audit_phase(fresh, result, formal=True)
    core.write(HERE / "out" / f"{index}.json", dict(block=block, result=result, audit=checked, setup_s=setup_s))
    print(row["case"], row["seed"], result["U"], flush=True)

def main():
    rows = core.read(HERE / "panel.json")
    if len(sys.argv) == 2:
        index = int(sys.argv[1])
        work(index, rows[index])
        return
    if len(rows) != 27:
        raise ValueError("Incomplete experiment matrix")
    (HERE / "out").mkdir(exist_ok=True)
    def run(i):
        if (HERE / "out" / f"{i}.json").exists():
            return 0
        with (HERE / "out" / f"{i}.log").open("a") as f:
            return subprocess.run(["taskset", "-c", str(rows[i]["cpu"]), sys.executable, "-B",
                                  str(Path(__file__).resolve()), str(i)], stdout=f, stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(run, range(len(rows))))
    if any(codes):
        raise RuntimeError(f"Solomon V2 worker exit codes: {codes}")
    if len(list((HERE / "out").glob("*.json"))) != len(rows):
        raise RuntimeError("Incomplete endpoint return")

if __name__ == "__main__":
    main()
