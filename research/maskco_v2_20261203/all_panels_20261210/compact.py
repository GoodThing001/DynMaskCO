"""Collect all scored endpoints and time markers while preserving original server receipts."""
import gzip
import json
from pathlib import Path
import sys


def main(folder):
    entries=[]
    for path in sorted(folder.glob("*.json.gz")):
        if path.name=="compact.json.gz":
            continue
        with gzip.open(path,"rt",encoding="utf-8") as f:
            r=json.load(f)
        h=r["history"]
        selected={0,len(h)-1} if h else set()
        for t in (5,15,30,45,60):
            i=next((k for k in range(len(h)-1,-1,-1) if h[k]["elapsed_s"]<=t),None)
            if i is not None:
                selected.add(i)
        r={k:r.get(k) for k in ("case","group","N","family","arm","seed","cpu","budget_s","wall_s","status",
                               "terminal_U","terminal_score","route_metrics","final_origin","solver_candidates")}
        r["history"]=[{k:h[i].get(k) for k in ("U","elapsed_s","origin")} for i in sorted(selected)]
        r["receipt"]=path.name
        entries.append(r)
    content=dict(endpoints=entries,state=json.loads((folder/"receipt.json").read_text()))
    with gzip.open(folder/"compact.json.gz","wt",encoding="utf-8") as f:
        json.dump(content,f,allow_nan=False)
    print(json.dumps(content["state"]))


if __name__=="__main__":
    main(Path(sys.argv[1]))
