"""Open only the 27 previously scored order-bank cases in their frozen projection."""

from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "research/paper_preparation_20261023/bottleneck_plan/maskco_perishable_external_20261119"
REGISTRY = SOURCE / "heldout_sources.json"
BANK = SOURCE / "results/order_bank01"
CASE_COUNT = 27

sys.path.insert(0, str(ROOT / "C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
from profit_core import ProfitTask
from preflight_publication_model_v1 import nearest_neighbour_witness
from publication_model_v1_strict import PublicationModel, load_config


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def exposed_cases():
    registry = read(REGISTRY)
    admitted = {}
    for index in range(CASE_COUNT):
        path = BANK / f"{index}.json"
        case = read(path)["case"]
        info = registry["cases"][case]
        artifact = registry["derived_instances"][case]
        if case in admitted or info["geometry"] != artifact["geometry_sha256"]:
            raise ValueError("Order-bank case or mother geometry differs from the frozen original registry")
        admitted[case] = {
            "case": case, "archive_index": index, "archive": path,
            "dataset": info["dataset"], "geometry": info["geometry"],
            "path": SOURCE / artifact["file"], "source_sha256": artifact["sha256"],
            "source_original_reference": registry["sources"][case],
        }
    return admitted


class ExposedExternalTask(ProfitTask):
    """Reuse strict evaluation for already-scored Danish, XTW and GH projections."""

    def __init__(self, case):
        registration = exposed_cases()
        if case not in registration:
            raise ValueError(f"Case lies outside the already-scored order bank: {case}")
        entry = registration[case]
        raw = entry["path"].read_bytes()
        if sha256(raw).hexdigest() != entry["source_sha256"]:
            raise ValueError(f"Frozen external projection differs for {case}")
        document = json.loads(raw.decode("utf-8"))
        rows = document["nodes"]
        if document["case"] != case or [row[0] for row in rows] != list(range(101)):
            raise ValueError(f"Frozen external projection membership differs for {case}")
        if any(len(row) != 7 or not all(math.isfinite(value) for value in row)
               or row[3] < 0 or row[4] > row[5] or row[6] < 0 for row in rows):
            raise ValueError(f"Invalid physical inputs in the frozen projection for {case}")
        coordinates = [row[1:3] for row in rows]
        self.ins = dict(name=case, nodes=rows, distance=[[math.dist(i, j) for j in coordinates] for i in coordinates],
                        sha256=entry["source_sha256"], geometry_sha256=entry["geometry"],
                        path=entry["path"].relative_to(ROOT).as_posix())
        self.fold, self.role = 0, "exposed_development"
        self.c = load_config()
        self.condition = dict(profile="main_Product1", minimum_quality=.8, value_multiplier=1)
        self.model = PublicationModel(self.ins, self.c, "main_Product1", .8)
        self.route = lru_cache(maxsize=30000)(self.model.route)

    def initial(self):
        return tuple(result.route for result in nearest_neighbour_witness(self.model, True))
