"""Collect strictly audited ALNS-state actions without learned acquisition."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ("round08", "round03")]
from common_prefix import donor, registered_blocks, staged, write
from state_search import neighborhood, relocated, exact, np
from incremental_action_features import prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cpu", type=int, default=7)
    args = parser.parse_args()
    process = staged.psutil.Process()
    process.cpu_affinity([args.cpu])
    blocks = sorted((r for r in registered_blocks() if r["seed"] == 72319), key=lambda r: r["case"])
    if len(blocks) != 10:
        raise ValueError("Expected ten already audited development ALNS parents")
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / "plan.json", dict(cases=[b["case"] for b in blocks], sampling_seed=72335,
                                           nearest=128, random=128, learned_acquisition=False,
                                           cpu=[args.cpu], available_memory_bytes=staged.psutil.virtual_memory().available))
    records = []
    started = perf_counter()
    for index, block in enumerate(blocks):
        case = block["case"]
        task = staged.FreightDevTask(case)
        parent = donor(task, block)
        routes = tuple(map(tuple, parent["handoff"]["routes"]))
        audited = task.evaluate(routes, audit=True)
        if abs(audited["net_benefit_U"] - parent["handoff"]["U"]) > 1e-7:
            raise ValueError("Pure ALNS parent differs under independent recomputation")
        base, moves = neighborhood(routes)
        X = prepare(task, base).score_moves(moves)
        nearest = np.argsort(X[:, 0], kind="stable")[:128]
        other = np.setdiff1d(np.arange(len(moves)), nearest, assume_unique=True)
        rng = np.random.default_rng([72335, index])
        selected = list(map(int, nearest)) + list(map(int, rng.choice(other, 128, replace=False)))
        if len(set(selected)) != 256:
            raise ValueError("Independent candidate pool contains duplicate moves")
        positions = {customer: j for j, customer in enumerate(base)}
        reference = exact(task, base)
        actions = []
        for j, slot in enumerate(selected):
            order = relocated(base, positions, moves[slot])
            result = exact(task, order)
            actions.append(dict(result, order=order, move=moves[slot], distance=float(X[slot, 0]),
                                economy=float(X[slot, 1]), features=X[slot, 2:].tolist(),
                                gain_U=result["strict_U"] - reference["strict_U"],
                                exposure="distance" if j < 128 else "random"))
        entry = staged.development_entries()[case]
        record = dict(case=case, country=entry["country"], source_delivery_day=entry["source_delivery_day"],
                      geometry=task.ins["geometry_sha256"], state=f"pure_alns_{case}_72319", bundle=0,
                      case_identity=task.identity(), source_node_ids=task.source_node_ids,
                      parent_routes=routes, parent_U=parent["handoff"]["U"], base_order=base,
                      reference=reference, actions=actions, source_parent=parent["source"],
                      learned_acquisition=False, candidate_universe=len(moves))
        records.append(record)
        write(args.output / f"{case}.json", record)
        print(case, "positive", sum(a["gain_U"] > 1e-7 for a in actions), flush=True)
        task.route.cache_clear()
    (args.output / "actions.jsonl").write_text("".join(json.dumps(r, allow_nan=False) + "\n" for r in records),
                                             encoding="utf-8")
    summary = dict(status="COMPLETE", development_days=10, parent_states=10, learned_acquisition=False,
                   labeled_actions=2560, exact_split_calls=2570, independent_full_audits=2580,
                   improving_actions=sum(a["gain_U"] > 1e-7 for r in records for a in r["actions"]),
                   maximum_audit_error_U=max(max(r["reference"]["audit_error_U"],
                                                *(a["audit_error_U"] for a in r["actions"])) for r in records),
                   elapsed_s=perf_counter() - started)
    write(args.output / "metrics.json", summary)
    print(summary)


if __name__ == "__main__":
    main()
