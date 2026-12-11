"""Rebuild each portfolio endpoint from the feasible stage trajectories."""
import argparse
import gzip
import json
from pathlib import Path
import sys
import pandas as pd

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path[:0]=list(map(str,(V2/"round153",V2/"round142",V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")))
from native_size import ProjectionTask


def audit(folder,panel):
    rows=[]
    error=0.
    states=0
    for row in panel:
        task=ProjectionTask(row)
        for path in sorted(folder.glob(row["case"]+"_*.json.gz")):
            with gzip.open(path,"rt") as stream:
                run=json.load(stream)
            stages=run["phases"]
            expected=["economic","nearest"] + ([] if run["arm"]=="dual" else [run["arm"]])
            if [p["kind"] for p in stages]!=expected:
                raise ValueError("Unexpected phase schedule")
            whole=[]
            last=0.
            for stage in stages:
                prev=-float("inf")
                for event in stage["history"]:
                    score=task.evaluate(event["routes"],audit=True)["net_benefit_U"]
                    err=abs(score-event["U"])
                    error=max(error,err)
                    if err>1e-6 or score<=prev or not last<=event["elapsed_s"]<=stage["cap"]:
                        raise ValueError(f"Invalid stage in {path.name}")
                    states+=1
                    last,prev=event["elapsed_s"],score
                    if not whole or event["U"]>whole[-1]["U"]+1e-7:
                        whole.append(event)
            if whole!=run["history"] or whole[-1]["U"]!=run["terminal_U"] or run["cap_s"]!=60:
                raise ValueError("Reported best differs from the timed stage union")
            final=stages[-1]
            costs=final.get("construct_stats",{})
            edge=final["history"][-1]["U"]
            first_two=max(s["history"][-1]["U"] for s in stages[:2])
            rows.append(dict(case=row["case"],mother=row["mother"],source=row["source"],seed=run["seed"],arm=run["arm"],
                             core=run["core"][0],U45=next(e["U"] for e in reversed(whole) if e["elapsed_s"]<=45),
                             U60=whole[-1]["U"],wall_s=run["wall_s"],third_open_U=final["history"][0]["U"] if len(stages)==3 else None,
                             third_unique_gain=max(0,edge-first_two) if len(stages)==3 else None,
                             third_heat_calls=costs.get("heatmap_calls"),third_prices=costs.get("candidates")))
    a=pd.DataFrame(rows)
    for _,g in a.groupby(["case","seed"]):
        if len(g)!=4 or g.arm.nunique()!=4 or g.core.nunique()!=1:
            raise ValueError("Incomplete same-core comparison")
        x=g[g.arm!="dual"]
        if x.third_prices.nunique()!=1 or min(x[x.arm!="economic3"].third_heat_calls)<=0:
            raise ValueError("Unequal strict construction budget or missing real inference")
    return a,dict(endpoints=len(a),phase_states=states,maximum_error_U=error)


def main(batch):
    folder=HERE/batch
    manifest="confirmation_panel.json" if batch=="portfolioconfirm01" else "panel.json"
    panel=json.loads((HERE/manifest).read_text())
    if json.loads((folder/"receipt.json").read_text())["exit"]!="0" or len(list(folder.glob("*.json.gz")))!=8*len(panel):
        raise ValueError("Missing portfolio results")
    frame,totals=audit(folder,panel)
    frame.to_csv(folder/"endpoints.csv",index=False)
    means=frame.groupby(["source","mother","arm"]).U60.mean().unstack()
    details,summary=[],[]
    for left,right in (("heat3","dual"),("heat3","economic3"),("heat3","permuted3"),("economic3","dual"),("permuted3","dual")):
        diff=means[left]-means[right]
        for (s,m),u in diff.items():
            details.append(dict(left=left,right=right,source=s,mother=m,gain_U=u))
        for s,vals in diff.groupby(level=0):
            summary.append(dict(left=left,right=right,source=s,gain_U=vals.mean(),wins=int((vals>.01).sum()),
                                ties=int((vals.abs()<=.01).sum()),losses=int((vals<-.01).sum())))
    b=pd.DataFrame(summary)
    b.to_csv(folder/"effects.csv",index=False)
    pd.DataFrame(details).to_csv(folder/"paired_mothers.csv",index=False)
    if batch=="portfolio02":
        compare=b[b.left=="heat3"].set_index(["right","source"])
        gate=all(compare.loc[(r,s),"gain_U"]>0 for r in ("economic3","permuted3") for s in ("GH","XLTW"))
        gate&=all(sum(compare.loc[(r,s),"wins"] for s in ("GH","XLTW"))>=5 for r in ("economic3","permuted3"))
        gate&=all(compare.loc[(r,"Solomon"),"gain_U"]>0 for r in ("dual","economic3","permuted3"))
        totals["development_gate"]=bool(gate)
    (folder/"audit.json").write_text(json.dumps(totals,indent=2),encoding="utf-8")
    names=dict(dual="原双开局",economic3="无热图三开局",heat3="真实热图三开局",permuted3="打乱热图三开局")
    lines=["# 百客第三次开局的热图贡献","",
           "| 左侧减右侧 | 来源 | 60 秒 ΔU | 母例或情景胜/平/负 |","|---|---|---:|---:|"]
    for x in b.itertuples(index=False):
        lines.append(f"| {names[x.left]} − {names[x.right]} | {x.source} | {x.gain_U:+,.2f} | {x.wins}/{x.ties}/{x.losses} |")
    lines+=["",f"每个母例或时窗情景各用两颗种子、同核独立构造，共 {len(frame)} 个 60 秒端点。"
           f"独立复算全部 {totals['phase_states']:,} 个分段接受车队并重建全局最优轨迹，最大净效益差为 {totals['maximum_error_U']:.3g} U。"]
    if batch=="portfolio02":
        lines+=["","九个 Solomon 聚类型时窗情景来自两组高度重叠的坐标，整组作为一个地理家族解释。"
                +("真实热图第三开局达到开发复验条件。" if totals["development_gate"] else "真实热图第三开局未达到预登记的跨来源复验条件。")]
    lines+=["",f"[方案](PROTOCOL.md) · [母例级差额]({batch}/paired_mothers.csv) · [分段与完整端点]({batch}/endpoints.csv)"]
    filename="CONFIRMATION.md" if batch=="portfolioconfirm01" else "RESULTS.md"
    (HERE/filename).write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(totals)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("batch",choices=("portfolio02","portfolioconfirm01"))
    main(cli.parse_args().batch)
