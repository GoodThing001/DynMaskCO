"""Replay Round 40 held-out weights on two prespecified new search seeds."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
R40 = HERE.parent / "round40"
sys.path.insert(0, str(R40))
from rank_customers import EPS, FEATURES, K, MODELS, FreightDevTask, midrank, np, read, replay, summary, write


FOLD_ARTIFACT = R40 / "lodo01/results.json"
SEEDS = (72318, 72320)


def load(source):
    labels_dir = source / "labels01"
    audit = read(labels_dir / "summary.json")
    if (audit["status"], audit["contexts"], audit["branches"], audit["validations"]) != ("PASS", 160, 1200, 2400):
        raise ValueError("The independent 1,200-branch Round 41 audit is required")
    diagnostics = {row["context"]: row for row in read(source / "diagnostic01/contexts.json")}
    with (source / "collect_data01/contexts.jsonl").open(encoding="utf8") as stream:
        partial = {row["context_id"]: row for row in map(json.loads, stream)}
    labels = read(labels_dir / "labels.json")
    counts = Counter((row["case"], row["seed"]) for row in labels)
    cases = {case for case, _ in counts}
    if len(labels) != 160 or len({row["context"] for row in labels}) != 160 or len(cases) != 10 or counts != {
        (case, seed): 8 for case in cases for seed in SEEDS
    }:
        raise ValueError("Expected eight distinct audited contexts per day and new seed")
    tasks, output = {}, []
    for row in labels:
        context = row["context"]
        draw, matched = partial[context], diagnostics[context]
        case, seed = row["case"], row["seed"]
        if case not in tasks:
            tasks[case] = FreightDevTask(case)
        task = tasks[case]
        route_count = len(draw["partial_routes"])
        actions = sorted(matched["customers"], key=lambda x: x["customer"])
        ids = [action["customer"] for action in actions]
        if (case != draw["case"] or case != matched["case"] or seed != draw["seed"] or seed != matched["seed"]
            or draw["identity"] != task.identity() or draw["mode"] != "regret"
            or (draw["cutoff_s"], draw["stage"]) != (row["phase_s"], row["stage"])
            or ids != sorted(draw["pending"]) or ids != sorted(map(int, row["labels"]))):
            raise ValueError(f"Frozen branch, seed or available customer identity differs: {context}")
        started = perf_counter()
        positions = np.array([action["methods"]["heat"]["route_position"] for action in actions])
        route, slot = positions.T
        same = (route[:, None] == route[None, :]) & (route[:, None] < route_count)
        np.fill_diagonal(same, False)
        near = same & (np.abs(slot[:, None] - slot[None, :]) <= 1)
        raw = {rule: np.asarray([action["methods"][rule]["regret"] for action in actions])
               for rule in ("heat", "distance", "physical")}
        singleton = [task.route((node,)) for node in ids]
        if not all(value.feasible for value in singleton):
            raise ValueError(f"Counterfactual set has an infeasible singleton in {context}")
        direct = np.asarray([action["methods"]["heat"]["best"] - s.net_benefit for action, s in zip(actions, singleton)])
        x = np.column_stack([midrank(values) for values in (raw["heat"], direct, same.sum(axis=1), near.sum(axis=1))])
        priority = {"native": raw["heat"], "distance": raw["distance"], "physical": raw["physical"],
                    "crowding": x[:, 0] + 0.5 * (x[:, 2] + x[:, 3] - 1.0)}
        feature_s = perf_counter() - started
        if any(ids[int(np.argmax(raw[rule]))] != row["selected"][rule] or row["selected"][rule] != matched["arms"][rule]["customer"]
               for rule in ("heat", "distance", "physical")):
            raise ValueError(f"Replay changed a frozen native, distance or physical choice: {context}")
        branch = [row["labels"][str(node)] for node in ids]
        if ([x["customer"] for x in branch] != ids or [x["position"] for x in branch] != positions.tolist()
            or not all(np.isfinite(x["split_U"]) for x in branch)):
            raise ValueError(f"Branch label changes the original heat slot or customer: {context}")
        output.append({"context": context, "case": case, "seed": seed, "day": draw["day"], "country": draw["country"],
                       "geometry": draw["identity"]["geometry_sha256"], "phase_s": row["phase_s"], "stage": row["stage"],
                       "customers": ids, "positions": positions.tolist(), "x": x, "priority": priority,
                       "y": np.array([x["split_U"] for x in branch]), "feature_s": feature_s})
    if len({row["geometry"] for row in output}) != 10 or any(
        sum(len(row["customers"]) for row in output if row["seed"] == seed) != 600 for seed in SEEDS
    ):
        raise ValueError("Each frozen seed needs the original ten geometries and 600 candidate branches")
    return output


def frozen_folds(rows):
    old = read(FOLD_ARTIFACT)
    days = {row["day"] for row in rows}
    if (old["status"], old["contexts"], old["branches"], old["features"], set(old["folds"])) != (
        "PASS", 80, 600, list(FEATURES), days
    ):
        raise ValueError("Frozen training artifact changed identity or feature definitions")
    for day, fold in old["folds"].items():
        for name, width in MODELS.items():
            if set(fold[name]["training_days"]) != days - {day} or len(fold[name]["weights"]) != width:
                raise ValueError(f"Original held-out day or fixed weight shape differs for {day}/{name}")
    return old["folds"]


def changed_choices(rows):
    report = {}
    for k in K:
        per_method = {}
        for method in MODELS:
            comparisons = {}
            for baseline in ("native", "crowding", "learned_no_interaction"):
                if method == baseline:
                    continue
                altered = []
                for row in rows:
                    a, b = (row["selected"][which][k] for which in (method, baseline))
                    if a["customers"] != b["customers"]:
                        altered.append({"context": row["context"], "day": row["day"], "seed": row["seed"],
                                        "candidate_customers": a["customers"], "control_customers": b["customers"],
                                        "changed_membership": set(a["customers"]) != set(b["customers"]),
                                        "delta_U": a["U"] - b["U"]})
                comparisons[baseline] = {"changed_order": len(altered),
                    "changed_membership": sum(item["changed_membership"] for item in altered),
                    "nonzero_deltas": [item for item in altered if abs(item["delta_U"]) > EPS], "changed": altered}
            per_method[method] = comparisons
        report[k] = per_method
    return report


def summarize(rows):
    overall = summary(rows)
    top1, top2 = (overall[k]["learned_interaction"] for k in K)
    gate = min(top1["native"]["macro_delta_U"], top1["crowding"]["macro_delta_U"], top2["native"]["macro_delta_U"]) > EPS
    return {"contexts": len(rows), "overall": overall, "gate": gate, "changes": changed_choices(rows),
            "strata": {f"{phase}_{stage}": summary([r for r in rows if (r["phase_s"], r["stage"]) == (phase, stage)])
                       for phase, stage in sorted({(r["phase_s"], r["stage"]) for r in rows})}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    rows = load(args.source)
    folds = frozen_folds(rows)
    results = [dict(replay(row, folds[row["day"]]), seed=row["seed"]) for row in rows]
    per_seed = {seed: summarize([row for row in results if row["seed"] == seed]) for seed in SEEDS}
    # Eight contexts in every day-by-seed block make the pooled day mean exactly seed equal.
    cross = summarize(results)
    args.output.mkdir(exist_ok=False)
    write(args.output / "per_context.json", results)
    write(args.output / "results.json", {"status": "PASS", "frozen_weights": FOLD_ARTIFACT.relative_to(HERE.parent).as_posix(),
        "features": FEATURES, "seeds": SEEDS, "branches": 1200, "per_seed": per_seed,
        "equal_seed_within_day": cross, "wall_s": perf_counter() - started})
    print(f"160 audited contexts at two new seeds, frozen held-out gate: {cross['gate']}", flush=True)


if __name__ == "__main__":
    main()
