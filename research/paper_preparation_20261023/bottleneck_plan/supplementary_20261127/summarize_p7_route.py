"""Record whether the added ALNS route operator passes the development gate."""
import json
from pathlib import Path
from statistics import mean

HERE=Path(__file__).resolve().parent/"p7_route_dev02"


def main():
    differences={"R":[],"RC":[]}
    for index in range(6):
        if int((HERE/f"{index}.exit").read_text())!=0:
            raise ValueError(f"Unfinished P7 block {index}")
        cells=json.loads((HERE/f"route_dev_{index}.json").read_text())
        index_by_key={(row["seed"],row["arm"]):row for row in cells}
        if set(index_by_key)!={(seed,arm) for seed in (67281,67282) for arm in ("route","default")}:
            raise ValueError("Wrong P7 paired matrix")
        for seed in (67281,67282):
            a,b=(index_by_key[seed,arm] for arm in ("route","default"))
            if a["case"]!=b["case"] or a["initial_routes"]!=b["initial_routes"] or not (
                a["independently_audited"] and b["independently_audited"]
            ):
                raise ValueError("P7 pair or route audit mismatch")
            group="RC" if a["case"].startswith("rc") else "R"
            differences[group].append(a["U"]-b["U"])
    geometry_means={k:mean(v) for k,v in differences.items()}
    macro=mean(geometry_means.values())
    passed=macro>0 and min(geometry_means.values())>=0
    result=dict(status="PASS_DEVELOPMENT" if passed else "STOP_ROUTE_OPERATOR",paired_blocks=12,
                macro_U=macro,geometry_means_U=geometry_means,wins=sum(d>0 for v in differences.values() for d in v))
    (HERE/"decision.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
