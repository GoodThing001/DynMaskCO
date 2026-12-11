"""Freeze the prospective matrix using the completed open-development selections."""
from datetime import datetime, timezone
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent


def read(relative):
    return json.loads((STUDY / relative).read_text(encoding="utf-8"))


def main():
    hundred = read("hundred/main01/summary.json")
    combo = read("combined/main01/selection.json")
    alternatives = {r["N"]:r["selected"] for r in combo}
    if set(alternatives) != {500,1000} or not hundred["audit"]:
        raise ValueError("Missing a development decision")
    if read("policy/learn01/result.json")["passed"]:
        raise ValueError("The policy passed and must be included in this matrix")
    refs = ["v1","current_v2","ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS"]
    methods = {}
    locked = datetime.now(timezone.utc).isoformat()
    for n in (100,500,1000):
        primary = (hundred["selection"] if n == 100 else alternatives[n]) or "reuse"
        arms = ["economic","reuse",primary] if n == 100 else ["economic","reuse","mixed18","reuse_mixed18","reuse_spatial18"]
        methods[str(n)] = dict(primary=primary, anytime=primary if n!=100 else "reuse",locked_utc=locked,
                               fixed=list(dict.fromkeys([*arms,"nearest_start","heatmap_start",*refs])))
    with (HERE / "methods.json").open("x",encoding="utf-8") as out:
        json.dump(methods,out,indent=2)
    print(locked, methods, flush=True)


if __name__ == "__main__":
    main()
