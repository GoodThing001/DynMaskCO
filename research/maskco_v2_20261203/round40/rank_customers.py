"""Replay fixed interaction-aware regret residuals using audited full branch labels."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path.insert(0, str(PROJ / "data"))
from admission_dev import FreightDevTask


FEATURES = ("heat_regret", "heat_best_minus_singleton", "same_route_competitors", "adjacent_slot_competitors")
MODELS = {"learned_no_interaction": 2, "learned_interaction": 4}
METHODS = ("native", "distance", "physical", "crowding", *MODELS, "oracle")
K = (1, 2)
EPS, LR, L2, EPOCHS = 1e-7, 0.01, 0.001, 300
B1, B2 = 0.9, 0.999
LABEL_DIR = PROJ / "round39/labels01"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, allow_nan=False, indent=2)
        stream.write("\n")


def midrank(values):
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    midpoint = np.cumsum(counts) - (counts + 1) / 2
    return midpoint[inverse] / (len(values) - 1)


def load():
    audit = read(LABEL_DIR / "summary.json")
    if (audit["status"], audit["contexts"], audit["branches"], audit["validations"]) != ("PASS", 80, 600, 1200):
        raise ValueError("The independent 600-branch Round 39 audit is required")
    seen = {row["context"]: row for row in read(PROJ / "round38/diagnostic01/contexts.json")}
    with (PROJ / "round33/collect_data01/contexts.jsonl").open(encoding="utf8") as source:
        partial = {row["context_id"]: row for row in map(json.loads, source)}
    labels = read(LABEL_DIR / "labels.json")
    tasks = {}
    counts = Counter(row["case"] for row in labels)
    if len(labels) != 80 or len({row["context"] for row in labels}) != 80 or sorted(counts.values()) != [8] * 10:
        raise ValueError("Expected the fixed 80 contexts across ten delivery days")
    output = []
    for row in labels:
        context = row["context"]
        draw, matched = partial[context], seen[context]
        case = row["case"]
        if case not in tasks:
            tasks[case] = FreightDevTask(case)
        task = tasks[case]
        route_count = len(draw["partial_routes"])
        actions = sorted(matched["customers"], key=lambda x: x["customer"])
        ids = [action["customer"] for action in actions]
        if (case != draw["case"] or case != matched["case"] or draw["identity"] != task.identity()
            or draw["mode"] != "regret" or (draw["cutoff_s"], draw["stage"]) != (row["phase_s"], row["stage"])
            or ids != sorted(draw["pending"]) or ids != sorted(map(int, row["labels"]))):
            raise ValueError(f"Frozen branch and available customer identity differ: {context}")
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
            raise ValueError(f"Replay changed a frozen native, distance or physical customer: {context}")
        branch = [row["labels"][str(node)] for node in ids]
        if ([x["customer"] for x in branch] != ids or [x["position"] for x in branch] != positions.tolist()
            or not all(np.isfinite(x["split_U"]) for x in branch)):
            raise ValueError(f"Full-repair labels use a different customer or forced original heat slot: {context}")
        output.append({"context": context, "case": case, "day": draw["day"], "country": draw["country"],
                       "geometry": draw["identity"]["geometry_sha256"], "phase_s": row["phase_s"], "stage": row["stage"],
                       "customers": ids, "positions": positions.tolist(), "x": x, "priority": priority,
                       "y": np.array([x["split_U"] for x in branch]), "feature_s": feature_s})
    if sum(len(row["customers"]) for row in output) != 600 or len({row["geometry"] for row in output}) != 10:
        raise ValueError("The complete customer supports or held-out geometric groups differ")
    return output


def train(rows, width):
    started = perf_counter()
    x, bases, pairs = [], [], []
    offset = 0
    for row in rows:
        values = row["y"]
        gaps = values[:, None] - values[None, :]
        winner, loser = np.nonzero(gaps > EPS)
        if len(winner):
            reward = gaps[winner, loser]
            pairs.append((row["day"], winner + offset, loser + offset, reward / reward.sum()))
        x.append(row["x"][:, :width] - 0.5)
        bases.append(row["x"][:, 0])
        offset += len(values)
    counts = Counter(day for day, *_ in pairs)
    x, base = np.concatenate(x), np.concatenate(bases)
    win = np.concatenate([w for _, w, _, _ in pairs])
    lose = np.concatenate([l for _, _, l, _ in pairs])
    weight = np.concatenate([q / (len(counts) * counts[day]) for day, _, _, q in pairs])
    w = np.zeros(width)
    m, z = np.zeros_like(w), np.zeros_like(w)
    trace = []
    for epoch in range(EPOCHS + 1):
        hidden = np.tanh(x @ w)
        score = base + 0.5 * hidden
        margin = score[win] - score[lose]
        if epoch % EPOCHS == 0:
            trace.append({"step": epoch, "loss": float(weight @ np.logaddexp(0.0, -margin) + 0.5 * L2 * (w @ w)),
                          "weighted_accuracy": float(weight @ ((margin > 0) + 0.5 * (margin == 0)))})
        if epoch == EPOCHS:
            break
        diff = -weight * np.exp(-np.logaddexp(0.0, margin))
        grad = np.bincount(win, weights=diff, minlength=len(x)) - np.bincount(lose, weights=diff, minlength=len(x))
        grad = x.T @ (0.5 * (1 - hidden**2) * grad) + L2 * w
        step = epoch + 1
        m = B1 * m + (1 - B1) * grad
        z = B2 * z + (1 - B2) * grad**2
        w -= LR * (m / (1 - B1**step)) / (np.sqrt(z / (1 - B2**step)) + 1e-8)
    return {"weights": w.tolist(), "training_days": sorted({row["day"] for row in rows}),
            "informative_contexts": dict(counts), "training_pairs": len(win), "trace": trace,
            "training_s": perf_counter() - started}


def replay(row, fits):
    scores = dict(row["priority"], oracle=row["y"])
    started = perf_counter()
    for method, width in MODELS.items():
        scores[method] = row["x"][:, 0] + 0.5 * np.tanh((row["x"][:, :width] - 0.5) @ np.asarray(fits[method]["weights"]))
    scoring_s = perf_counter() - started
    ranks = {rule: np.argsort(-score, kind="stable") for rule, score in scores.items()}
    ids = np.asarray(row["customers"])
    U = row["y"]
    by_method = {method: {k: {"customers": ids[rank[:k]].tolist(), "U": float(U[rank[:k]].max()),
                             "all_branches_U": U[rank[:k]].tolist()} for k in K} for method, rank in ranks.items()}
    return {**{key: row[key] for key in ("context", "case", "day", "country", "phase_s", "stage", "customers", "positions", "feature_s")},
            "rank_inputs": row["x"].tolist(), "priority": {key: s.tolist() for key, s in scores.items() if key != "oracle"},
            "selected": by_method, "learned_scoring_s": scoring_s}


def summary(rows):
    result = {}
    for k in K:
        days = sorted({row["day"] for row in rows})
        methods = {}
        for method in METHODS:
            contrasts = {}
            for baseline in ("native", "crowding", "learned_no_interaction", "oracle"):
                deltas = [(row["day"], row["selected"][method][k]["U"] - row["selected"][baseline][k]["U"]) for row in rows]
                daily = {day: fmean(value for group, value in deltas if group == day) for day in days}
                contrasts[baseline] = {"macro_delta_U": fmean(daily.values()), "per_day_delta_U": daily,
                    "context_wins_ties_losses": [sum(v > EPS for _, v in deltas), sum(abs(v) <= EPS for _, v in deltas), sum(v < -EPS for _, v in deltas)],
                    "day_wins_ties_losses": [sum(v > EPS for v in daily.values()), sum(abs(v) <= EPS for v in daily.values()),
                                             sum(v < -EPS for v in daily.values())]}
            methods[method] = contrasts
        result[k] = methods
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    rows = load()
    args.output.mkdir(exist_ok=False)
    folds, results = {}, []
    for day in sorted({row["day"] for row in rows}):
        training = [row for row in rows if row["day"] != day]
        fits = {method: train(training, width) for method, width in MODELS.items()}
        folds[day] = fits
        results.extend(replay(row, fits) for row in rows if row["day"] == day)
    overall = summary(results)
    top1, top2 = (overall[k]["learned_interaction"] for k in K)
    gate = min(top1["native"]["macro_delta_U"], top1["crowding"]["macro_delta_U"], top2["native"]["macro_delta_U"]) > EPS
    write(args.output / "per_context.json", results)
    write(args.output / "results.json", {"status": "PASS", "contexts": len(rows), "branches": 600, "folds": folds,
        "features": FEATURES, "overall": overall, "gate": gate, "wall_s": perf_counter() - started,
        "strata": {f"{phase}_{stage}": summary([r for r in results if (r["phase_s"], r["stage"]) == (phase, stage)])
                   for phase, stage in sorted({(r["phase_s"], r["stage"]) for r in results})}})
    print(f"80 contexts, 600 audited branches, held-out customer-ranking gate: {gate}", flush=True)


if __name__ == "__main__":
    main()
