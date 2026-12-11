"""Freeze 500-customer full-search arms from the registered construction results."""
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent


if __name__=="__main__":
    selected=json.loads((HERE/"budget01/decision.json").read_text())["selected"]
    first=json.loads((HERE/"construct01/decision.json").read_text())["selected"]
    arms=["distance","analytic","verify8"]
    if selected:
        arms.extend(["nominate_random","nominate_ties",*["nominate_"+s for s in selected]])
    arms.extend(["direct_"+s for s in first])
    weights={}
    for arm in arms:
        if arm.startswith(("nominate_","direct_")) and arm.split("_")[-1] in ("economic","heat"):
            filedir=HERE/("budget01" if arm.startswith("nominate") else "models")
            k=arm.split("_")[-1]
            weights[arm]={}
            for f in filedir.glob("*_"+k+".npz"):
                with np.load(f) as data:
                    weights[arm][f.stem.removesuffix("_"+k)]={key:v.tolist() for key,v in data.items()}
    with (HERE/"online_methods.json").open("x") as f:
        json.dump(dict(arms=arms,weights=weights),f,separators=(",",":"))
    print(arms)
