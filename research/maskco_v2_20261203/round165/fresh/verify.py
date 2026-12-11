"""Execute the locked comparison matrix on new XLTW mothers."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import ctypes
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parents[1]
REFERENCE = STUDIES / "round165_reference/main01"
sys.path.insert(0, str(REFERENCE))
SEEDS = (73981, 73982)
RULE = dict(window_s=15, consecutive=3, minimum_s=60, hard_cap_s=180, U_per_customer=.1)
REFS = ("v1", "current_v2", "ALNS+", "NDS-Econ", "PyVRP-HGS")
ADAPTIVE_BATCHES = ("adaptive01","fieldadaptive01")


def module(name, filename):
    spec = spec_from_file_location(name, filename)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def matrix(batch):
    rows = json.loads((HERE / "panel.json").read_text())
    methods_file = HERE / "methods.json"
    if not methods_file.exists() and batch in ("field01","fieldadaptive01","service01","extended01","heat100_01"):
        methods_file = HERE.parent / "fresh/methods.json"
    methods = json.loads(methods_file.read_text())
    work = []
    for row in rows:
        n = row["N"]
        if batch=="heat100_01":
            arms=("reuse","heatmap_start","permuted_heat")
            work.extend((row,seed,[(arm,"fixed") for arm in arms]) for seed in (74141,74142))
        elif batch=="extended01":
            arms=("economic",methods[str(n)]["primary"],"heatmap_start","permuted_heat","cached_ALNS")
            work.extend((row,seed,[(arm,"fixed") for arm in arms]) for seed in (74081,74082))
        elif batch=="service01":
            work.append((row,73983,[(arm,"fixed") for arm in (methods[str(n)]["primary"],"cached_ALNS")]))
        elif batch in ADAPTIVE_BATCHES:
            if n == 100:
                continue
            work.append((row, SEEDS[0], [(arm, kind) for arm in dict.fromkeys(("cached_ALNS", "reuse", methods[str(n)]["anytime"]))
                                        for kind in ("adaptive", "long")]))
        else:
            for s in SEEDS:
                work.append((row, s, [(arm, "fixed") for arm in methods[str(n)]["fixed"]]))
    return work


def substitutions(arm):
    import trial
    from native_size import specialize
    if arm not in ("mixed18", "route18"):
        return nullcontext()
    route = module("route_online", STUDIES / "round165_route_online/main01/run.py")
    chooser = route.Choice(arm)
    old = '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
    changed = specialize(trial.improve, [(old, '            ids = choose(rng, near, peers, distance, history[-1]["routes"])')],
                         dict(trial.improve.__globals__, choose=chooser))
    return patch.object(trial, "improve", changed)


def lane(batch, index):
    import trial
    row, seed, pairs = matrix(batch)[index]
    start = perf_counter()
    independent_heat=batch in ("extended01","heat100_01")
    warm_references=batch not in (*ADAPTIVE_BATCHES,"service01") and not independent_heat
    if warm_references or independent_heat:
        import numpy as np
        from profit_neural import predict
        frozen = trial.v1_native._ready()
        scope = frozen.access.Scope("round165-prospective", frozenset({(0,"development",row["case"])}),
                                    frozenset({"initialize","infer","search"}))
        with frozen.access.restricted_scope(scope):
            predict(frozen.model, dict(features=np.zeros((1,51,16),np.float32),
                                       adjacency=np.zeros((1,51,51),np.float32),timestep=np.zeros(1,np.float32)))
    import references
    import v2_arms
    strong = module("cached_reference", REFERENCE / "run.py")
    n = row["N"]
    library = trial.search_kernel(n)
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    v2_arms.load_pinned_alns()
    ready = None
    if warm_references:
        ready = references.warm(row)
    else:
        references.external.torch.set_num_threads(1)
        references.external.torch.set_num_interop_threads(1)
        if independent_heat:
            ready=(SimpleNamespace(model=frozen.model,access=frozen.access,scope=scope),None,None,None)
    setup_s = perf_counter() - start
    variants = {"economic": library, "mixed18": library, "route18": library, "economic_policy": library}
    methods = json.loads((HERE / "methods.json").read_text())
    base = methods[str(n)]["primary"]
    combined = module("combined_recipe", STUDIES / "round165_combined/main01/recipe.py") if n != 100 else None
    learned = None
    if any(arm == "economic_policy" for arm, _ in pairs):
        directory = STUDIES / "round165_policy/learn01"
        sys.path.insert(0, str(directory))
        learned = module("deployed_policy", directory / "online.py").Policy("full")
    if any(arm == "reuse" for arm, _ in pairs):
        folder = STUDIES / "round165_kernel" / ("medium01" if n == 500 else "scales01")
        fast = ctypes.CDLL(str(folder / f"strict{n}.so")).granular_reuse
        fast.argtypes, fast.restype = library.granular_step.argtypes, None
        variants["reuse"] = SimpleNamespace(granular_step=fast, repair_exact_cached=library.repair_exact_cached)
    for arm, kind in Random(73980 + index).sample(pairs, len(pairs)):
        cap = 60 if kind == "fixed" else 180
        stop = RULE if kind == "adaptive" else None
        if arm == "cached_ALNS":
            exact = strong.ExactRepair(library)
            search = v2_arms.core.staged.jit_alns.profit_search
            with patch.object(search, "repair", exact):
                res = references.run(row, seed, "ALNS+", (None, None, None, None), cap=cap, adaptive=stop)
            if not exact.prices or not exact.calls:
                raise ValueError("Cached comparator did not execute")
            res["search"].update(cached_prices=exact.prices, cached_repair_calls=exact.calls)
        elif arm in REFS:
            with (references.four_neighbour(ready[-1]) if arm == "current_v2" else nullcontext()) as graph:
                res = references.run(row, seed, arm, ready, graph=graph)
        else:
            recipe = "dual_economic" if n == 100 else "economic"
            constructor = access = nullcontext()
            base_arm = arm
            first_stats = {}
            uses_heat = arm in ("heatmap_start","permuted_heat")
            is_ablation = arm == "nearest_start" or uses_heat
            if is_ablation:
                base_arm = base
            if uses_heat:
                access = ready[0].access.restricted_scope(ready[0].scope)
            shuffling = nullcontext()
            if arm == "permuted_heat":
                import construct
                import numpy as np
                shuffle_rng=np.random.default_rng(seed+931)
                refresh=construct.LocalPrior.refresh
                def permuted(prior,*args):
                    refresh(prior,*args)
                    opened=perf_counter()
                    indices=np.r_[0,shuffle_rng.permutation(np.arange(1,len(prior.edge)))]
                    prior.edge=prior.edge[np.ix_(indices,indices)]
                    prior.seconds+=perf_counter()-opened
                shuffling=patch.object(construct.LocalPrior,"refresh",permuted)
            ordinary = trial.economic
            calls = []
            def first_constructor(task, distance, model=None, **options):
                first = not calls
                calls.append(None)
                if first and arm == "nearest_start":
                    out = trial.nearest(task), {}
                else:
                    out = ordinary(task, distance, ready[0].model if first and uses_heat else model, **options)
                if first:
                    first_stats.update(out[1])
                return out
            if is_ablation or base_arm in ("triple", "bearing"):
                constructor = patch.object(trial, "economic", first_constructor)
            raw = {k:row[k] for k in trial.RAW_FIELDS}
            intervention = learned.active(arm) if arm == "economic_policy" else substitutions(arm)
            with access, constructor, shuffling:
                if combined and base_arm in combined.ARMS:
                    res = combined.solve(raw, base_arm, seed, cap=cap, adaptive=stop)
                elif base_arm in ("triple","bearing"):
                    hundred = module("hundred_recipe", STUDIES / "round165_hundred/main01/run.py")
                    res = hundred.solve(raw, base_arm, seed, variants["reuse"])
                    res.update(construct_s=res["phases"][0]["history"][0]["elapsed_s"],construct_stats=first_stats)
                    recipe = base_arm
                else:
                    with intervention:
                        res = trial.solve(raw, recipe, seed, cap, variants[base_arm], None, adaptive=stop)
            res.update(recipe=recipe, engine=base_arm)
        res.update(arm=arm, time_policy=kind, core=list(os.sched_getaffinity(0)), shared_setup_s=setup_s)
        trial.write_result(HERE / batch / f"{row['case']}_{seed}_{arm}_{kind}.json.gz", res)
        print(row["case"], seed, arm, kind, float(res["terminal_U"]), flush=True)


def main(batch, cores):
    matrix_rows = matrix(batch)
    out = HERE / batch
    out.mkdir()
    def worker(slot):
        for i in range(slot, len(matrix_rows), len(cores)):
            with (out / f"block{i:03}.log").open("x") as log:
                subprocess.run(["taskset", "-c", str(cores[slot]), sys.executable, "-B", str(Path(__file__).resolve()),
                                "lane", batch, str(i)], stdout=log, stderr=subprocess.STDOUT, check=True)
    with ThreadPoolExecutor(len(cores)) as pool:
        list(pool.map(worker, range(len(cores))))
    if len(list(out.glob("*.json.gz"))) != sum(len(pairs) for row, seed, pairs in matrix_rows):
        raise ValueError("Incomplete prospective matrix")


if __name__ == "__main__":
    if sys.argv[1] == "lane":
        lane(sys.argv[2], int(sys.argv[3]))
    else:
        main(sys.argv[1], list(map(int, sys.argv[2:])))
