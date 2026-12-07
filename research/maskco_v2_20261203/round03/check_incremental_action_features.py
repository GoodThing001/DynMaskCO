"""Validate local relocation features on archived and registered development data."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROUND02 = HERE.parent / "round02"
sys.path.insert(0, str(ROUND02))
from check_incremental_p10 import ROOT, STUDY, KnownP10Prototype, load_size_adapter, read
from check_incremental_split import CORPORA, FreightDevTask, ProfitTask, Scope, identity, restricted_scope
from check_vector_features import FIELDS, compare, flatten
from vector_features import prepare_features as vector_prepare
from incremental_action_features import prepare

import numpy as np
import psutil


SEED = 72319
CHUNK = 512


def moved_order(base, positions, move):
    moved, after = move
    start = positions[moved]
    target = positions[after] + 1
    if start < target:
        return base[:start] + base[start + 1:target] + (moved,) + base[target:]
    return base[:target] + (moved,) + base[target:start] + base[start + 1:]


def infer_move(base, positions, changed):
    # A single relocation has two possible explanations only for an adjacent swap.
    first = next(index for index, pair in enumerate(zip(base, changed)) if pair[0] != pair[1])
    for moved in (base[first], changed[first]):
        new_position = changed.index(moved)
        move = moved, changed[new_position - 1] if new_position else 0
        if moved_order(base, positions, move) == changed:
            return move
    raise ValueError("Archived labeled candidate is not a single-customer relocation")


def all_moves(base):
    predecessors = dict(zip(base, (0, *base[:-1])))
    return np.array([(moved, after) for moved in base for after in (0, *base)
                     if after != moved and after != predecessors[moved]], dtype=np.intp)


def check_context(task, base, moves, archive=None):
    positions = {customer: index for index, customer in enumerate(base)}
    positions[0] = -1
    start = perf_counter()
    scorer = prepare(task, base)
    prepare_time = perf_counter() - start
    reference = vector_prepare(task, base)
    started = perf_counter()
    proposed = scorer.score_moves(moves)
    local_s = perf_counter() - started
    max_error = np.zeros(len(FIELDS))
    stored_error = np.zeros(len(FIELDS))
    reference_s = materialize_s = 0.0
    for offset in range(0, len(proposed), CHUNK):
        stop = min(offset + CHUNK, len(proposed))
        started = perf_counter()
        orders = [moved_order(base, positions, move) for move in moves[offset:stop]]
        materialize_s += perf_counter() - started
        started = perf_counter()
        expected = flatten(reference.score_many(orders))
        reference_s += perf_counter() - started
        max_error = np.maximum(max_error, compare(expected, proposed[offset:stop]))
        if archive is not None:
            stored_error = np.maximum(stored_error, compare(flatten(archive[offset:stop]), proposed[offset:stop]))
    output = {"proposals": len(proposed), "task_and_base_setup_s": prepare_time,
              "local_scoring_s": local_s, "vector_scoring_s": reference_s,
              "order_materialization_s": materialize_s,
              "max_abs_error": dict(zip(FIELDS, max_error.tolist()))}
    if archive is not None:
        output["stored_label_max_abs_error"] = dict(zip(FIELDS, stored_error.tolist()))
    return output


def records(path):
    with path.open(encoding="utf8") as handle:
        return [json.loads(line) for line in handle]


def check_archive():
    rng = random.Random(SEED)
    grouped = defaultdict(lambda: defaultdict(list))
    for context in records(CORPORA["archived"]):
        grouped[context["geometry"]][context["case"]].append(context)
    chosen = []
    for geometry in sorted(grouped):
        cases = grouped[geometry]
        chosen.extend(rng.choice(cases[case]) for case in rng.sample(sorted(cases), 2))
    scope = Scope("maskco_v2_incremental_action_features",
                  frozenset(identity(context["case"], 0, "train") for context in chosen))
    rows = []
    with restricted_scope(scope):
        for context in chosen:
            case = context["case"]
            task = ProfitTask(case, fold=0, role="train")
            base = tuple(context["base_order"])
            rows.append(dict(check_context(task, base, all_moves(base)), case=case,
                             pool=context["state"], bundle=context["bundle"]))
    return rows


def check_customer_labels():
    corpus = HERE / "customer_training01/actions.jsonl"
    grouped = defaultdict(list)
    for context in records(corpus):
        grouped[context["case"]].append(context)
    output = []
    for case, contexts in grouped.items():
        task = FreightDevTask(case)
        for context in contexts:
            base = tuple(context["base_order"])
            positions = {customer: index for index, customer in enumerate(base)}
            positions[0] = -1
            moves, values = [], []
            for action in context["actions"]:
                moves.append(infer_move(base, positions, tuple(action["order"])))
                values.append((action["distance"], action["economy"], action["features"]))
            output.append(dict(check_context(task, base, moves, values), case=case, epoch=context["bundle"]))
    return output


def check_scale():
    instances = read(STUDY / "instances.json")
    prototypes = {record["N"]: record for record in instances
                  if record["panel"] == "P10" and record["case"] == "xtw_n716_p100"}
    adapter = load_size_adapter()
    prototype = KnownP10Prototype(prototypes[100])

    def original(case, *, fold, role):
        if case != prototype.ins["name"] or fold != prototype.fold or role != prototype.role:
            raise ValueError("P10 evaluator requested a different exposed case")
        return prototype

    rows = []
    for block, placement in enumerate(read(STUDY / "panel.json")):
        record = instances[placement["instance"]]
        if record["panel"] != "P10" or record["case"] != prototype.ins["name"] or (
            record["N"] not in (100, 500) or placement["replicate"] != 0
        ):
            continue
        factory, _ = adapter(None, original, record)
        task = factory(record["case"], fold=0, role="external_test")
        file = STUDY / "outputs" / f"{block}_ORDER_SPLIT_D.json"
        endpoint = read(file)
        if endpoint["case"] != record["case"] or endpoint["N"] != record["N"]:
            raise ValueError("P10 candidate workload identity differs")
        base = tuple(customer for route in endpoint["initial_routes"] for customer in route)
        rows.append(dict(check_context(task, base, all_moves(base)), case=record["case"], N=record["N"],
                         source=file.relative_to(ROOT).as_posix()))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new report file")
    psutil.Process().cpu_affinity([7])
    started = perf_counter()
    archive = check_archive()
    print("Archived R/RC comparisons complete", flush=True)
    labels = check_customer_labels()
    print("Registered VRPPDL labeled-action comparisons complete", flush=True)
    scale = check_scale()
    groups = {"R_RC_archive_all_moves": archive, "VRPPDL_registered_customer_labels": labels,
              "P10_exposed_all_moves": scale}
    summary = {"status": "PASS", "logical_cpus": psutil.Process().cpu_affinity(), "sample_seed": SEED,
               "reference_chunk_size": CHUNK, "elapsed_s": perf_counter() - started,
               "max_abs_error": {field: max(row["max_abs_error"][field] for rows in groups.values() for row in rows)
                                 for field in FIELDS}, "groups": groups}
    args.output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"max_abs_error": summary["max_abs_error"], "p10": scale}, indent=2))


if __name__ == "__main__":
    main()
