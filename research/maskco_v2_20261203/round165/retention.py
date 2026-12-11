"""Partition terminal differences on recorded traces at equal post-construction search time."""
import argparse
from bisect import bisect_right
import gzip
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent


def utility(history,t):
    times=[r["elapsed_s"] for r in history]
    return history[bisect_right(times,t+1e-8)-1]["U"]


def main(which):
    if which=="open":
        out=HERE/"lookahead/horizon01"
    else:
        out=HERE/which/("verify01" if which=="fresh" else "field01")
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    a=pd.read_csv(out/"endpoints.csv")
    a=a[a.N>=500]
    records=[]
    for (n,case,seed),group in a.groupby(["N","case","seed"]):
        primary="distance" if which=="open" else methods[str(n)]["primary"]
        variants=("analytic","verify8") if which=="open" else ("nearest_start","heatmap_start")
        def read(arm):
            suffix="" if which=="open" else "_fixed"
            with gzip.open(out/f"{case}_{seed}_{arm}{suffix}.json.gz","rt") as f:
                return json.load(f)["history"]
        baseline=read(primary)
        for arm in variants:
            new=read(arm)
            s1,s0=new[0]["elapsed_s"],baseline[0]["elapsed_s"]
            window=60.-max(s1,s0)
            # For each pair the later construction has exactly its original 60s incumbent here.
            aligned=utility(new,min(60.,s1+window))-utility(baseline,min(60.,s0+window))
            full=new[-1]["U"]-baseline[-1]["U"]
            records.append(dict(N=n,case=case,mother=group.mother.iloc[0],source=group.source.iloc[0],
                                seed=seed,candidate=arm,reference=primary,initial_U=new[0]["U"]-baseline[0]["U"],
                                extra_construction_s=s1-s0,equal_search_s=window,matched_search_delta_U=aligned,
                                unequal_tail_delta_U=full-aligned,fixed60_delta_U=full))
    data=pd.DataFrame(records)
    data.to_csv(out/"construction_retention.csv",index=False)
    fields=["initial_U","extra_construction_s","equal_search_s","matched_search_delta_U","unequal_tail_delta_U","fixed60_delta_U"]
    stats=data.groupby(["N","candidate","source","mother"])[fields].mean().groupby(["N","candidate","source"]).mean().groupby(["N","candidate"]).mean()
    stats.to_csv(out/"construction_retention_summary.csv")
    print(stats.round(2).to_string())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("open","fresh","field"))
    main(p.parse_args().panel)
