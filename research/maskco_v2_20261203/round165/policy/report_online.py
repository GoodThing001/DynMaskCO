"""Apply the registered fixed-time, held-out-mother policy decision."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "fresh"))
from report import audit_block, effect


def main():
    folder = HERE / "learn01"
    rows = [r for r in json.loads((HERE.parents[1] / "external_scale01/panel.json").read_text()) if r["N"] == 500]
    arms = ("economic", "random_route18", "matched_first", "economic_policy")
    seeds = (73971, 73972)
    if json.loads((folder / "receipt.json").read_text())["exit"] != "0" or len(list(folder.glob("*.json.gz"))) != 64:
        raise ValueError("Missing online policy endpoints")
    endpoints, counts, err = [], Counter(), 0.
    with ProcessPoolExecutor(max_workers=4) as pool:
        for lines, cnt, error in pool.map(audit_block, ((folder,r,s,[(arm,"fixed") for arm in arms]) for r in rows for s in seeds)):
            endpoints.extend(lines)
            counts.update(cnt)
            err = max(err, error)
    a = pd.DataFrame(endpoints)
    a.to_csv(folder / "endpoints.csv",index=False)
    effects, passed = [], True
    for control in arms[:-1]:
        for metric in ("U45","U60"):
            rec = effect(a, ("economic_policy","fixed"), (control,"fixed"), metric)
            effects.append(rec)
            if metric == "U60":
                passed &= rec["GH"] > 0 and rec["XLTW"] > 0 and rec["wins"] >= 5
    pd.DataFrame(effects).to_csv(folder / "effects.csv",index=False)
    result = dict(passed=passed, counts=counts, max_error_U=err,
                  means=a.groupby("arm")[["U45","U60","restarts","selection_s","selection_calls"]].mean().to_dict(orient="index"))
    (folder / "result.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print(passed, [(r["right"],r["mean"],r["GH"],r["XLTW"],r["wins"]) for r in effects if r["metric"]=="U60"])


if __name__ == "__main__":
    main()
