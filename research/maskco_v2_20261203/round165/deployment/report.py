"""Verify every accepted fleet and report separately by benchmark and operational source."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"fresh"))
import verify
from report import audit_block,effect


def main():
    verify.HERE=HERE
    out=HERE/"service01"
    work=verify.matrix("service01")
    if json.loads((out/"receipt.json").read_text())["exit"]!="0" or len(list(out.glob("*.json.gz")))!=2*len(work):
        raise ValueError("Incomplete original-input timing comparison")
    records=[]
    counts=Counter()
    max_error=0.
    with ProcessPoolExecutor(max_workers=2) as workers:
        for rows,tallies,error in workers.map(audit_block,[(out,*w) for w in work]):
            records.extend(rows)
            counts.update(tallies)
            max_error=max(error,max_error)
    a=pd.DataFrame(records)
    a.to_csv(out/"endpoints.csv",index=False)
    a["panel"]=a.source.map(lambda s:"Routific" if s=="Routific" else "XLTW")
    keys=["panel","source","mother","N"]
    fields=["end_U","loss_cost","distance_cost","cold","quality_loss","vehicles"]
    compare=a[a.arm=="cached_ALNS"].set_index(keys)[fields]
    delta=compare-a[a.arm!="cached_ALNS"].set_index(keys)[fields]
    delta["loss_reduction_pct"]=100*delta.loss_cost/compare.loss_cost
    delta["gain_U"]=-delta.pop("end_U")
    delta.to_csv(out/"paired_costs.csv")
    rates=delta.loss_reduction_pct.groupby(["panel","source","N"]).mean().groupby(["panel","N"]).mean()
    reduction="，".join(label+" 的三档分别为 "+"、".join(f"{v:.2f}%" for v in rates.loc[label])
                        for label in ("Routific","XLTW"))
    methods=json.loads((HERE.parent/"fresh/methods.json").read_text())
    results=[]
    for (label,n),g in a.groupby(["panel","N"]):
        arm=methods[str(n)]["primary"]
        for measure in ("start_U","U45","U60","wall_s"):
            val=effect(g,(arm,"fixed"),("cached_ALNS","fixed"),measure)
            results.append(dict(panel=label,**val))
    b=pd.DataFrame(results)
    b.to_csv(out/"effects.csv",index=False)
    (out/"audit.json").write_text(json.dumps(dict(endpoints=len(a),counts=counts,max_error_U=max_error),indent=2))
    lines=["# 原始实例直接计时的配对结果","",
           "两法都仅在赛前准备通用函数与库。每个母例用一个新种子，从传入原始客户起计 60 秒，包含严格初解构造，区组共享同一物理核。表中差额为各规模入选 V2 减全程缓存 ALNS。主批与这里使用不同种子，配方差额在各自区组内计算。","",
           "| 数据来源 | 客数 | 净效益差 U | 95% 母例描述区间 | 胜/平/负 |","|---|---:|---:|---:|---:|"]
    for r in b[b.metric=="U60"].itertuples(index=False):
        lines.append(f"| {r.panel} | {r.N} | {r.mean:+,.2f} | [{r.lo:+,.2f}, {r.hi:+,.2f}] | {r.wins}/{r.ties}/{r.losses} |")
    lines+=["",f"{len(a)} 个端点累计独立复算 {counts['accepted']:,} 个最优接受状态、{counts['alns_walk']:,} 个 ALNS 行走状态，最大目标差 {max_error:.3g} U。","",
            f"等价损失成本等于货物名义价值减净效益。按同母例缓存 ALNS 的损失成本为分母，{reduction}。[逐母例分项](service01/paired_costs.csv)","",
            "[方案](PROTOCOL.md) · [原始轨迹](service01/) · [初解、完整墙钟与共同时间点](service01/endpoints.csv)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(b[b.metric=="U60"][["panel","N","mean","wins","ties","losses"]].to_string(index=False))


if __name__=="__main__":
    main()
