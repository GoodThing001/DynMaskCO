"""Directional win tests on independent mothers or operational depot regions."""
from math import comb
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
EXTERNAL=("ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS")


def sign_probability(wins,n):
    return sum(comb(n,k) for k in range(wins,n+1))/2**n


def main():
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    regions={i["mother"]:i["region"] for i in json.loads((HERE/"field/admission.json").read_text())["cases"]
             if i.get("status")=="admitted"}
    details,tests=[],[]
    for source,batch in (("fresh","verify01"),("field","field01")):
        data=pd.read_csv(HERE/source/batch/"endpoints.csv")
        for n,sample in data.groupby("N"):
            primary=methods[str(n)]["primary"]
            units=sample.groupby(["mother","arm"]).end_U.mean().unstack()
            if source=="field":
                units=units.groupby(units.index.map(regions)).mean()
            ps=[]
            for arm in EXTERNAL:
                diff=units[primary]-units[arm]
                wins=int((diff>.01).sum())
                non_ties=int((diff.abs()>.01).sum())
                p=sign_probability(wins,non_ties)
                details.append(dict(source=source,N=n,reference=arm,paired_units=len(diff),wins=wins,
                                    ties=len(diff)-non_ties,losses=non_ties-wins,one_sided_p=p))
                ps.append(p)
            tests.append(dict(source=source,N=n,units=len(units),intersection_union_p=max(ps)))
    a=pd.DataFrame(tests).sort_values("intersection_union_p")
    a["holm_p"]=(a.intersection_union_p*list(range(len(a),0,-1))).cummax().clip(upper=1.)
    a.sort_values(["source","N"]).to_csv(HERE/"external_sign_tests.csv",index=False)
    pd.DataFrame(details).to_csv(HERE/"external_sign_by_method.csv",index=False)


if __name__=="__main__":
    main()
