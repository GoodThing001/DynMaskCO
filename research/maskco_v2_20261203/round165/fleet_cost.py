"""Measure the available fleet constraint and break-even charge per dispatched vehicle."""
import gzip
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
EXTERNAL=("ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS")


def describe(ends,lock,source_fleet):
    rows=[]
    by_source=ends.assign(panel=ends.source.map(lambda s:"Routific" if s=="Routific" else "XLTW"))
    for (panel,n),group in by_source.groupby(["panel","N"]):
        primary=lock[str(n)]["primary"]
        for ref in EXTERNAL:
            if ref not in set(group.arm):
                continue
            means=group.groupby(["source","mother","arm"])[["end_U","vehicles"]].mean()
            per_mother=means.xs(primary,level="arm")-means.xs(ref,level="arm")
            d=per_mother.groupby("source").mean().mean()
            v2=group[group.arm==primary]
            over=None
            if panel=="Routific":
                over=int((v2.vehicles>v2.mother.map(source_fleet)).sum())
            threshold=None
            if d.vehicles>0 and d.end_U>=0:
                threshold=d.end_U/d.vehicles
            rows.append(dict(panel=panel,N=n,reference=ref,gain_U=d.end_U,extra_vehicles=d.vehicles,
                             break_even_U_per_vehicle=threshold,
                             primary_already_lower_at_zero=d.end_U<0,exceeds_source_fleet=over,
                             primary_runs=len(v2)))
    return rows


def main():
    stock={}
    for f in (HERE/"data_scope/original").glob("*.gz"):
        with gzip.open(f,"rt") as stream:
            raw=json.load(stream)
        stock[raw["name"]]=len(raw["vehicles"])
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    summary=[]
    for source,batch,design in (("deployment","service01","direct"),("fresh","verify01","main"),("field","field01","main")):
        path=HERE/source/batch/"endpoints.csv"
        if path.exists():
            rows=describe(pd.read_csv(path),methods,stock)
            summary.extend(dict(design=design,**r) for r in rows)
    out=pd.DataFrame(summary)
    out.to_csv(HERE/"fleet_cost_thresholds.csv",index=False)
    lines=["# 派车成本与可用车数","",
           "给每次出车增加相同费用 f，固定车队的平均差额变为原平均净效益差减去 f 乘以平均车辆数差。表中给出当前车队相对全程缓存 ALNS 的盈亏平衡费用。若本轮方法已领先且平均用车数更少或相同，任意非负的出车费均能保留这两组已得车队的平均次序。加入这项费用后重新优化可能产生不同车队。","",
           "| 面板 | 客数 | 计时批次 | 原平均收益差 U | 平均多派车辆 | 盈亏平衡费用 U/辆 | 超原公布车数的 V2 运行 |",
           "|---|---:|---|---:|---:|---:|---:|"]
    for r in out[out.reference=="cached_ALNS"].itertuples(index=False):
        bound=(f"{r.break_even_U_per_vehicle:,.2f}" if pd.notna(r.break_even_U_per_vehicle)
               else "零费用时已低于对照" if r.primary_already_lower_at_zero else "任意非负费用")
        excess=f"{int(r.exceeds_source_fleet)}/{r.primary_runs}" if pd.notna(r.exceeds_source_fleet) else "无运营车数"
        design="无实例预求解" if r.design=="direct" else "两种子主批"
        lines.append(f"| {r.panel} | {r.N} | {design} | {r.gain_U:+,.2f} | {r.extra_vehicles:+.2f} | {bound} | {excess} |")
    lines+=["","原始 Routific 公布 pb-0068、0095、0215、0223 分别有 14、10、17、12 辆可用车。这里按实际终点核对各自车数。原冷链目标将车辆总数上限设为客户数，冻结的费用模型含距离和制冷；真实出车固定费与司机工资仍需运营数据校准。","",
            "[逐外部方法完整数据](fleet_cost_thresholds.csv) · [运营数据来源与准入](field/PROTOCOL.md)"]
    (HERE/"派车成本.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(out[(out.panel=="Routific")&(out.reference=="cached_ALNS")].to_string(index=False))


if __name__=="__main__":
    main()
