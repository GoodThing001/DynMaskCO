"""Score each subset on a repair stream excluded from its oracle construction."""

import argparse
from pathlib import Path
from statistics import fmean

from portfolio import (BOOTSTRAP_SEED, DRAWS, EPS, PRIMARY, R30, corpus, greedy, np, write)


METHODS = ("conditional_greedy", "mean_label", "quality", "externality")


def evaluate(parent):
    ids, quality, externality = parent["ranks"][PRIMARY]
    actual = parent["streams"][ids]
    fixed = {"quality": np.argsort(-quality, kind="stable")[:4],
             "externality": np.argsort(-externality, kind="stable")[:4]}
    held_out = []
    for stream in range(3):
        used = [i for i in range(3) if i != stream]
        seen = actual[:, used]
        conditional, _ = greedy(np.maximum(0.0, seen))
        average = np.argsort(-seen.mean(axis=1), kind="stable")[:4]
        selections = dict(fixed, conditional_greedy=conditional, mean_label=average)
        held_out.append({"held_out_stream": stream, "repair_seed": parent["repair_seeds"][stream],
                         "observed": {method: {"U": max(0.0, float(actual[picked, stream].max())),
                                              "selected_pool_indices": ids[picked].tolist()}
                                      for method, picked in selections.items()}})
    return {**{key: parent[key] for key in ("parent_id", "case", "day", "country", "seed")}, "stream_splits": held_out,
            "average_held_out_U": {method: fmean(row["observed"][method]["U"] for row in held_out) for method in METHODS}}


def summarize(parents):
    days = sorted({row["day"] for row in parents})
    mean = {method: {day: fmean(row["average_held_out_U"][method] for row in parents if row["day"] == day)
                     for day in days} for method in METHODS}
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    countries = sorted({row["country"] for row in parents})
    membership = {row["day"]: row["country"] for row in parents}
    groups = [np.asarray([index for index, day in enumerate(days) if membership[day] == country]) for country in countries]
    draws = np.concatenate([rng.choice(indices, size=(DRAWS, len(indices))) for indices in groups], axis=1)
    contrasts = {}
    for baseline in METHODS[1:]:
        deltas = np.array([mean["conditional_greedy"][day] - mean[baseline][day] for day in days])
        contrasts[f"conditional_greedy_minus_{baseline}"] = {"U": float(deltas.mean()), "daily_U": dict(zip(days, deltas.tolist())),
            "positive_tie_negative_days": [int(np.count_nonzero(deltas > EPS)), int(np.count_nonzero(np.abs(deltas) <= EPS)),
                                           int(np.count_nonzero(deltas < -EPS))],
            "descriptive_day_bootstrap_95_U": np.quantile(deltas[draws].mean(axis=1), [0.025, 0.975]).tolist()}
    return {"methods": {method: {"U": fmean(values.values()), "daily_U": values} for method, values in mean.items()},
            "contrasts": contrasts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    parents = [evaluate(parent) for group in corpus(R30).values() for parent in group]
    args.output.mkdir(exist_ok=False)
    write(args.output / "per_parent.json", parents)
    write(args.output / "results.json", {"status": "PASS", "parents": len(parents), "stream_splits": 3 * len(parents),
                                          "delivery_days": len({row["day"] for row in parents}), "summary": summarize(parents)})


if __name__ == "__main__":
    main()
