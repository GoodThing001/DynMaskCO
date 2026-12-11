"""Use the author-ordered first 100 customers of the registered 30 distinct mothers."""
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path.insert(0,str(V2/"round164"))
from panel import projection

data=json.loads((HERE.parent/"extended/panel.json").read_text())
rows=[]
for parent in data:
    row=projection(parent["source"],parent["mother"],parent["nodes"][:101],parent["config"],
                   dict(parent["provenance"],role="independent_100_first_opening"))
    row["case"]=parent["case"].removesuffix("500")+"100"
    rows.append(row)
(HERE/"panel.json").write_text(json.dumps(rows,allow_nan=False),encoding="utf-8")
