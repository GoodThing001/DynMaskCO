"""Measure the oracle value of combining different repairs in one spatial mask shortlist."""

import argparse
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / folder) for folder in ("round31", "round26")]
from physical_residual import PRIMARY, R26, R30, TOP_K, corpus, np, read, write
from mask_rank import expected_max


METHODS = ("mean_label", "quality", "externality", "neural_prior", "uniform", "conditional_greedy", "exact")
BASELINES = ("mean_label", "quality", "externality", "neural_prior", "uniform", "conditional_greedy")
EPS = 1e-9
DRAWS = 10000
BOOTSTRAP_SEED = 72357


def comparison(left, right):
    joint = len(left & right)
    return {"intersection_size": joint, "jaccard": joint / len(left | right)}


def overlap(mask_sets, choices):
    if len(choices) < 2:
        return None
    pairs = [comparison(mask_sets[i], mask_sets[j]) for i, j in combinations(choices, 2)]
    return {key: fmean(pair[key] for pair in pairs) for key in pairs[0]}


def solution(post_cut, ids, mask_sets, chosen):
    per_stream = post_cut[chosen].max(axis=0)
    return {"U": float(per_stream.mean()), "stream_max_U": per_stream.tolist(),
            "pool_indices": ids[chosen].tolist(), "within_list": overlap(mask_sets, chosen)}


def greedy(post_cut):
    current = np.zeros(post_cut.shape[1])
    chosen, marginals = [], []
    for _ in range(max(TOP_K)):
        advantage = (np.maximum(current, post_cut) - current).mean(axis=1)
        advantage[chosen] = -np.inf
        pick = int(np.argmax(advantage))
        chosen.append(pick)
        marginals.append(float(advantage[pick]))
        current = np.maximum(current, post_cut[pick])
    return chosen, marginals


def evaluate_parent(parent, history, all_combinations):
    ids, quality, externality = parent["ranks"][PRIMARY]
    clipped = np.maximum(0.0, parent["streams"][ids])
    historical = {row["k"]: row["selected_pool_indices"] for row in history["results"]
                  if row["pool"] == PRIMARY and row["method"] == "neural"}
    positions = {int(archive_index): index for index, archive_index in enumerate(ids)}
    physical = {name: np.argsort(-value, kind="stable") for name, value in (
        ("quality", quality), ("externality", externality), ("mean_label", parent["truth"][ids]))}
    mask_sets = [set(parent["rows"][i]["customers"]) for i in ids]
    uniform_overlap = overlap(mask_sets, list(range(len(ids))))
    ordered, incremental = greedy(clipped)
    metrics = {}
    for k in TOP_K:
        portfolios = {name: solution(clipped, ids, mask_sets, order[:k]) for name, order in physical.items()}
        portfolios["neural_prior"] = solution(clipped, ids, mask_sets, [positions[i] for i in historical[k]])
        portfolios["conditional_greedy"] = solution(clipped, ids, mask_sets, ordered[:k])
        portfolios["conditional_greedy"]["marginal_gain_U"] = incremental[:k]
        group = all_combinations[k]
        maxima = clipped[group].max(axis=1)
        values = maxima.mean(axis=1)
        winner = int(np.argmax(values))
        portfolios["exact"] = solution(clipped, ids, mask_sets, group[winner])
        direct = [expected_max(clipped[:, i], k) for i in range(clipped.shape[1])]
        if (np.max(np.abs(maxima.mean(axis=0) - direct)) > EPS
            or portfolios["exact"]["U"] + EPS < portfolios["conditional_greedy"]["U"]):
            raise ValueError("Enumerated opportunities disagree with the uniform comparator or greedy bound")
        portfolios["uniform"] = {"U": fmean(direct), "stream_max_U": direct, "pool_indices": None,
                                 "within_list": uniform_overlap if k > 1 else None}
        metrics[k] = {"methods": portfolios, "exact_combinations": len(group), "greedy_list_matches": {
            name: comparison(set(portfolios["conditional_greedy"]["pool_indices"]), set(row["pool_indices"]))
            for name, row in portfolios.items() if row["pool_indices"] is not None and name != "conditional_greedy"}}
    return {**{key: parent[key] for key in ("parent_id", "case", "day", "country", "seed", "repair_seeds")}, "by_k": metrics}


def summarize(rows):
    by_day = defaultdict(list)
    for parent in rows:
        by_day[parent["country"], parent["day"]].append(parent)
    ordering = sorted(by_day)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    groups = [np.asarray([i for i, key in enumerate(ordering) if key[0] == country])
              for country in sorted({country for country, _ in ordering})]
    samples = np.concatenate([rng.choice(group, size=(DRAWS, len(group))) for group in groups], axis=1)
    summary = {}
    for k in TOP_K:
        per_method = {}
        for method in METHODS:
            by_delivery_day = [fmean(parent["by_k"][k]["methods"][method]["U"] for parent in by_day[key]) for key in ordering]
            per_method[method] = {"U": fmean(by_delivery_day), "daily_U": dict(zip((day for _, day in ordering), by_delivery_day))}
            if k == 4:
                per_method[method]["within_list"] = {field: fmean(row["by_k"][k]["methods"][method]["within_list"][field] for row in rows)
                                                    for field in ("intersection_size", "jaccard")}
        contrasts = {}
        for method, baseline in [("conditional_greedy", b) for b in BASELINES[:-1]] + [("exact", "conditional_greedy")]:
            left, right = (per_method[n]["daily_U"] for n in (method, baseline))
            deltas = np.array([left[day] - right[day] for _, day in ordering])
            contrasts[f"{method}_minus_{baseline}"] = {
                "U": float(deltas.mean()), "daily_U": dict(zip(left, deltas.tolist())),
                "descriptive_day_bootstrap_95_U": np.quantile(deltas[samples].mean(axis=1), [0.025, 0.975]).tolist(),
                "positive_tie_negative_days": [int(np.count_nonzero(deltas > EPS)), int(np.count_nonzero(np.abs(deltas) <= EPS)),
                                               int(np.count_nonzero(deltas < -EPS))],
            }
        summary[k] = {"methods": per_method, "contrasts": contrasts}
    return summary


def run(output):
    days = corpus(R30)
    neural = {row["parent_id"]: row for row in read(R26 / "lodo01/per_parent.json")}
    eligible = {k: np.asarray(list(combinations(range(24), k)), dtype=np.intp) for k in TOP_K}
    started = perf_counter()
    parents = [evaluate_parent(parent, neural[parent["parent_id"]], eligible) for group in days.values() for parent in group]
    summary = summarize(parents)
    target = summary[4]["contrasts"]
    supports = all(target[f"conditional_greedy_minus_{baseline}"]["descriptive_day_bootstrap_95_U"][0] > EPS
                   and target[f"conditional_greedy_minus_{baseline}"]["positive_tie_negative_days"][0] >= 2
                   for baseline in ("mean_label", "externality"))
    output.mkdir(exist_ok=False)
    write(output / "per_parent.json", parents)
    write(output / "results.json", {"status": "PASS", "parents": len(parents), "delivery_days": len(days), "streams": 3,
                                     "spatial_masks_per_parent": 24, "top4_subsets_per_parent": len(eligible[4]),
                                     "oracle_opportunity_gate": supports, "bootstrap_seed": BOOTSTRAP_SEED,
                                     "bootstrap_draws": DRAWS, "summary": summary, "wall_s": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output)


if __name__ == "__main__":
    main()
