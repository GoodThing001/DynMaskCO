"""Solve all three registered loading conditions consecutively on each day."""
import argparse
from pathlib import Path
from random import Random

from benchmark import HERE, load, read_day, row_for, run_arm, solve, trial


SEED = 74204
LANES = {6: (1, 2, 3, 4, 5), 0: (6, 7), 2: (8,), 4: (9,)}
CONDITIONS = ("both", "relax_kg", "relax_m3")


def main(cpu, output):
    output.mkdir(parents=True, exist_ok=True)
    with solve.on_cpu(cpu):
        for day in LANES[cpu]:
            orders, arrays = read_day(day)
            n = len(orders)
            lib = load(n)
            trial.sized_evaluator(n)
            sequence = Random(SEED + day).sample(CONDITIONS, len(CONDITIONS))
            for order, condition in enumerate(sequence):
                path = output / f"d{day}_{condition}.json.gz"
                if path.exists():
                    continue
                row = row_for(day, 6, orders)
                if condition == "relax_kg":
                    row["config"]["routing"]["capacity_kg"] = float(orders.WEIGHT.sum())
                if condition == "relax_m3":
                    row["volume_limit_m3"] = float(orders.VOLUME.sum())
                raw = run_arm(row, arrays["mostlikely"], arrays["distance_matrix"], lib, "V2", SEED, 60.,
                              recover_overflow=None)
                raw.update(day=day, traffic="mostlikely", cpu=cpu, order=order, loading=condition)
                trial.write_result(path, raw)
                print(path.name, len(raw["history"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=int, choices=LANES, required=True)
    parser.add_argument("--output", type=Path, default=HERE / "capacity01")
    args = parser.parse_args()
    main(args.cpu, args.output)
