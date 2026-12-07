"""Audit saved edge utilities and describe each fold's training-only feature support."""

import argparse
import json
from pathlib import Path
from statistics import fmean

from directed_edge_data import HERE, load_external, load_freight, np
from directed_edge import EdgeUtility, score_features
from directed_edge_replay import MODES, components, loss_grad, training
from state_search import psutil


FEATURES = (
    "distance_cost", "economy_proxy", "distance_km", "pair_exposure", "triple_exposure",
    "peak_exposure", "window_lateness", "minimum_window_slack", "age_overage",
    "incompatible_pairs", "slack_weighted_exposure", "introduced_arcs",
)


def distribution(values):
    v = np.asarray(values, dtype=float)
    return {"minimum": float(v.min()), "median": float(np.median(v)), "mean": float(v.mean()),
            "p90": float(np.quantile(v, .9)), "maximum": float(v.max())}


def prepare_group(parts, scaler):
    pools = [part[0]["pool"] for part in parts]
    X = np.concatenate([p.delta for p in pools])
    plus = np.concatenate([np.diff(p.inserted.indptr) for p in pools])
    minus = np.concatenate([np.diff(p.removed.indptr) for p in pools])
    std = X.std(axis=0)
    return {
        "pools": len(parts), "actions": len(X), "unique_state_edges": sum(len(p.edge) for p in pools),
        "strict_pairs": sum(len(part[1]) for part in parts), "changed_edges_inserted": distribution(plus),
        "changed_edges_removed": distribution(minus),
        "raw_std": dict(zip(FEATURES, map(float, std))),
        "std_under_training_scaler": dict(zip(FEATURES, map(float, std / scaler))),
    }


def train_activation(model, arrays, partitions):
    pool, win, lose, w, *_ = arrays
    W, b, out, encoder, encoder_bias = (model.weights, model.bias, model.output, model.encoder, model.encoder_bias)
    X, encoded = score_features(pool.delta, pool.edge, pool.inserted, pool.removed,
                                encoder, encoder_bias, model.mode)
    latent = np.tanh(X @ W + b)
    score = latent @ out
    transposes = (pool.inserted.T.tocsr(), pool.removed.T.tocsr()) if model.mode == "edges" else ()
    action_pos = edge_pos = pair_pos = 0
    report = {}
    for source, stats in partitions.items():
        action_end = action_pos + stats["actions"]
        edge_end = edge_pos + stats["unique_state_edges"]
        pair_end = pair_pos + stats["strict_pairs"]
        action_slice, pair_slice = slice(action_pos, action_end), slice(pair_pos, pair_end)
        source_weights = w[pair_slice] / w[pair_slice].sum()
        loss, accuracy, derivatives = loss_grad(
            model.mode, pool, win[pair_slice], lose[pair_slice], source_weights,
            (W, b, out, encoder, encoder_bias), transposes,
        )
        data_gradients = [derivative.copy() for derivative in derivatives]
        for at, parameter in ((0, W), (2, out), (3, encoder)):
            data_gradients[at] -= .001 * parameter
        values = {
            "hidden_saturation_abs_over_0_99_fraction": float(np.mean(abs(latent[action_slice]) > .99)),
            "raw_action_score_std": float(score[action_slice].std()),
            "weighted_pair_accuracy": accuracy, "regularized_pair_loss": loss,
            "data_gradient_norm": float(np.sqrt(sum(np.sum(g**2) for g in data_gradients))),
        }
        if encoded is not None:
            values["edge_saturation_abs_over_0_99_fraction"] = float(
                np.mean(abs(encoded[edge_pos:edge_end]) > .99)
            )
        report[source] = values
        action_pos, edge_pos, pair_pos = action_end, edge_end, pair_end
    return report


def row_key(row):
    return row["case"], row["state"], row["bundle"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=HERE / "edge_complete01")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([6])
    original = json.loads((args.run / "metrics.json").read_text(encoding="utf-8"))
    saved = {row_key(row): row for row in map(
        json.loads, (args.run / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
    )}
    old, freight = load_external(), load_freight()
    if len(original["folds"]) != 10 or len(saved) != 40:
        raise ValueError("Expected the complete directed-edge replay")
    stats, reloaded = [], 0
    for fold in original["folds"]:
        day = fold["held_out_day"]
        test = [row for row in freight if row["source_delivery_day"] == day]
        train_freight = [row for row in freight if row["source_delivery_day"] != day]
        if fold["geometry"] in {row["geometry"] for row in old + train_freight}:
            raise ValueError("A held-out geometry entered training diagnostic")
        arrays = training(old, train_freight)
        choices = components(old, train_freight)
        partitions = {
            "external": prepare_group([item for item in choices if "source_delivery_day" not in item[0]], arrays[-1]),
            "freight": prepare_group([item for item in choices if "source_delivery_day" in item[0]], arrays[-1]),
        }
        optimization = {}
        for mode in MODES:
            artifact = args.run / day / fold["fits"][mode]["artifact"]
            model = EdgeUtility.load(artifact)
            np.testing.assert_array_equal(model.mean, arrays[-2])
            np.testing.assert_array_equal(model.scale, arrays[-1])
            for row in test:
                expected = saved[row_key(row)]
                if expected["orders"] != row["orders"] or expected["label_U"] != row["gain"].tolist():
                    raise ValueError("Held action or label identity changed")
                np.testing.assert_allclose(model.predict(row["pool"]), expected["scores"][mode], atol=1e-12, rtol=0)
                reloaded += len(row["gain"])
            optimization[mode] = train_activation(model, arrays, partitions)
        ratio = {
            key: partitions["external"]["raw_std"][key] / val if val > 1e-12 else None
            for key, val in partitions["freight"]["raw_std"].items()
        }
        stats.append({"held_day": day, "training_input": partitions,
                      "external_std_over_freight_std": ratio, "training_activation": optimization})
    rows = original["regret_U_by_day"]
    def signs(reference):
        diff = [v["regret_U"]["edges"]["4"] - v["regret_U"][reference]["4"] for v in rows.values()]
        wins, ties = sum(d < -1e-7 for d in diff), sum(abs(d) <= 1e-7 for d in diff)
        return {"wins": wins, "ties": ties, "losses": len(diff) - wins - ties}
    result = {
        "scope": "support and activations describe each fold's training actions only",
        "folds": stats, "reloaded_heldout_scores": reloaded,
        "matched_edge_day_signs": {control: signs(control) for control in ("delta", "distance")},
        "median_std_external_over_freight": {
            key: float(np.median(vals)) if (vals := [r["external_std_over_freight_std"][key]
                                                   for r in stats if r["external_std_over_freight_std"][key] is not None])
            else None for key in FEATURES
        },
        "median_freight_sd_in_training_scaler": {
            key: float(np.median([r["training_input"]["freight"]["std_under_training_scaler"][key] for r in stats]))
            for key in FEATURES
        },
        "mean_training_activation_by_mode_source": {
            mode: {
                source: {key: fmean(row["training_activation"][mode][source][key] for row in stats)
                         for key in stats[0]["training_activation"][mode][source]}
                for source in ("external", "freight")
            } for mode in MODES
        },
    }
    if reloaded != 2560:
        raise ValueError("Did not reproduce all predictions of both saved rankers")
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: val for key, val in result.items() if key != "folds"}, indent=2))


if __name__ == "__main__":
    main()
