"""Solve one raw cold-chain projection using the staged strict-reuse engine."""
import argparse
import json
from pathlib import Path

from run import get_kernels


def main():
    import trial

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path, help="Raw projection JSON, or a panel of projections")
    parser.add_argument("output", type=Path, help="Path for a compressed solution and accepted trace")
    parser.add_argument("--case", help="Projection identifier when a panel is supplied")
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    document = json.loads(args.instance.read_text(encoding="utf-8"))
    rows = document if isinstance(document, list) else [document]
    if args.case:
        rows = [r for r in rows if r["case"] == args.case]
    if len(rows) != 1:
        parser.error("Supply one projection or select a unique --case")
    if args.output.exists():
        parser.error("Choose a new output for this solve")
    row = {key: rows[0][key] for key in trial.RAW_FIELDS}
    n = row["N"]
    if n not in (100,500,1000):
        parser.error("Supported projection sizes are 100, 500 and 1000 customers")
    trial.sized_evaluator(n)
    trial.nearest_constructor(n)
    engine = get_kernels(n)["reuse"]
    recipe = "dual_economic" if n == 100 else "economic"
    solution = trial.solve(row, recipe, args.seed, 60, engine, None)
    solution.update(arm="reuse", recipe=recipe)
    trial.write_result(args.output, solution)
    print(f"{row['case']}  {n} customers  {solution['terminal_U']:.2f} U")


if __name__ == "__main__":
    main()
