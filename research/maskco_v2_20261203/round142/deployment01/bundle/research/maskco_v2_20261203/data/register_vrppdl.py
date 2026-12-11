"""Register the unscored VRPPDL delivery days from the local author snapshot."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDIES = ROOT / "research/paper_preparation_20261023/bottleneck_plan"
SOURCE = STUDIES / "maskco_perishable_external_20261119"
RAW = SOURCE / "source_external/vrppdl_large"
EXPOSED = STUDIES / "unified_external_20261120/new_panel/selection.json"
COMMIT = "7bbbd3e975eb77915aa255217af771e0fdb08e65"
REPO = "https://github.com/siemterbraake/vrppdl-algorithms-instances"
COUNTRIES = ("BE", "NL")
DAYS = ("MO", "TU", "WE", "TH", "FR")
CUSTOMERS = 100


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_day(name):
    path = RAW / f"{name}.txt"
    original = path.read_bytes()
    text = original.decode("utf-8-sig")
    header = text.splitlines()[0].split()
    _, requests = text.split("[Nodes/requests]", maxsplit=1)
    rows = [line.split() for line in requests.splitlines()[1:] if line.strip()]
    if header[0] != name or len(rows) != int(header[-1]):
        raise ValueError(f"Source instance identity or node count differs for {name}")
    depots = [row for row in rows if row[0] == "0" and row[4] == "-1"]
    deliveries = [row for row in rows if row[4] == "1" and row[1] == "0"
                  and int(row[8]) == 0 and int(row[9]) == 86400]
    selected = depots + deliveries[:CUSTOMERS]
    source_ids = [int(row[0]) for row in selected]
    if len(depots) != 1 or len(source_ids) != CUSTOMERS + 1 or len(set(source_ids)) != len(source_ids):
        raise ValueError(f"Source instance does not provide the registered depot and 100 distinct requests: {name}")
    coordinates = Counter(tuple(map(float, row[2:4])) for row in selected[1:])
    return source_ids, coordinates, len(deliveries), sha256(original).hexdigest()


def overlap(left, right):
    return sum((left & right).values())


def register():
    inventory = read_json(SOURCE / "freight_source_inventory.json")
    if inventory["archive_commit"] != COMMIT:
        raise ValueError("Author source pin differs from the registered snapshot")
    original_names = {PurePosixPath(path).stem for path in inventory["instance_files"]}
    prior_cases = {row["case"]: row["source_node_ids"] for row in read_json(EXPOSED)["freight"]["selected"]}
    prior_coordinates = []
    for country in COUNTRIES:
        for day in DAYS:
            name = f"{country}_{day}_1_F"
            source_ids, coordinates, _, _ = read_day(name)
            if source_ids != prior_cases[f"vrppdl_{name.lower()}_p100"]:
                raise ValueError(f"Previously exposed geometry changed for {name}")
            prior_coordinates.append(coordinates)

    cases = []
    geometries = []
    for index, role in ((2, "development"), (3, "confirmation"), (4, "confirmation")):
        for country in COUNTRIES:
            for day in DAYS:
                name = f"{country}_{day}_{index}_F"
                if name not in original_names:
                    continue
                source_ids, coordinates, eligible, digest = read_day(name)
                cases.append({
                    "case": f"vrppdl_{name.lower()}_p100",
                    "source_delivery_day": name,
                    "role": role,
                    "country": country,
                    "raw_file": (RAW / f"{name}.txt").relative_to(ROOT).as_posix(),
                    "raw_sha256": digest,
                    "eligible_requests": eligible,
                    "source_node_ids": source_ids,
                })
                geometries.append(coordinates)
    counts = Counter((case["role"], case["country"]) for case in cases)
    expected = {(role, country): count for role, count in (("development", 5), ("confirmation", 9))
                for country in COUNTRIES}
    if counts != expected:
        raise ValueError("Pinned inventory does not contain the registered 10 + 18 delivery days")
    within_new = max(overlap(left, right) for left, right in combinations(geometries, 2))
    against_exposed = max(overlap(left, right) for left in geometries for right in prior_coordinates)
    if within_new != 0 or against_exposed != 0:
        raise ValueError("Exact customer coordinates overlap within the registration or with the previously scored days")

    return {
        "status": "PROVISIONAL_INPUT_REGISTRATION",
        "source": {
            "dataset": "VRPPDL author large-instance snapshot",
            "repository": REPO,
            "commit": COMMIT,
            "original_folder": "instances/large",
            "inventory": (SOURCE / "freight_source_inventory.json").relative_to(ROOT).as_posix(),
            "licence_status": "The author repository publishes the instances and asks users to cite the article. "
                              "The repository root shows no explicit data redistribution licence.",
            "licence_reference": REPO,
        },
        "selection": "Depot ID 0 plus first 100 original request rows in source order with type=1, "
                     "depot=0, depot ready time=0 and depot due time=86400 seconds.",
        "projection": {
            "profile": "Existing VRPPDL-p100 cold-chain projection",
            "coordinates": "Depot-centred azimuthal projection in kilometres from original latitude/longitude",
            "quantity": "Original quantity divided by author 13600 capacity and multiplied by 20000 kg",
            "times": "Original service time and customer windows converted from seconds to minutes",
            "reference": (SOURCE / "freight_admission.py").relative_to(ROOT).as_posix(),
        },
        "development_count": sum(n for (role, _), n in counts.items() if role == "development"),
        "confirmation_count": sum(n for (role, _), n in counts.items() if role == "confirmation"),
        "maximum_exact_customer_coordinate_overlap": {
            "within_registered_days": within_new,
            "against_previously_scored_index_1_days": against_exposed,
        },
        "evaluation_unit": "Delivery day within country, with two countries from one freight operator. "
                           "Author location anonymization limits the interpretation of exact non-overlap.",
        "admission": "Singleton feasibility, common initializer audit and solver scoring are pending.",
        "confirmation": "Indices 3 and 4 are reserved for one confirmation after method and evaluation freeze.",
        "cases": cases,
    }


if __name__ == "__main__":
    manifest = json.dumps(register(), ensure_ascii=False, indent=2) + "\n"
    (HERE / "vrppdl_manifest.json").write_text(manifest, encoding="utf-8")
