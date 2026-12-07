"""Check economic lower bounds against all previously audited strong-state actions."""

import argparse
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

from local_bound import JitOptions, local_split_value, np, score_moves

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round03", "round05")]
from alns_customer_labels import FreightDevTask, read, write
from state_search import relocated
from neighborhood_opportunity import development_entries, exact, psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    source = ROOT / "round05/alns_customer_labels01"
    cases = sorted(p.parent for p in source.glob("*/labels.npz"))
    if len(cases) != 4:
        raise ValueError("Expected the four completed full-neighborhood label archives")
    args.output.mkdir(parents=True, exist_ok=False)
    entries = []
    setup = perf_counter()
    warm = FreightDevTask(cases[0].name)
    engine = JitOptions(warm)
    local_split_value(engine.nodes, engine.distances, engine.params, np.asarray([1, 2], dtype=np.int32))
    warm_s = perf_counter() - setup
    for folder in cases:
        context = read(folder / "context.json")
        task = FreightDevTask(folder.name)
        if context["identity"] != task.identity():
            raise ValueError("Strong-parent input identity differs")
        routes = tuple(map(tuple, context["parent_routes"]))
        with np.load(folder / "labels.npz", allow_pickle=False) as data:
            moves, X, gain = (data[key] for key in ("moves", "X12", "gain_U"))
        values, timing = score_moves(task, routes, moves)
        reference = context["reference"]["strict_U"]
        exact_values = reference + gain
        violation = float(np.max(values - exact_values))
        if violation > 1e-7:
            index = int(np.argmax(values - exact_values))
            raise ValueError(f"Economic partition exceeds full Split at {folder.name}, move{moves[index]}: {violation}")
        day = development_entries()[folder.name]["source_delivery_day"]
        model = ROOT / "round03/customer_rankers01" / day / "raw_gap.npz"
        from neural_preference import PreferenceModel
        estimates = dict(distance=-X[:, 0], economic_partition=values,
                         neural=PreferenceModel.load(model).predict(X))
        oracle = max(0.0, float(gain.max()))
        ranks = {name: np.argsort(-scores, kind="stable") for name, scores in estimates.items()}
        regrets = {name: {k: oracle - max(0.0, float(gain[rank[:k]].max())) for k in (4, 8, 16)}
                   for name, rank in ranks.items()}
        near = list(map(int, ranks["distance"][:8]))
        hybrid = {name: near + [int(i) for i in rank if i not in set(near)][:8] for name, rank in ranks.items()}
        positions = {customer: index for index, customer in enumerate(context["base_order"])}
        # Materializing the selected orders checks the lower-bound partition and
        # canonical move representation against the owning full evaluator.
        selected = sorted({int(i) for rank in ranks.values() for i in rank[:16]})
        for index in selected:
            result = exact(task, relocated(tuple(context["base_order"]), positions, tuple(map(int, moves[index]))))
            if abs(result["strict_U"] - exact_values[index]) > 1e-7 or values[index] > result["strict_U"] + 1e-7:
                raise ValueError("Selected order disagrees with the full archived economic label")
        entry = dict(case=folder.name, moves=len(moves), timing=timing, maximum_bound_excess_U=violation,
                     guaranteed_improvements=int((values > reference + 1e-7).sum()),
                     positive_full_split_actions=int((gain > 1e-7).sum()),
                     topk_regret_U=regrets, hybrid16_regret_U={name: oracle - max(0.0, float(gain[ids].max()))
                                                             for name, ids in hybrid.items()},
                     independently_reconstructed_selected_orders=len(selected))
        entries.append(entry)
        write(args.output / f"{folder.name}.json", entry)
        print(folder.name, timing, regrets, flush=True)
        task.route.cache_clear()
    write(args.output / "summary.json", dict(status="PASS", scope="four exposed complete single-step neighborhoods",
                                              jit_setup_s=warm_s, cases=entries,
                                              checked_actions=sum(r["moves"] for r in entries),
                                              mean_hybrid16_regret_U={name: fmean(r["hybrid16_regret_U"][name] for r in entries)
                                                                      for name in estimates}))


if __name__ == "__main__":
    main()
