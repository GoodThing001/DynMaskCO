"""Develop the full-objective ALNS with compiled exhaustive insertion scoring."""
import ctypes
from contextlib import nullcontext
import inspect
import json
import math
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]/"_maskco_cross_dataset_20261119"
ARMS = ("python", "native_098", "native_0995", "native_09995")
DECAYS = dict(python=.98, native_098=.98, native_0995=.995, native_09995=.9995)
SEEDS = (68311, 68312)
EXPORT = r'''
EXPORTED int insertion_candidates(const double* nodes, const double* dist,
        const double* p, const int* partial, int customer, int* rids, int* positions,
        double* gains, long long* requests) {
    Economy economy{nodes, dist, p};
    Solution routes = unpack(partial);
    int count = 0;
    for (int rid = 0; rid < int(routes.size()); ++rid) {
        auto& route = routes[rid];
        double mass = 0.;
        for (int i : route) mass += economy.node(i, 3);
        mass += economy.node(customer, 3);
        if (mass > p[6]) continue;
        double before = economy.value(route);
        for (int pos = 0; pos <= int(route.size()); ++pos) {
            route.insert(route.begin()+pos, customer);
            double after = economy.value(route);
            route.erase(route.begin()+pos);
            if (!std::isfinite(after)) continue;
            rids[count] = rid;
            positions[count] = pos;
            gains[count++] = after-before;
        }
    }
    double singleton = economy.value(Route{customer});
    if (std::isfinite(singleton) && routes.size() < customers) {
        rids[count] = int(routes.size());
        positions[count] = 0;
        gains[count++] = singleton;
    }
    requests[0] = economy.calls;
    return count;
}
'''


def stage():
    original = HERE.parent/"fullwall02r1/masked_repair.cpp"
    source = HERE/"classical_insertion.cpp"
    source.write_text(original.read_text()+EXPORT, encoding="utf8")
    subprocess.run(["g++", "-std=c++17", "-O3", "-shared", "-fPIC", str(source),
                    "-o", str(HERE/"classical_insertion.so")], check=True)


class NativeOptions:
    def __init__(self):
        f64 = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
        i32 = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
        i64 = np.ctypeslib.ndpointer(dtype=np.int64, flags="C_CONTIGUOUS")
        self.lib = ctypes.CDLL(str(HERE/"classical_insertion.so"))
        self.lib.insertion_candidates.argtypes = [f64, f64, f64, i32, ctypes.c_int, i32, i32, f64, i64]
        self.lib.insertion_candidates.restype = ctypes.c_int
        self.task = None
        self.calls = self.route_requests = 0

    def __call__(self, task, routes, customer, heatmap=None, topk=8, *,
                 deadline=math.inf, stats=None, fallback=True):
        from profit_search import check_time
        if heatmap is not None:
            raise ValueError("This ALNS oracle evaluates all insertions without neural ranking")
        check_time(deadline)
        if not routes:
            single = task.route((customer,))
            return [(single.net_benefit, 0, 0, (customer,))] if single.feasible else []
        if self.task is not task:
            self.task = task
            model = task.model
            self.nodes = np.ascontiguousarray(task.ins["nodes"], dtype=np.float64)
            self.dist = np.ascontiguousarray(task.ins["distance"], dtype=np.float64)
            self.params = np.array([task.c["routing"]["speed_km_per_min"], model.rate,
                                    model.minimum, model.price, task.c["money"]["distance_U_per_km"],
                                    model.cold, task.c["routing"]["capacity_kg"]], dtype=np.float64)
        buffer = np.full(1001, -1, dtype=np.int32)
        sequence = []
        for route in routes:
            if sequence:
                sequence.append(0)
            sequence.extend(route)
        buffer[:len(sequence)] = sequence
        rids = np.empty(1001, dtype=np.int32)
        positions = np.empty(1001, dtype=np.int32)
        gains = np.empty(1001, dtype=np.float64)
        requests = np.zeros(1, dtype=np.int64)
        count = self.lib.insertion_candidates(self.nodes, self.dist, self.params, buffer,
                                              customer, rids, positions, gains, requests)
        self.calls += 1
        self.route_requests += int(requests[0])
        check_time(deadline)
        choices = []
        for i in range(count):
            rid, pos = int(rids[i]), int(positions[i])
            new = ((customer,) if rid == len(routes) else
                   tuple(routes[rid][:pos])+(customer,)+tuple(routes[rid][pos:]))
            choices.append((float(gains[i]), rid, pos, new))
        choices.sort(key=lambda choice: (-choice[0], choice[1], choice[2]))
        return choices


def configured_search(function, decay):
    code = inspect.getsource(function)
    token = "SimulatedAnnealing(temperature,0.01,0.98)"
    if code.count(token) != 1:
        raise ValueError("Unexpected registered ALNS acceptance configuration")
    code = code.replace(token, f"SimulatedAnnealing(temperature,0.01,{decay!r})")
    namespace = dict(function.__globals__)
    exec(compile(code, str(HERE/"alns_acceptance.py"), "exec"), namespace)
    return namespace[function.__name__]


def admission(task, native, search_module, index):
    original = search_module.insertion_options
    initial = task.initial()
    pairs = []
    maximum = 0.
    for replicate in range(2):
        rng = np.random.default_rng([68300, index, replicate])
        removed = tuple(map(int, rng.choice(np.arange(1, 101), 10, replace=False)))
        partial = search_module.remove_customers(initial, removed)
        for customer in removed:
            left = {(r, p): value for value, r, p, _ in original(task, partial, customer)}
            right = {(r, p): value for value, r, p, _ in native(task, partial, customer)}
            if left.keys() != right.keys():
                raise ValueError("Compiled oracle changed feasible candidate membership")
            error = max(abs(left[key]-right[key]) for key in left)
            maximum = max(maximum, error)
            if error > 1e-6:
                raise ValueError("Compiled insertion gains differ from the strict oracle")
        for regret in (False, True):
            reference = search_module.repair(task, partial, removed, regret=regret)
            with patch.object(search_module, "insertion_options", native):
                candidate = search_module.repair(task, partial, removed, regret=regret)
            a = task.evaluate(reference, audit=True)["net_benefit_U"]
            b = task.evaluate(candidate, audit=True)["net_benefit_U"]
            if abs(a-b) > 1e-6:
                raise ValueError("Full compiled repair differs from the reference objective")
            pairs.append(dict(replicate=replicate, regret=regret, delta_U=b-a,
                              identical_routes=reference == candidate))
    return dict(case=task.ins['name'], insertion_sets=20, max_error_U=maximum, repairs=pairs, passed=True)


def run(index):
    sys.path.insert(0, str(ROOT))
    import compare
    access, core, _, _ = compare.setup("ALNS")
    import profit_search
    import timed_search

    frozen = json.loads((HERE/"tuned.json").read_text())
    case = frozen["cases"][index]
    scope = access.Scope("p7-native-development", frozenset([(0, "train", case)]),
                         frozenset(("search", "initialize")))
    baseline = profit_search.alns_search
    native = NativeOptions()
    with access.restricted_scope(scope):
        checked = admission(core.ProfitTask(case, fold=0, role="train"), native, profit_search, index)
        (HERE/f"admission_{index}.json").write_text(json.dumps(checked, indent=2), encoding="utf8")
        initial = None
        for seed in SEEDS:
            rotation = (index+seed) % len(ARMS)
            for arm in ARMS[rotation:]+ARMS[:rotation]:
                search = baseline if arm == "python" else configured_search(baseline, DECAYS[arm])
                def configured(task, **kwargs):
                    return search(task, remove_count=frozen["remove_count"], **kwargs)
                insertion = nullcontext() if arm == "python" else patch.object(profit_search, "insertion_options", native)
                native.calls = native.route_requests = 0
                started = time.perf_counter()
                with patch.object(profit_search, "alns_search", configured), insertion:
                    task = core.ProfitTask(case, fold=0, role="train")
                    result = timed_search.classical_search(task, "alns", seconds=30, iterations=1000000, seed=seed)
                if result["failure"] or not result["selected_incumbent_in_budget"]:
                    raise ValueError(str(result["failure"]))
                first = result["history"][0]
                common = first["routes"], first["score"]["net_benefit_U"]
                if initial is not None and common != initial:
                    raise ValueError("Development arms have different common initial states")
                initial = common
                row = dict(case=case, seed=seed, arm=arm, decay=DECAYS[arm], budget_s=30,
                           initial_routes=common[0], initial_U=common[1], routes=result["routes"],
                           U=result["final"]["net_benefit_U"], endpoint=result["final"],
                           iterations=result["iterations"], timing=result["timing"], elapsed_s=time.perf_counter()-started,
                           native_insertion_calls=native.calls, native_insertion_route_requests=native.route_requests)
                with (HERE/f"{index}_{seed}_{arm}.json").open("x", encoding="utf8") as stream:
                    json.dump(row, stream, allow_nan=False)
                print(f"{case} {seed} {arm} U={row['U']:.6f} iterations={row['iterations']}", flush=True)


if __name__ == "__main__":
    stage() if sys.argv[1] == "stage" else run(int(sys.argv[1]))
