"""Load existing audited external orders and freight customer actions."""

from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / item) for item in ("round03", "round05", "data")]
from state_search import FreightDevTask, np, read_json
from exposed_external import ExposedExternalTask, exposed_cases
from neighborhood_opportunity import ROUND02
from multigeometry_replay import design, read_jsonl
from route_conditioned import parent_context
from directed_edge import build_pool


EXTERNAL = HERE / "external_archive01"
FREIGHT = HERE.parent / "round03/customer_training01/actions.jsonl"


def load_external():
    entries = exposed_cases()
    prepared = []
    for case in sorted(entries):
        task = ExposedExternalTask(case)
        directory = EXTERNAL / case
        context = read_json(directory / "contexts.json")
        if task.identity() != context["case_identity"]:
            raise ValueError(f"External parent differs from registered projection for {case}")
        with np.load(directory / "labels.npz", allow_pickle=False) as stored:
            all_orders, all_nodes, all_delta, all_gains = (
                stored[key] for key in ("orders", "parent_node_context", "X12", "gain_U")
            )
            for i, pool in enumerate(context["pools"]):
                orders = all_orders[i]
                base = pool["base_order"]
                if orders[0].tolist() != base:
                    raise ValueError(f"External first persisted order did not define the base for {case}")
                preparation = build_pool(task, base, orders, all_nodes[i], all_delta[i])
                prepared.append(dict(case=case, source=context["source"], geometry=context["mother_geometry"],
                                     state=i, gain=all_gains[i], pool=preparation))
    geometries = Counter((row["source"], row["geometry"]) for row in prepared)
    if len(prepared) != 162 or len(geometries) != 20 or sum(len(p["gain"]) for p in prepared) != 7776:
        raise ValueError("Registered external corpus is incomplete")
    return prepared


def load_freight(*, exclude_day=None):
    raw = read_jsonl(FREIGHT)
    if exclude_day is not None:
        raw = [row for row in raw if row["source_delivery_day"] != exclude_day]
    prepared = []
    for case in sorted({row["case"] for row in raw}):
        task = FreightDevTask(case)
        for row in (item for item in raw if item["case"] == case):
            if task.identity() != row["case_identity"]:
                raise ValueError(f"Freight input provenance mismatch for {case}")
            routes = tuple(map(tuple, row["parent_routes"]))
            base = row["base_order"]
            if [customer for route in routes for customer in route] != base:
                raise ValueError(f"Freight original parent does not reproduce the known base for {case}")
            nodes = parent_context(task, routes)
            actions = row["actions"]
            orders = [action["order"] for action in actions]
            delta = np.array([design(action, "learned") for action in actions])
            pool = build_pool(task, base, orders, nodes, delta)
            fields = {key: row[key] for key in ("case", "country", "source_delivery_day", "geometry", "state", "bundle")}
            prepared.append(dict(fields, pool=pool, gain=np.array([a["gain_U"] for a in actions]),
                                 orders=orders, base=base))
        task.route.cache_clear()
    expected_days = 10 - int(exclude_day is not None)
    if len(prepared) != 4 * expected_days or len({p["geometry"] for p in prepared}) != expected_days or (
        sum(len(p["gain"]) for p in prepared) != 128 * expected_days
    ):
        raise ValueError("Registered ten-day freight corpus is incomplete")
    return prepared
