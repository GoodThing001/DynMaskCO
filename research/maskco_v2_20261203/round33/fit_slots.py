"""Fit the bounded economic slot residual and replay the frozen native shortlist."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from statistics import fmean
from time import perf_counter

for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np


HERE = Path(__file__).resolve().parent
METHODS = ("heat", "physical", "fixed", "residual")
REPLAY_METHODS = (*METHODS, "distance")
FEATURES = ("heat_logit", "distance_cost_increment", "refrigeration_cost_increment", "own_quality_loss",
            "suffix_quality_loss_increment", "inserted_mass_fraction", "route_mass_fraction",
            "suffix_mass_fraction", "suffix_wait", "insertion_due_slack")
SEED, EPOCHS, WIDTH = 72357, 300, 8
LR, L2, EPS = 0.01, 0.001, 1e-9
B1, B2 = 0.9, 0.999
PARITY_EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, allow_nan=False, ensure_ascii=False, indent=2)
        stream.write("\n")


def shortlist(context, score):
    """Reproduce choose_slot from masked_repair.cpp using its exact-value cache."""
    n = len(score)
    distance, gains, singleton = (context[key] for key in ("distance_order", "gains", "singleton_U"))
    rank = np.argsort(-score, kind="stable")
    available_nearest = 0
    fallback = 0
    if context["mode"] == "regret":
        probed = rank[:8].tolist()
        if n > 8:
            first = None
            covered = False
            detours = context["detours"]
            for slot in distance:
                if first is not None and detours[slot] > detours[first]:
                    break
                available_nearest += 1
                if not np.isfinite(gains[slot]):
                    continue
                if first is None:
                    first = slot
                if slot in probed:
                    covered = True
                    break
            if first is not None and not covered:
                probed[-1] = int(first)
    else:
        protected = distance[:6].tolist()
        probed = protected + [int(slot) for slot in rank if slot not in protected][:6]
        if not np.isfinite(gains[probed]).any():
            selected = set(probed)
            for slot in distance:
                slot = int(slot)
                if slot not in selected:
                    probed.append(slot)
                    fallback += 1
                    if np.isfinite(gains[slot]):
                        break

    # n is the virtual singleton after all existing route indices in tie order.
    chosen, best, second, feasible = n, singleton, -np.inf, 0
    for slot in probed:
        gain = gains[slot]
        if not np.isfinite(gain):
            continue
        feasible += 1
        if gain > best + EPS or (abs(gain - best) <= EPS and slot < chosen):
            chosen, best, second = slot, gain, best
        else:
            second = max(second, gain)
    return {"slot_index": None if chosen == n else chosen, "strict_gain_U": float(best),
            "regret_margin_U": float(best - second if np.isfinite(second) else best),
            "second_strict_gain_U": float(second) if np.isfinite(second) else None,
            "strictly_evaluated_existing_slots": probed,
            "strict_slot_probes": 1 + len(probed) + available_nearest,
            "distance_protection_probes": available_nearest, "greedy_fallback_probes": fallback,
            "feasible_ranked_slots": feasible, "has_feasible_ranked_slot": bool(feasible),
            "strict_slot_regret_U": max(0.0, context["oracle_U"] - best),
            "strict_oracle_covered": bool(abs(context["oracle_U"] - best) <= EPS)}


def normalize(raw):
    slots = raw["slots"]
    x = np.asarray([slot["features"] for slot in slots], dtype=np.float64).reshape(-1, len(FEATURES))
    keys = [(slot["route_index"], slot["position"]) for slot in slots]
    heat = np.asarray([slot["heat_score"] for slot in slots], dtype=np.float64)
    physical = np.asarray([slot["physical_gain_U"] for slot in slots], dtype=np.float64)
    detour = np.asarray([slot["detour_km"] for slot in slots], dtype=np.float64)
    gains = np.asarray([slot["strict_gain_U"] if slot["strict_gain_U"] is not None else -np.inf for slot in slots])
    if (keys != sorted(set(keys)) or any(not 0 <= route < raw["partial_route_count"] for route, _ in keys)
        or not np.array_equal(x[:, 0], heat) or not np.isfinite(raw["singleton_U"])
        or not np.isfinite(x).all() or not np.isfinite(physical).all() or not np.isfinite(detour).all()
        or any(slot["strict_gain_U"] is not None and not np.isfinite(slot["strict_gain_U"]) for slot in slots)):
        raise ValueError(f"Invalid slot enumeration, score or strict labels in {raw['context_id']}")
    distance = np.argsort(detour, kind="stable")
    singleton = raw["singleton_U"]
    if raw["mode"] == "greedy":
        protected = distance[:6]
    elif raw["mode"] == "regret":
        protected = distance[np.isfinite(gains[distance])][:1]
    else:
        raise ValueError(f"Unknown native repair mode {raw['mode']}")
    protection = max(singleton, float(gains[protected].max(initial=-np.inf)))
    excess = np.maximum(0.0, gains - protection)
    limit = 12 if raw["mode"] == "greedy" else 8
    residual_slots = np.array([i for i in range(len(slots)) if i not in protected], dtype=np.intp) if len(slots) > limit else np.empty(0, dtype=np.intp)
    target = excess[residual_slots]
    gaps = target[:, None] - target[None, :]
    w, l = np.nonzero(gaps > EPS)
    return {**{key: raw[key] for key in ("context_id", "case", "phase_s", "pool_index", "mode", "step", "stage", "customer")},
            "keys": keys, "x": x, "heat": heat, "physical": physical, "detours": detour, "gains": gains,
            "centered_base": np.column_stack((heat - heat.mean(), physical - physical.mean())) if len(slots) else np.empty((0, 2)),
            "singleton_U": singleton, "distance_order": distance, "fixed_training_protection_U": protection,
            "oracle_U": max(singleton, float(gains.max(initial=-np.inf))),
            "pairs": (residual_slots[w], residual_slots[l], gaps[w, l]),
            "actual_customer": raw["actual_customer"], "partial_route_count": raw["partial_route_count"],
            "native_distance": raw["native_distance_choice"]}


def native_parity(rows):
    max_gain_error, max_regret_error = 0.0, 0.0
    checks = []
    for row in rows:
        trace = row["native_distance"]
        replay = shortlist(row, -row["detours"])
        selected = replay["slot_index"]
        position = row["keys"][selected] if selected is not None else (row["partial_route_count"], 0)
        gain_error = abs(replay["strict_gain_U"] - trace["gain_U"])
        regret_error = abs(replay["regret_margin_U"] - trace["regret_U"])
        if position != (trace["route_index"], trace["position"]) or max(gain_error, regret_error) > PARITY_EPS:
            raise ValueError(f"Native distance replay disagrees in {row['context_id']}: {position}, {replay}, {trace}")
        max_gain_error, max_regret_error = max(max_gain_error, gain_error), max(max_regret_error, regret_error)
        checks.append({"context_id": row["context_id"], "slot": position, "gain_error_U": gain_error, "regret_error_U": regret_error})
    return {"status": "PASS", "contexts": len(checks), "max_gain_error_U": max_gain_error,
            "max_regret_error_U": max_regret_error, "focal_was_actual_customer": sum(row["actual_customer"] == row["customer"] for row in rows),
            "matches": checks}


def load(source):
    record = read(source / "summary.json")
    if (record["status"], record["contexts"]) != ("COMPLETE", 240):
        raise ValueError("The audited 240-context insertion corpus is required")
    with (source / "slots.jsonl").open(encoding="utf8") as stream:
        rows = [normalize(json.loads(line)) for line in stream]
    days = sorted({row["case"] for row in rows})
    counts = Counter((row["case"], row["phase_s"], row["pool_index"], row["mode"]) for row in rows)
    if (len(rows) != 240 or len({row["context_id"] for row in rows}) != 240 or len(days) != 10
        or counts != {(day, phase, index, mode): 3 for day in days for phase in (10, 45)
                     for index in (0, 1) for mode in ("greedy", "regret")}):
        raise ValueError("Invalid ten-day by phase, pool and repair-mode scope")
    return rows, days


def training(rows):
    all_rows = np.concatenate([row["x"] for row in rows])
    f_mean, f_scale = all_rows.mean(axis=0), all_rows.std(axis=0)
    const = np.ptp(all_rows, axis=0) == 0
    f_mean[const], f_scale[const] = all_rows[0, const], 1.0
    all_base = np.concatenate([row["centered_base"] for row in rows])
    b_scale = np.sqrt(np.mean(all_base**2, axis=0))
    b_scale[b_scale == 0.0] = 1.0
    context_counts = Counter(row["case"] for row in rows if len(row["pairs"][0]))
    if not context_counts:
        raise ValueError("Train fold has no economic preference outside the protected supports")
    prefix, groups = 0, []
    for row in rows:
        win, lose, gap = row["pairs"]
        if len(win):
            weights = gap / (gap.sum() * context_counts[row["case"]] * len(context_counts))
            groups.append((win + prefix, lose + prefix, weights))
        prefix += len(row["x"])
    win, lose, weight = (np.concatenate(vectors) for vectors in zip(*groups))
    x = (all_rows - f_mean) / f_scale
    b = (all_base / b_scale).sum(axis=1)
    rng = np.random.default_rng(SEED)
    parameters = [rng.normal(scale=x.shape[1]**-0.5, size=(x.shape[1], WIDTH)), np.zeros(WIDTH),
                  rng.normal(scale=WIDTH**-0.5, size=WIDTH), np.zeros(1)]
    first, second = ([np.zeros_like(value) for value in parameters] for _ in range(2))
    trace = []
    for epoch in range(EPOCHS + 1):
        W, bias, out, intercept = parameters
        hidden = np.tanh(x @ W + bias)
        residual = np.tanh(hidden @ out + intercept)
        score = b + residual
        margin = score[win] - score[lose]
        if epoch % 25 == 0:
            trace.append({"epoch": epoch, "loss": float(weight @ np.logaddexp(0.0, -margin)
                        + 0.5 * L2 * (np.sum(W**2) + out @ out)),
                        "weighted_pair_accuracy": float(weight @ ((margin > 0.0) + 0.5 * (margin == 0.0)))})
        if epoch == EPOCHS:
            break
        diff = -weight * np.exp(-np.logaddexp(0.0, margin))
        grad_residual = (np.bincount(win, weights=diff, minlength=len(x)) - np.bincount(lose, weights=diff, minlength=len(x)))
        grad_raw = grad_residual * (1 - residual**2)
        grad_hidden = (grad_raw[:, None] * out) * (1 - hidden**2)
        grads = (x.T @ grad_hidden + L2 * W, grad_hidden.sum(axis=0), hidden.T @ grad_raw + L2 * out,
                 np.array([grad_raw.sum()]))
        step = epoch + 1
        for v, g, m, z in zip(parameters, grads, first, second):
            m[:] = B1 * m + (1 - B1) * g
            z[:] = B2 * z + (1 - B2) * g**2
            v -= LR * (m / (1 - B1**step)) / (np.sqrt(z / (1 - B2**step)) + 1e-8)
    return {"feature_mean": f_mean, "feature_scale": f_scale, "base_scale": b_scale,
            "W": W, "hidden_bias": bias, "out": out, "output_bias": intercept}, {
               "strict_pairs": len(win), "informative_contexts_by_day": dict(context_counts),
               "training_slots": len(x), "loss_trace": trace}


def scores(row, weights):
    fixed = (row["centered_base"] / weights["base_scale"]).sum(axis=1)
    x = (row["x"] - weights["feature_mean"]) / weights["feature_scale"]
    hidden = np.tanh(x @ weights["W"] + weights["hidden_bias"])
    residual = np.tanh(hidden @ weights["out"] + weights["output_bias"])
    return {"heat": row["heat"], "physical": row["physical"], "fixed": fixed, "residual": fixed + residual,
            "distance": -row["detours"]}


def score_context(row, weights):
    base_start = perf_counter()
    priorities = scores(row, weights)
    feature_and_all_priority_s = perf_counter() - base_start
    arms = {}
    for method in REPLAY_METHODS:
        start = perf_counter()
        result = shortlist(row, priorities[method])
        result["lookup_replay_s"] = perf_counter() - start
        idx = result["slot_index"]
        result["chosen_route_position"] = list(row["keys"][idx]) if idx is not None else None
        arms[method] = result
    return {**{key: row[key] for key in ("context_id", "case", "phase_s", "pool_index", "mode", "step", "stage", "customer")},
            "strict_oracle_U": row["oracle_U"], "singleton_U": row["singleton_U"], "slot_count": len(row["keys"]),
            "slots_strictly_feasible": int(np.isfinite(row["gains"]).sum()), "methods": arms,
            "feature_scaling_and_all_priorities_s": feature_and_all_priority_s}, priorities


def aggregate(rows):
    days = sorted({row["case"] for row in rows})
    output = {"contexts": len(rows), "days": len(days)}
    for method in REPLAY_METHODS:
        fields = ("strict_slot_regret_U", "strict_oracle_covered", "has_feasible_ranked_slot", "strict_slot_probes",
                  "distance_protection_probes", "greedy_fallback_probes", "lookup_replay_s", "regret_margin_U")
        by_day = {day: {field: fmean(row["methods"][method][field] for row in rows if row["case"] == day)
                        for field in fields} for day in days}
        output[method] = {"by_day": by_day, **{field: fmean(row[field] for row in by_day.values()) for field in fields}}
        output[method]["chosen_changes_vs_heat"] = sum(row["methods"][method]["slot_index"] != row["methods"]["heat"]["slot_index"] for row in rows)
        output[method]["chosen_changes_vs_fixed"] = sum(row["methods"][method]["slot_index"] != row["methods"]["fixed"]["slot_index"] for row in rows)
    return output


def run(source, output):
    rows, days = load(source)
    parity = native_parity(rows)
    started = perf_counter()
    output.mkdir(exist_ok=False)
    write(output / "native_replay_parity.json", parity)
    report, folds = [], []
    with (output / "oof_slot_scores.jsonl").open("x", encoding="utf8") as stream:
        for day in days:
            train, test = [row for row in rows if row["case"] != day], [row for row in rows if row["case"] == day]
            began = perf_counter()
            weights, trace = training(train)
            train_s = perf_counter() - began
            path = output / f"{day}.npz"
            np.savez(path, **weights)
            with np.load(path, allow_pickle=False) as saved:
                restored = {name: saved[name] for name in saved.files}
            max_reload = 0.0
            for row in test:
                item, prediction = score_context(row, restored)
                former = scores(row, weights)
                max_reload = max(max_reload, *(float(np.max(np.abs(prediction[key] - former[key]), initial=0)) for key in METHODS))
                stream.write(json.dumps({"context_id": row["context_id"], "case": day, "positions": row["keys"],
                                          "scores": {key: value.tolist() for key, value in prediction.items()}}, allow_nan=False) + "\n")
                report.append(item)
            if max_reload > 1e-12:
                raise ValueError("Reloaded residual scores differ")
            folds.append({"held_out_day": day, "training_days": [d for d in days if d != day],
                          "training_contexts": len(train), "held_out_contexts": len(test), "artifact": path.name,
                          "base_heat_and_physical_RMS": restored["base_scale"].tolist(), "training_s": train_s,
                          "max_reload_error": max_reload, **trace})
    summary = aggregate(report)
    contrasts = {method: {day: summary[method]["by_day"][day]["strict_slot_regret_U"]
                              - summary["residual"]["by_day"][day]["strict_slot_regret_U"] for day in days} for method in METHODS[:-1]}
    gate = all(fmean(diff.values()) > EPS for diff in contrasts.values())
    write(output / "per_context.json", report)
    write(output / "results.json", {"status": "PASS", "features": FEATURES, "parameters": 97,
          "corpus": str(source), "folds": folds, "overall": summary, "residual_regret_reductions_by_day_U": contrasts,
          "by_phase_mode": {f"{phase}_{mode}": aggregate([row for row in report if row["phase_s"] == phase and row["mode"] == mode])
                            for phase in (10, 45) for mode in ("greedy", "regret")},
          "strict_slot_gate": gate, "end_to_end_reconstruction_evaluated": False, "wall_s": perf_counter() - started})
    print(f"Finished {len(report)} slots contexts; residual improves on all fixed controls: {gate}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE / "corpus01")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.output)


if __name__ == "__main__":
    main()
