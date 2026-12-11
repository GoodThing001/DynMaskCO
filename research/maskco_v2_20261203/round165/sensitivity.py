"""Evaluate price, distance and cooling cost sensitivity for the retained 60-second fleets."""
import argparse
from itertools import product
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
EXTERNAL=("ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS")


def main(which):
    root=HERE/which/("verify01" if which=="fresh" else "field01")
    ends=pd.read_csv(root/"endpoints.csv")
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    values=[]
    cases=[]
    for n,sub in ends.groupby("N"):
        primary=methods[str(n)]["primary"]
        for price,km,cold in [(1.,1.,1.),*product((.8,1.2),repeat=3)]:
            sample=sub.assign(utility=-price*sub.quality_loss-km*sub.distance_cost-cold*sub.cold)
            per_case=sample.groupby(["source","mother","arm"]).utility.mean().unstack()
            avg=per_case.groupby("source").mean().mean()
            external=avg[list(EXTERNAL)].idxmax()
            for ref in dict.fromkeys(["v1","current_v2","economic","reuse",external]):
                deltas=per_case[primary]-per_case[ref]
                values.append(dict(N=n,primary=primary,reference=ref,best_external=external,
                                   price_factor=price,km_factor=km,cooling_factor=cold,
                                   gain_U=deltas.groupby("source").mean().mean(),
                                   wins=(deltas>.01).sum(),ties=(deltas.abs()<=.01).sum(),losses=(deltas<-.01).sum()))
                if ref==external:
                    for (source,mother),v in deltas.items():
                        cases.append(dict(N=n,source=source,mother=mother,price_factor=price,km_factor=km,
                                          cooling_factor=cold,external=ref,gain_U=v))
    pd.DataFrame(values).to_csv(root/"fixed_fleet_sensitivity.csv",index=False)
    pd.DataFrame(cases).to_csv(root/"fixed_fleet_sensitivity_by_mother.csv",index=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("panel",choices=("fresh","field"))
    main(parser.parse_args().panel)
