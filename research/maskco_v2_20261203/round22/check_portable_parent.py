"""Verify the portable adapter and its first bound-guided batch on one saved v1 solution."""

import argparse
import json
from pathlib import Path
import sys

from v1_then_economics import EPS, partition_candidates


HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
CASE, SEED = "vrppdl_be_fr_2_f_p100", 72319
DONOR = PROJ / "round15/batch_return01/matched90" / f"{CASE}_{SEED}" / "v1.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    bundle = HERE / "bundle03"
    for directory in (PROJ / "round04", PROJ / "round16", bundle):
        sys.path.insert(0, str(directory))
    import staged
    import state_search
    import profit_core as core
    import experiment_scope as access
    from exported_task import install
    from local_bound import np, score_moves

    staged.psutil.Process().cpu_affinity([7])
    inputs = staged.read_json(bundle / "development_inputs.json")
    original = staged.FreightDevTask(CASE)
    core._v2_export_base = core.ProfitTask
    factory = install(core, access, inputs)
    donor = staged.read_json(DONOR)
    routes = tuple(map(tuple, donor["routes"]))
    parent_u = donor["U"]
    source = inputs["cases"][CASE]
    scope = access.Scope("round22_saved_dev_parent", frozenset({(0, "development", CASE)}))
    with access.restricted_scope(scope):
        task = factory(CASE)
        original_score = original.evaluate(routes, audit=True)
        portable_score = task.evaluate(routes, audit=True)
        if ((donor["case"], donor["seed"], donor["method"], donor["status"]) != (CASE, SEED, "ORDER_SPLIT", "AUDITED")
            or task.identity() != original.identity() or task.source_node_ids != original.source_node_ids
            or task.initial() != original.initial() or task.initial() != tuple(map(tuple, source["initial_routes"]))
            or not original_score["independently_audited"] or not portable_score["independently_audited"]
            or abs(original_score["net_benefit_U"] - parent_u) > EPS or abs(portable_score["net_benefit_U"] - parent_u) > EPS):
            raise ValueError("Portable task or saved native benchmark parent differs")

        timing = dict.fromkeys(("candidate_generation_s", "features_s", "prediction_s", "ranking_s"), 0.0)
        provider = partition_candidates(staged.StateCandidates, score_moves, np)
        frontier = provider(task, routes, None, "hybrid", timing, np.random.default_rng(SEED))
        orders = frontier.next_block()
        descriptors = {state_search.relocated(frontier.base, frontier.positions, frontier.moves[i]): frontier.moves[i]
                       for i in frontier.used_indices}
        moves = [descriptors[order] for order in orders]
        bounds, _ = score_moves(task, routes, moves)
        reference = staged.exact(task, frontier.base)
        if len(orders) != 16 or len(set(orders)) != 16 or reference["strict_U"] + EPS < parent_u:
            raise ValueError("First bound-priority shortlist or unedited exact reference differs")
        output = []
        for i, (order, move, bound) in enumerate(zip(orders, moves, bounds)):
            exact = staged.exact(task, order)
            strict = original.evaluate(exact["routes"], audit=True)
            if (not strict["independently_audited"] or float(bound) > exact["strict_U"] + EPS
                or abs(strict["net_benefit_U"] - exact["strict_U"]) > EPS):
                raise ValueError("Certified local bound or portable full exact score differs")
            output.append({"priority": "distance" if i < 8 else "local_bound", "move": move,
                           "lower_U": float(bound), "strict_U": exact["strict_U"],
                           "independent_original_U": strict["net_benefit_U"]})
    with args.output.open("x", encoding="utf8") as stream:
        json.dump({"status": "PASS", "case": CASE, "seed": SEED, "parent_U": parent_u,
                   "donor": DONOR.relative_to(PROJ).as_posix(), "unaltered_order_U": reference["strict_U"],
                   "neighborhood_descriptors": len(frontier.moves), "candidates_checked": len(output),
                   "candidates": output}, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
