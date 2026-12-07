"""Describe exact full-Split residuals above feasible local economic partitions."""

import argparse
from pathlib import Path
import sys

from local_bound import np, score_moves

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round03", "round05")]
from alns_customer_labels import FreightDevTask, read, write
from neighborhood_opportunity import psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    args.output.mkdir(parents=True, exist_ok=False)
    reports = []
    for folder in sorted((ROOT / "round05/alns_customer_labels01").glob("*/labels.npz")):
        task = FreightDevTask(folder.parent.name)
        context = read(folder.parent / "context.json")
        with np.load(folder, allow_pickle=False) as original:
            moves, features, gains = (original[key] for key in ("moves", "X12", "gain_U"))
        bound, timing = score_moves(task, context["parent_routes"], moves)
        reference = context["reference"]["strict_U"]
        values = reference + gains
        residual = values - bound
        if residual.min() < -1e-7:
            raise ValueError("A proposed feasible partition exceeds the full exact optimum")
        np.savez_compressed(args.output / f"{task.ins['name']}.npz", moves=moves, X12=features,
                            gain_U=gains, local_bound_gain_U=bound - reference,
                            full_minus_local_U=residual)
        reports.append(dict(case=task.ins["name"], actions=len(moves),
                            residual_nonzero_count=int((residual > 1e-7).sum()),
                            residual_quantiles_U=np.quantile(residual, [0, .5, .9, .99, 1]).tolist(),
                            true_positive_count=int((gains > 1e-7).sum()),
                            positives_not_certified_by_local=int(((gains > 1e-7) & (bound <= reference + 1e-7)).sum()),
                            timing=timing))
        print(reports[-1], flush=True)
        task.route.cache_clear()
    write(args.output / "summary.json", dict(scope="four exposed complete ALNS-state neighborhoods",
                                              cases=reports, actions=sum(r["actions"] for r in reports),
                                              residual_nonzero_count=sum(r["residual_nonzero_count"] for r in reports)))


if __name__ == "__main__":
    main()
