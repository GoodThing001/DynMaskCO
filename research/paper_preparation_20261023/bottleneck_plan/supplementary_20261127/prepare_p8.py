"""Select the registered paired anchors from audited endpoints."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
METHODS = ("ORDER_SPLIT", "ORDER_SPLIT_D")
SEED = 65001


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(outdir):
    records = {}
    for path in sorted(outdir.glob("*_ORDER_SPLIT.json")):
        first = read(path)
        if first["seed"] != SEED:
            continue
        second = read(path.with_name(path.name.replace("_ORDER_SPLIT.", "_ORDER_SPLIT_D.")))
        if (first["case"], first["seed"], first["initial_routes"]) != (
            second["case"], second["seed"], second["initial_routes"]
        ):
            raise ValueError(path)
        if any(row["status"] != "AUDITED" or not row["endpoint"]["independently_audited"]
               for row in (first, second)):
            raise ValueError(path)
        case = first["case"]
        if case in records:
            raise ValueError(f"Repeated case {case}")
        records[case] = [
            dict(anchor="initial", U=first["initial_U"], routes=first["initial_routes"]),
            *(dict(anchor=row["method"], U=row["U"], routes=row["routes"]) for row in (first, second)),
        ]
    return records


def main():
    unified = BASE / "unified_external_20261120"
    prospective = collect(unified / "results/prospective01/out")
    retail = collect(BASE / "final_paper_experiments/P2_retail_analysis/results/out")
    meta = read(unified / "new_panel/metadata.json")["cases"]
    groups = {
        "VRPPDL": {c: r for c, r in prospective.items() if meta[c]["dataset"] == "VRPPDL-p100"},
        "XTW": {c: r for c, r in prospective.items() if c.startswith("xtw_")},
        "RWVRP": retail,
    }
    if [len(cases) for cases in groups.values()] != [10, 8, 8]:
        raise ValueError({key: list(value) for key, value in groups.items()})
    ext = next(p for p in HERE.parents if (p / "CC_Compare/configs/methods.json").is_file())
    catalogue = ext / "C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json"
    weights = {r["id"]: r for r in read(catalogue)["checkpoints"] if r["id"] in ("f0_r0", "f0_r1", "f0_r2")}
    with (HERE / "p8_fixed_state.json").open("x", encoding="utf8") as output:
        json.dump(dict(seed=SEED, groups=groups, weights=weights), output)
    print({key: len(value) for key, value in groups.items()})


if __name__ == "__main__":
    main()
