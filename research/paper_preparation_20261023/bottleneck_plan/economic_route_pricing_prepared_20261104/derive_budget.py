"""Read existing full-unit ledgers for cost-cap evidence only."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = ROOT / "research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/observed_unit_costs.json"
FIELDS = ("direct_model_requests", "route_requests", "cache_miss",
          "strict_actual_computation_attempts", "strict_core", "strict_closing",
          "independent", "forward_attempts")


def main():
    observations = json.loads(SOURCE.read_text(encoding="utf-8"))["observations"]
    tables = {}
    grouped = {"B": [], "ALNS": []}
    for item in observations:
        relative = item["source"].split("MASKCO-Main/", 1)[1]
        source = ROOT / relative
        if source not in tables:
            if source.suffix == ".csv":
                tables[source] = {r["id"]: r for r in csv.DictReader(source.open(encoding="utf-8-sig", newline=""))}
            else:
                records = json.loads(source.read_text(encoding="utf-8"))
                tables[source] = {}
                for r in records:
                    if r["kind"] != "cell":
                        continue
                    counts, cost = r["counts"], r["cost"]
                    tables[source][r["id"]] = {**counts,
                        "strict_core": cost["core_strict"],
                        "strict_closing": cost["post_closing_strict"],
                        "independent": cost["independent"],
                        "strict_actual_computation_attempts": None}
        grouped[item["arm"]].append(tables[source][item["id"]])
    result = {arm: {"complete_units": len(rows),
                    "observed_max": {field: max((int(r[field]) for r in rows if r.get(field) is not None and r.get(field) != ""), default=None)
                                     for field in FIELDS}}
              for arm, rows in grouped.items()}
    result["source"] = str(SOURCE.relative_to(ROOT))
    result["source_ledgers"] = [str(p.relative_to(ROOT)) for p in tables]
    (HERE / "ledger_peaks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({arm: result[arm] for arm in ("B", "ALNS")}, indent=2))


if __name__ == "__main__":
    main()
