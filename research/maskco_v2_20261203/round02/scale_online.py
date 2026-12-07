"""Test complete search on exposed P10 scale cases using a compact neural utility."""

import argparse
import json
from pathlib import Path

import online
import online_efficient
from check_incremental_p10 import STUDY, KnownP10Prototype, load_size_adapter, read
from neural_preference import PreferenceModel

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent


class Ensemble:
    def __init__(self):
        self.models = [PreferenceModel.load(HERE / "neural_pairwise01/archive" / f"fold{fold}_learned.npz")
                       for fold in range(2)]

    def predict(self, X):
        return np.mean([model.predict(X) for model in self.models], axis=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=(50, 100, 200, 500), required=True)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--cpu", type=int, default=7)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([args.cpu])
    args.output.mkdir(parents=True, exist_ok=False)
    online.pool = online_efficient.pool
    online.exact_split = online_efficient.split
    online.ranked = online_efficient.ranked
    instances = read(STUDY / "instances.json")
    protos = {r["case"]: r for r in instances if r["panel"] == "P10" and r["N"] == 100}
    adapter = load_size_adapter()
    model = Ensemble()
    results = []
    (args.output / "plan.json").write_text(json.dumps({"size": args.size, "seconds": args.seconds,
        "seed": 72315, "arms": ["distance", "neural"], "cpu": args.cpu,
        "role": "development scale test on already exposed P10 mother instances",
        "models": "equal average of both frozen R/RC neural utility folds"}, indent=2) + "\n")
    for block, placement in enumerate(read(STUDY / "panel.json")):
        record = instances[placement["instance"]]
        if record["panel"] != "P10" or record["N"] != args.size or placement["replicate"] != 0:
            continue
        prototype = KnownP10Prototype(protos[record["case"]])

        def original(case, *, fold, role):
            if case != record["case"] or fold != 0 or role != "external_test":
                raise ValueError("Unexpected P10 case requested")
            return prototype

        factory, _ = adapter(None, original, record)
        task = factory(record["case"], fold=0, role="external_test")
        task.ins["geometry_sha256"] = record["case"]
        archived = read(STUDY / "outputs" / f"{block}_ORDER_SPLIT_D.json")
        initial = tuple(tuple(route) for route in archived["initial_routes"])
        if abs(task.evaluate(initial, audit=True)["net_benefit_U"] - archived["initial_U"]) > 1e-6:
            raise ValueError("Archived scale initializer changed")
        arms = ["distance", "neural"]
        np.random.default_rng(72315 + block).shuffle(arms)
        for arm in arms:
            row = online.solve(task, initial, model if arm == "neural" else None, arm, 72315, args.seconds)
            row["N"] = args.size
            path = args.output / f"{record['case']}_{arm}.json"
            path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
            results.append(row)
            print(record["case"], args.size, arm, row["gain_U"], row["exact_calls"], flush=True)
    summary = {"endpoints": len(results), "all_positive_improvement": all(r["gain_U"] > 1e-7 for r in results),
               "all_have_reconstruction": all(r["exact_calls"] > 0 for r in results),
               "max_selected_s": max(r["selected_s"] for r in results)}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
