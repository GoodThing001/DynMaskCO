"""Technical repeatability of unchanged 60-second distance controls."""
import json
from pathlib import Path
from statistics import mean,median
from assess import describe,read

HERE=Path(__file__).resolve().parent
def load(phase):
    root=HERE/"results"/phase
    if read(root/"independent_audit.json")["endpoints"]!=312:raise ValueError("Incomplete development comparison")
    pairs={}
    for f in (root/"out").glob("*.json"):
        r=read(f)
        for m in ("DIST","DIST_SLOT"):
            pairs[r["case"],r["seed"],m]=r["arms"][m]
    return pairs
if __name__=="__main__":
    first,second=load("dev01"),load("dev02")
    meta=read(HERE.parent/"maskco_cross_dataset_20261119/matrix.json")["cases"]
    output={}
    for d in sorted({c["dataset"] for c in meta.values()}):
        output[d]={}
        for m in ("DIST","DIST_SLOT"):
            delta={(c,s):second[c,s,m]["U"]-r["U"] for (c,s,k),r in first.items() if k==m and meta[c]["dataset"]==d}
            record=describe(delta,meta)
            record["mean_absolute_block_change"]=mean(abs(v) for v in delta.values())
            record["median_absolute_block_change"]=median(abs(v) for v in delta.values())
            record["changed_blocks"]=sum(abs(v)>1e-6 for v in delta.values())
            record["blocks"]=len(delta)
            output[d][m]=record
        print(d,[(m,round(r["mean"],2),round(r["mean_absolute_block_change"],2),r["changed_blocks"]) for m,r in output[d].items()])
    (HERE/"repeatability.json").write_text(json.dumps(output,indent=2),encoding="utf8")
