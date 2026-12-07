"""Re-evaluate all sparse/dense matched endpoints under the strict size adapter."""

import argparse
from pathlib import Path
from statistics import fmean

from sparse_matched import EPS, POLICIES, PROJ, SECONDS, SEED, ExposedP10, blocks, name, read, write


ARMS = tuple(variant for variant, _, _ in POLICIES)


def verify(task, initial, initial_u, plan, row, arm):
    identity = task.identity()
    if (row["variant"] != arm or row["case"] != plan["case"] or row["N"] != plan["N"]
            or row["source_identity"] != identity or row["logical_cpus"] != [plan["cpu"]] or row["seed"] != SEED
            or tuple(map(tuple, row["initial_routes"])) != initial or abs(row["initial_U"] - initial_u) > EPS
            or row["seconds"] != SECONDS or not 0.0 <= row["selected_s"] <= SECONDS):
        raise ValueError("Scale pairing, source size, affinity or common start changed")
    history = row["history"]
    if any(b["U"] <= a["U"] + 1e-7 or b["elapsed_s"] < a["elapsed_s"] for a, b in zip(history, history[1:])) or (
        history[-1]["elapsed_s"] != row["selected_s"] or abs(history[-1]["U"] - row["U"]) > EPS
    ):
        raise ValueError("Selected incumbent or its audited acceptance clock differs")
    task.route.cache_clear()
    audited = task.evaluate(row["routes"], audit=True)
    if abs(audited["net_benefit_U"] - row["U"]) > EPS:
        raise ValueError("Fresh independent terminal audit disagrees")
    return dict(U=audited["net_benefit_U"], gain_U=audited["net_benefit_U"] - initial_u,
                edit_calls=row["candidate_calls"], timely_exact_calls=row["timely_exact_calls"],
                generated_descriptors=row["generated_descriptors"], states_prepared=row["states_prepared"],
                selected_s=row["selected_s"], static_search_setup_s=row["static_search_setup_s"],
                timing=row["timing"], used_vehicles=audited["used_vehicles"])


def compare(directory):
    planned = read(directory / "plan.json")
    if planned["blocks"] != blocks() or planned["seed"] != SEED or planned["seconds"] != SECONDS or (
        read(directory / "complete.json")["endpoints"] != 18
    ):
        raise ValueError("Expected all registered 18 scale endpoints")
    panel = ExposedP10()
    records = []
    expected_models = [f"round02/neural_pairwise01/local/fold{fold}_learned.npz" for fold in (0, 1)]
    for block in planned["blocks"]:
        folder = directory / name(block)
        plan = read(folder / "plan.json")
        task, initial, score = panel.task(block["case"], block["N"])
        if any(plan[field] != expected for field, expected in block.items()) or plan["identity"] != task.identity() or (
            plan["seed"] != SEED or plan["models"] != expected_models or set(plan["policies"]) != set(ARMS)
            or plan["seconds"] != SECONDS or read(folder / "complete.json")["arms"] != plan["policies"]
        ):
            raise ValueError("Block identity, execution sequence or fixed checkpoints changed")
        values = {}
        for arm in ARMS:
            values[arm] = verify(task, initial, score["net_benefit_U"], plan, read(folder / f"{arm}.json"), arm)
        task.route.cache_clear()
        records.append(dict(block, values=values,
                            sparse_neural_minus_dense_U=values["sparse_hybrid"]["U"] - values["dense_hybrid"]["U"],
                            neural_minus_nonlearned_same_sparse_U=values["sparse_hybrid"]["U"] - values["sparse_distance_random"]["U"]))
    sizes = {}
    for size in (200, 500):
        group = [row for row in records if row["N"] == size]
        assays = ("sparse_neural_minus_dense_U", "neural_minus_nonlearned_same_sparse_U")
        sizes[size] = {
            "means_U": {field: fmean(row[field] for row in group) for field in assays},
            "wins": {field: sum(row[field] > 1e-7 for row in group) for field in assays},
            "candidate_calls_mean": {arm: fmean(row["values"][arm]["edit_calls"] for row in group) for arm in ARMS},
            "feature_prediction_s_mean": {arm: fmean(sum(row["values"][arm]["timing"][field]
                for field in ("features_s", "prediction_s")) for row in group) for arm in ARMS},
            "mean_static_setup_s": {arm: fmean(row["values"][arm]["static_search_setup_s"] for row in group) for arm in ARMS},
        }
    return dict(status="PASS", independent_terminal_audits=18, case_size_common_starts=6,
                comparison_scope="already exposed P10; three mothers per scale, fixed seed; no formal confirmation",
                by_size=sizes, records=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report file")
    checked = compare(args.input)
    write(args.output, checked)
    print(checked["by_size"])


if __name__ == "__main__":
    main()
