"""Rebuild exactly the nine P4 instances and verify the archived paired starts."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
P4 = V2.parent / "paper_preparation_20261023/bottleneck_plan/final_paper_experiments/P4_solomon_coldchain"
ROOT = V2.parents[1]
sys.path[:0] = [str(V2 / "round153"), str(V2 / "round142"),
                str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask
from profit_core import load_original, load_config

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def main():
    phase = read(P4 / "results/phase.json")
    methods = phase["methods"]
    blocks = phase["blocks"]
    if len(methods) != 18 or len(blocks) != 27 or phase["seconds"] != 60:
        raise ValueError("Unexpected P4 design")
    records = []
    config = load_config()
    for i, block in enumerate(blocks):
        case, seed = block["case"], block["seed"]
        values = {m: read(P4 / "results/out" / f"{i}_{m}.json") for m in methods}
        ref = values["ORDER_SPLIT"]
        if any((v["case"], v["seed"], v["budget_s"], v["status"], v["cpu"],
                v["initial_routes"], v["initial_U"]) !=
               (case, seed, 60, "AUDITED", ref["cpu"], ref["initial_routes"], ref["initial_U"])
               for v in values.values()):
            raise ValueError(f"P4 block differs: {i}")
        row = dict(case=case, N=100, source=case[:2].upper(), seed=seed, cpu=ref["cpu"][0], config=config,
                   condition=dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1),
                   nodes=load_original(case, config)["nodes"], initial_routes=ref["initial_routes"],
                   initial_U=ref["initial_U"])
        task = ProjectionTask(row)
        u0 = task.evaluate(task.initial(), audit=True)["net_benefit_U"]
        if abs(u0 - row["initial_U"]) > 1e-6:
            raise ValueError(f"Archived start cannot be rescored: {i}")
        for m, v in values.items():
            u = task.evaluate(v["routes"], audit=True)["net_benefit_U"]
            if abs(u - v["U"]) > 1e-6 or not 0 <= v["selected_s"] <= 60:
                raise ValueError(f"Archived endpoint differs: {i}/{m}")
        row["historical_U"] = {m: v["U"] for m, v in values.items()}
        records.append(row)
    (HERE / "panel.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(records)} original paired starts, {len(records)*len(methods)} rescored P4 endpoints")
    print(f"Archived cores: {sorted({r['cpu'] for r in records})}")

if __name__ == "__main__":
    main()
