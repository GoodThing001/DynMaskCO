"""Write the disabled fold0 development matrix from frozen role metadata."""
import csv
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXT = ROOT / "C-VRP_Cold-chainVehicleRoutingProblem"
FOLDS = EXT / "results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json"
CATALOG = EXT / "results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json"
OUTPUT = HERE / "matrix_380_DISABLED.csv"
ARMS = ("B60", "G", "P", "Z", "ALNS60")
SEEDS = (8100, 8101)


def main():
    fold = json.loads(FOLDS.read_text(encoding="utf-8"))["folds"][0]
    checkpoint = next(c for c in json.loads(CATALOG.read_text(encoding="utf-8"))["checkpoints"]
                      if c["id"] == "f0_r0")
    cases = fold["train"]
    assert len(cases) == 38 and len(set(cases)) == 38
    fields = ("order", "unit_id", "case", "geometry", "fold", "role", "arm",
              "search_seed", "checkpoint_id", "train_seed", "checkpoint_remote_directory",
              "checkpoint_metadata", "online_seconds", "base_seconds", "extension_seconds",
              "independent_cache", "enabled", "authorization")
    metadata = str(EXT / "results/static_delivery/fixed_adapt_repeat02_20261022/remote/repeat02/outputs/panel/training/f0_r0/checkpoint/checkpoint.json")
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        order = 0
        for seed in SEEDS:
            for case in cases:
                geometry = "RC" if case.startswith("rc") else "R"
                for arm in ARMS:
                    order += 1
                    writer.writerow(dict(order=order, unit_id=f"ERP_f0_{case}_{seed}_{arm}",
                                         case=case, geometry=geometry, fold=0, role="train",
                                         arm=arm, search_seed=seed,
                                         checkpoint_id=checkpoint["id"] if arm != "ALNS60" else "",
                                         train_seed=checkpoint["train_seed"] if arm != "ALNS60" else "",
                                         checkpoint_remote_directory=checkpoint["remote_directory"] if arm != "ALNS60" else "",
                                         checkpoint_metadata=metadata if arm != "ALNS60" else "",
                                         online_seconds=60,
                                         base_seconds=45 if arm in ("G", "P", "Z") else 60 if arm == "B60" else 0,
                                         extension_seconds=15 if arm in ("G", "P", "Z") else 0,
                                         independent_cache=True, enabled=False,
                                         authorization="NOT_AUTHORIZED"))
    print(f"{order} disabled units; R={sum(c.startswith('r') and not c.startswith('rc') for c in cases)}, RC={sum(c.startswith('rc') for c in cases)}")


if __name__ == "__main__":
    main()
