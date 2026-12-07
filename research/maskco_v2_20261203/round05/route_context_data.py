"""Recover visible parent timelines and canonical move tokens for fixed action labels."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round03"))
from state_search import FreightDevTask, neighborhood, np, relocated
from neighborhood_opportunity import ROUND01, ROUND02
from replay import CASES, ProfitTask, Scope, identity, restricted_scope, states
from multigeometry_replay import design, read_jsonl
from route_conditioned import incident_vertices, parent_context


FREIGHT = HERE.parent / "round03/customer_training01/actions.jsonl"
OLD = ROUND01 / "result01/actions.jsonl"


def canonical_move(base, order, positions, eligible):
    first = next(index for index, (a, b) in enumerate(zip(base, order)) if a != b)
    moved_options = sorted((base[first], order[first]), key=positions.__getitem__)
    for moved in moved_options:
        insertion = order.index(moved)
        move = moved, order[insertion - 1] if insertion else 0
        if move in eligible and relocated(base, positions, move) == order:
            return move
    raise ValueError("Stored edit does not round-trip to a canonical online move")


def extract(task, context, parent_routes, active_routes):
    base, descriptors = neighborhood(active_routes)
    if base != tuple(context["base_order"]):
        raise ValueError("Observed parent routes do not reproduce the stored base order")
    positions = {customer: i for i, customer in enumerate(base)}
    allowed = set(descriptors)
    actions = context["actions"]
    moves = [canonical_move(base, tuple(row["order"]), positions, allowed) for row in actions]
    vertices = incident_vertices(base, moves)
    physical = parent_context(task, parent_routes)[vertices]
    delta = np.asarray([design(row, "learned") for row in actions])
    if not np.isfinite(physical).all() or not np.isfinite(delta).all():
        raise ValueError("Unexpected nonfinite input in observed parent route timelines")
    keys = ("case", "geometry", "state", "bundle")
    if "source_delivery_day" in context:
        keys += ("country", "source_delivery_day")
    return {**{key: context[key] for key in keys}, "delta": delta, "nodes": physical,
            "vertices": vertices, "moves": moves, "gain": np.asarray([r["gain_U"] for r in actions])}


def prepare_data():
    scope = Scope("maskco_v2_route_conditioned_replay",
                  frozenset(identity(case, 0, "train") for case in CASES))
    local = read_jsonl(OLD)
    old = []
    with restricted_scope(scope):
        for index, case in enumerate(CASES):
            task = ProfitTask(case, fold=0, role="train")
            parents = {state: routes for state, routes, _ in states(index, case, task)}
            for context in (r for r in local if r["case"] == case):
                routes = parents[context["state"]]
                active = tuple(routes[i] for i in context["bundle"])
                old.append(extract(task, context, routes, active))
            task.route.cache_clear()

    new = []
    contexts = read_jsonl(FREIGHT)
    for case in sorted({c["case"] for c in contexts}):
        task = FreightDevTask(case)
        for context in (r for r in contexts if r["case"] == case):
            if task.identity() != context["case_identity"]:
                raise ValueError("Parent case identity differs from audited action labels")
            routes = tuple(map(tuple, context["parent_routes"]))
            new.append(extract(task, context, routes, routes))
        task.route.cache_clear()
    if (
        len(old) != 68 or len(new) != 40 or sum(len(c["gain"]) for c in old) != 2137
        or sum(len(c["gain"]) for c in new) != 1280
    ):
        raise ValueError("Prepared physical contexts did not cover both original datasets")
    return old, new
