"""Validate and summarize the P6 reoptimization pilot."""
import csv
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent/"p6_pilot01"
SCENARIOS=("base","quality_085","value_double")
ARMS=("ORDER_SPLIT","ORDER_SPLIT_D")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def main():
    blocks=read(HERE/"p6_pilot.json")
    totals=[]
    for i,block in enumerate(blocks):
        if int((HERE/f"{i}.exit").read_text())!=0:
            raise ValueError(f"Scenario block {i} failed")
        for scenario in SCENARIOS:
            rows=[read(HERE/f"{i}_{scenario}_{arm}.json") for arm in ARMS]
            if rows[0]["initial_routes"]!=rows[1]["initial_routes"]:
                raise ValueError("Nonpaired scenario endpoints")
            for row,arm in zip(rows,ARMS):
                if (row["case"],row["scenario"],row["method"],row["seed"])!=(
                    block["case"],scenario,arm,67361
                ) or row["core"]!=[block["core"]] or row["selected_s"]>60 or not row["endpoint"]["independently_audited"]:
                    raise ValueError("Scenario endpoint differs from registration")
        totals.extend(read(HERE/f"{i}_repriced.json"))
    with (HERE/"reoptimization.csv").open("w",newline="",encoding="utf8") as stream:
        writer=csv.DictWriter(stream,totals[0].keys())
        writer.writeheader()
        writer.writerows(totals)
    print(f"18 audited endpoints, {len(totals)} same-scenario comparisons")


if __name__=="__main__":
    main()
