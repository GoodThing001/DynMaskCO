"""Measure visible and hidden positive-target mass in archived MASKCO training batches."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


REPO = Path(__file__).resolve().parents[4]
EXT = REPO / "C-VRP_Cold-chainVehicleRoutingProblem"
RESULTS = EXT / "results/static_delivery"
TEACHERS = RESULTS / "algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/teachers.json"
PLANS = RESULTS / "fixed_adapt_repeat02_20261022/remote/repeat02/outputs/panel/training"


def customer_targets(routes):
    # Each customer row places half its mass on each neighbour, including two depot edges for a singleton.
    arcs = [(i, j) for r in routes
            for i, prev, nxt in zip(r, [0, *r[:-1]], [*r[1:], 0])
            for j in (prev, nxt)]
    if sorted(i for r in routes for i in r) != list(range(1, 101)):
        raise ValueError("Teacher does not cover the 100 customers exactly once")
    return np.asarray(arcs, dtype=int).T


def check_loss(runs):
    from masked_loss_batch import balance_reconstruction_targets

    targets, adjacencies = [], []
    for (i, j), masked in runs:
        counts = np.zeros((101, 101), dtype=np.float32)
        np.add.at(counts, (i, j), 1)
        counts[0] = counts[:, 0]
        targets.append(counts / counts.sum(axis=-1, keepdims=True))
        adjacencies.append(counts * ~(masked[:, None] | masked[None, :]))
    target, adjacency = np.stack(targets), np.stack(adjacencies)
    weights = np.ones(target.shape[:2], dtype=np.float32)
    weights[:, 0] = 0
    batch = dict(targets=target, adjacency=adjacency, row_weights=weights)
    adjusted = balance_reconstruction_targets(batch)
    mass = adjusted["targets"] * adjusted["row_weights"][..., None]
    assert np.allclose(adjusted["targets"].sum(axis=-1), 1)
    assert np.all(adjusted["row_weights"][:, 0] == 0) and adjusted["adjacency"] is adjacency
    assert np.array_equal(mass > 0, target * weights[..., None] > 0)
    expected_half = weights.sum(axis=-1) / 2
    for group in (adjacency > 0, adjacency == 0):
        np.testing.assert_allclose((mass * group).sum(axis=(-2,-1)), expected_half, rtol=1e-6)
    # Unequal fixed logits expose a mix-up between the row-normalised and weighted loss.
    logits = np.random.default_rng(0).normal(size=target.shape)
    logp = logits - np.logaddexp.reduce(logits, axis=-1, keepdims=True)
    for k, weighted in enumerate(mass):
        base = target[k] * weights[k, :, None]
        losses = []
        for group in (adjacency[k] > 0, adjacency[k] == 0):
            labels = base * group
            losses.append(-np.sum(labels * logp[k]) / labels.sum())
        np.testing.assert_allclose(-np.sum(weighted * logp[k]) / weighted.sum(), np.mean(losses), rtol=1e-6)


def main():
    raw = TEACHERS.read_bytes()
    teachers = json.loads(raw)
    if len(teachers) != 228 or any((r["task"]["fold"], r["task"]["role"]) != (0, "train") for r in teachers):
        raise ValueError("Expected the historical fold-zero training pool")
    digest = hashlib.sha256(raw).hexdigest()
    targets = [customer_targets(r["routes"]) for r in teachers]
    rows = []
    first_batches = []
    for rep in range(3):
        plan = json.loads((PLANS / f"f0_r{rep}/training_plan.json").read_text(encoding="utf8"))
        if plan["teacher_file_sha256"] != digest or plan["steps"] != 1440:
            raise ValueError("Training plan does not match source labels or step count")
        visible_total = 0
        for step, (idx, mask) in enumerate(zip(plan["teacher_indices"], plan["masks"], strict=True)):
            if len(mask) != 20 or len(set(mask)) != 20 or not set(mask) <= set(range(1,101)):
                raise ValueError("Unexpected customer mask")
            masked = np.zeros(101, dtype=bool)
            masked[mask] = True
            i,j = targets[idx]
            if step == 0:
                first_batches.append(((i, j), masked))
            visible_total += int(np.count_nonzero(~(masked[i] | masked[j])))
        if len(plan["masks"]) != plan["steps"]:
            raise ValueError("Incomplete archive")
        n = 200 * plan["steps"]
        rows.append(dict(repeat=plan["id"], updates=plan["steps"], visible=visible_total, hidden=n-visible_total,
                         visible_pct=100*visible_total/n, hidden_pct=100*(n-visible_total)/n))
    total_v = sum(r["visible"] for r in rows)
    total_h = sum(r["hidden"] for r in rows)
    if sys.argv[1:] == ["--check-loss"]:
        check_loss(first_batches)
        print("PASS: three archived masks, support, depot row, per-row normalization and weighted CE")
        return
    print(json.dumps(dict(fold=0, teacher_cases=38, teacher_conditions=228, mask_size=20,
                          measurement="customer-row positive CE target mass only; edge incidences each weighted 1/2",
                          teachers=str(TEACHERS.relative_to(REPO)), plan_root=str(PLANS.relative_to(REPO)),
                          updates=sum(r["updates"] for r in rows), repeats=rows,
                          visible_pct=100*total_v/(total_v+total_h), hidden_pct=100*total_h/(total_v+total_h)),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
