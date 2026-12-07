"""Use the preselected archived ALNS solution for each development geometry."""
import gzip
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
data=json.loads((HERE/"development.json").read_text(encoding="utf8"))
source=HERE.parents[1]/"autonomous_timewindow_throughput_20261117/B/recovered/outputs/cells"
plan=json.loads((source.parents[2]/"plan.json").read_text(encoding="utf8"))
identities={cell["id"]:cell for cell in plan["cells"]}
rows={}
for case,entry in data["derived_instances"].items():
    number=int(case.split("_")[1][1:])
    path=source/f"TP_B_XTW-n{number}_22700_ALNS"/"terminal.json.gz"
    with gzip.open(path,"rt",encoding="utf8") as stream:
        result=json.load(stream)
    if (result["task"]["geometry_sha256"]!=entry["geometry_sha256"] or
        result["task"]["case"]!=case or result["anytime"]["60"]["status"]!="VALID" or
        not result["final"]["independently_audited"] or result["failure"]):
        raise ValueError("Archived reference differs from the development geometry")
    cell=identities[path.parent.name]
    rows[case]=dict(routes=result["routes"],score=result["final"]["net_benefit_U"],
                    source=str(path.relative_to(source)),block_seed=cell["block_seed"],search_seed=cell["search_seed"])
(HERE/"references.json").write_text(json.dumps(rows,indent=2),encoding="utf8")
print("Matched",len(rows),"audited reference solutions")
