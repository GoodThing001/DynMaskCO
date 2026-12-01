"""Freeze the P7 removal size from the completed training-only panel."""
import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent/"p7_dev01"
SIZES=(6,10,16,24)
SEEDS=(67271,67272)


def main():
    cells={}
    for i in range(6):
        if int((HERE/f"{i}.exit").read_text()) != 0:
            raise ValueError(f"Development block {i} failed")
        records=json.loads((HERE/f"dev_{i}.json").read_text())
        if len(records)!=8 or {(r["seed"],r["remove_count"]) for r in records}!={
            (seed,size) for seed in SEEDS for size in SIZES
        }:
            raise ValueError(f"Incomplete training block {i}")
        for row in records:
            if not row["final"]["independently_audited"]:
                raise ValueError("Endpoint audit missing")
            cells[row["case"],row["seed"],row["remove_count"]]=row
    cases=sorted({key[0] for key in cells})
    groups=[[case for case in cases if not case.startswith("rc")],
            [case for case in cases if case.startswith("rc")]]
    if [len(cases) for cases in groups]!=[3,3]:
        raise ValueError("Different train geometry coverage")
    scores={}
    for size in SIZES:
        diff=[]
        for group in groups:
            diff.append(mean(cells[c,seed,size]["final"]["net_benefit_U"]-
                             cells[c,seed,10]["final"]["net_benefit_U"]
                             for c in group for seed in SEEDS))
        scores[size]=dict(R=diff[0],RC=diff[1],macro=mean(diff))
    choice=max(SIZES,key=lambda n:(scores[n]["macro"],n==10,-n))
    result=dict(status="DEVELOPMENT_TUNED",remove_count=choice,objective="net_benefit_U",
                budget_s=30,cases=cases,seeds=SEEDS,minimized=False,
                contrasts_against_default_10_U=scores)
    (HERE/"tuned.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
