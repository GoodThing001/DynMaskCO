"""Restrict learned large-instance relocation scoring to fixed mixed target lists."""

import argparse
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / "round07"), str(PROJ / "round03"), str(PROJ / "round02")]
from jit_sized import ExposedP10, write
import state_search
from scale_state_search import Ensemble
from neighborhood_opportunity import exact, np, psutil

SEED = 72319
TARGET_WIDTH = 16
SPATIAL = 8
READY = 4
RANDOM = 4
POLICIES = (("dense_hybrid", "hybrid", False), ("sparse_hybrid", "hybrid", True),
            ("sparse_distance_random", "distance_random", True))
DENSE = state_search.neighborhood
MOTHER = "xtw_n716_p100"


class SparseNeighborhood:
    """Build static target lists once, then use the current route membership."""

    def __init__(self, task, seed):
        self.task = task
        self.seed = seed
        self.targets = None
        self.setup_s = 0.0

    def prepare(self):
        started = perf_counter()
        data = self.task.ins
        size = len(data["nodes"]) - 1
        distance = np.asarray(data["distance"])[1:, 1:]
        ready = np.asarray([node[4] for node in data["nodes"][1:]])
        spatial_rank = np.argsort(distance, kind="stable", axis=1) + 1
        ready_rank = np.argsort(np.abs(ready[:, None] - ready[None, :]), kind="stable", axis=1) + 1
        rng = np.random.default_rng(self.seed)
        ids = np.arange(1, size + 1)
        self.targets = [()]
        for index in range(size):
            source = index + 1
            used = {source}
            selected = []
            for ranking, amount in ((spatial_rank[index], SPATIAL), (ready_rank[index], READY)):
                found = 0
                for value in ranking:
                    target = int(value)
                    if target in used:
                        continue
                    selected.append(target)
                    used.add(target)
                    found += 1
                    if found == amount:
                        break
            available = ids[np.isin(ids, tuple(used), invert=True)]
            random_targets = rng.choice(available, min(RANDOM, len(available)), replace=False).tolist()
            selected.extend(random_targets)
            used.update(random_targets)
            if len(selected) < TARGET_WIDTH:
                for value in spatial_rank[index]:
                    target = int(value)
                    if target not in used:
                        selected.append(target)
                        if len(selected) == TARGET_WIDTH:
                            break
            self.targets.append(tuple(selected))
        self.setup_s = perf_counter() - started

    def __call__(self, routes):
        if len(self.task.ins["nodes"]) <= 101:
            return DENSE(routes)
        if self.targets is None:
            self.prepare()
        base = tuple(customer for route in routes for customer in route)
        owners = tuple(route_index for route_index, route in enumerate(routes) for _ in route)
        positions = {customer: index for index, customer in enumerate(base)}
        eligible_gaps = [set() for _ in base]
        for source, customer in enumerate(base):
            for target in self.targets[customer]:
                target_index = positions[target]
                if owners[target_index] != owners[source]:
                    gap = target_index - int(source < target_index)
                    eligible_gaps[source].update((gap, gap + 1))
            eligible_gaps[source].discard(source)
        # Represent each adjacent transposition exactly as the dense neighborhood
        # (earliest moved customer, when its alternative gap is also eligible).
        for source in range(1, len(base)):
            if source - 1 not in eligible_gaps[source]:
                continue
            left = source - 1
            if owners[left] != owners[source] or (
                source + 1 < len(base) and owners[left] != owners[source + 1]
            ):
                eligible_gaps[source].remove(left)
                eligible_gaps[left].add(source)
        moves = []
        for source, gaps in enumerate(eligible_gaps):
            for gap in sorted(gaps):
                after = 0 if gap == 0 else base[gap - 1 if gap <= source else gap]
                moves.append((base[source], after))
        return base, moves


def strict_subset(panel, size):
    task, routes, _ = panel.task(MOTHER, size)
    sparse = SparseNeighborhood(task, SEED)
    base, baseline = DENSE(routes)
    compact_base, actual = sparse(routes)
    reference = set(baseline)
    distinct = set(actual)
    if base != compact_base or len(actual) != len(distinct) or not distinct <= reference:
        raise ValueError("Sparse proposal is not a unique subset of the original dense descriptors")
    if size == 100:
        if actual != baseline or sparse.targets is not None:
            raise ValueError("The 100-customer path must use the original dense implementation")
    else:
        if len(actual) > size * TARGET_WIDTH * 2 or any(
            len(targets) != TARGET_WIDTH or customer in targets or len(set(targets)) != TARGET_WIDTH
            for customer, targets in enumerate(sparse.targets[1:], 1)
        ):
            raise ValueError("Static target lists exceed the registered sparse policy")
    positions = {customer: index for index, customer in enumerate(base)}
    for move in actual[:16]:
        order = state_search.relocated(base, positions, move)
        exact(task, order)  # Includes mandatory source coverage and strict audit.
    task.route.cache_clear()
    return {"size": size, "dense": len(baseline), "sparse": len(actual), "unique_and_subset": True,
            "sample_exact_solution_audits": min(len(actual), 16), "static_setup_s": sparse.setup_s}


def profile(task, routes, model, sparse):
    task._incremental_edge_features = task._vector_feature_inputs = None
    timing = dict.fromkeys(("candidate_generation_s", "features_s", "prediction_s", "ranking_s"), 0.0)
    generator = SparseNeighborhood(task, SEED)
    started = perf_counter()
    with patch.object(state_search, "neighborhood", generator if sparse else DENSE):
        frontier = state_search.StateCandidates(task, routes, model, "hybrid", timing, np.random.default_rng(SEED))
    return dict(timing, descriptors=len(frontier.moves), total_s=perf_counter() - started,
                static_prepare_inside_candidate_generation_s=generator.setup_s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([6])
    args.output.mkdir(exist_ok=False)
    panel = ExposedP10()
    model_paths = tuple(PROJ / "round02/neural_pairwise01/local" / f"fold{fold}_learned.npz" for fold in (0, 1))
    model = Ensemble(model_paths)
    write(args.output / "plan.json", {"case": MOTHER, "size": 500, "seed": SEED, "seconds": 2.0,
                                      "policies": [key for key, _, _ in POLICIES], "target_width": TARGET_WIDTH,
                                      "source": "already exposed P10 first-replicate common initial",
                                      "model": [path.relative_to(PROJ).as_posix() for path in model_paths]})
    qualification = [strict_subset(panel, size) for size in (100, 200, 500)]
    write(args.output / "qualification.json", qualification)
    task, initial, audit = panel.task(MOTHER, 500)
    task.ins["geometry_sha256"] = MOTHER
    profiles = {name: profile(task, initial, model, mode) for name, mode in (("dense", False), ("sparse", True))}
    write(args.output / "profile.json", profiles)
    print("Prepared profile", profiles, flush=True)
    progress = []
    for index in np.random.default_rng(SEED).permutation(len(POLICIES)):
        name, policy, use_sparse = POLICIES[index]
        generator = SparseNeighborhood(task, SEED)
        with patch.object(state_search, "neighborhood", generator if use_sparse else DENSE):
            row = state_search.solve(task, initial, model if policy == "hybrid" else None, policy, SEED, 2.0)
        if abs(row["initial_U"] - audit["net_benefit_U"]) > 1e-6 or not row["final"]["independently_audited"]:
            raise ValueError("Sparse smoke did not use a common strict initial and audited terminal solution")
        row.update(policy_variant=name, static_prepare_s=generator.setup_s, task_identity=task.identity())
        write(args.output / f"{name}.json", row)
        progress.append({key: row[key] for key in ("policy_variant", "U", "initial_U", "selected_s", "gain_U",
                                                   "candidate_calls", "timing", "static_prepare_s")})
        print(name, row["U"], "evaluated", row["candidate_calls"], flush=True)
    write(args.output / "summary.json", {"status": "PASS", "endpoints": progress, "profiles": profiles,
                                         "legacy_profile": "round03/scale_state_search01/500_xtw_n716_p100"})


if __name__ == "__main__":
    main()
