"""Tune the exact-objective ALNS removal size on six frozen training cases."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ROOT = PROJECT / "_maskco_cross_dataset_20261119"
SIZES = (6,10,16,24)
SEEDS = (67271,67272)


def main(index):
    sys.path.insert(0,str(ROOT))
    import compare

    access,core,_,_ = compare.setup("ALNS")
    import profit_search
    import timed_search

    training = core.fold_definition(0)["train"]
    groups = [sorted(c for c in training if c.startswith(prefix) and not
                     (prefix=="r" and c.startswith("rc"))) for prefix in ("r","rc")]
    selected = [c[i] for c in groups for i in (0,len(c)//2,len(c)-1)]
    case = selected[index]
    goals = frozenset(["initialize","search"])
    scope = access.Scope("p7-tune-fold0",frozenset([(0,"train",case)]),goals)
    original = profit_search.alns_search
    rows = []
    for seed in SEEDS:
        rotation = (index+seed) % len(SIZES)
        for size in SIZES[rotation:] + SIZES[:rotation]:
            def varied(task, **kwargs):
                return original(task, remove_count=size, **kwargs)
            with access.restricted_scope(scope), patch.object(profit_search,"alns_search",varied):
                task = core.ProfitTask(case,fold=0,role="train")
                result = timed_search.classical_search(task,"alns",seconds=30,iterations=1000000,seed=seed)
            if result["failure"] or not result["selected_incumbent_in_budget"]:
                raise ValueError(str(result["failure"]))
            row = dict(case=case,seed=seed,remove_count=size,seconds=30,
                       final=result["final"],initial=result["history"][0]["score"],iterations=result["iterations"])
            rows.append(row)
            print(json.dumps(row,allow_nan=False),flush=True)
    with (HERE/f"dev_{index}.json").open("x",encoding="utf8") as stream:
        json.dump(rows,stream,allow_nan=False)


if __name__ == "__main__":
    main(int(sys.argv[1]))
