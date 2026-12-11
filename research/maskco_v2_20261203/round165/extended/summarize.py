"""Independently replay the 30-mother primary comparison and its negative control."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import pandas as pd
from scipy.stats import binomtest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"fresh"))
import verify
from report import audit_block, effect


def main():
    batch = "extended01"
    verify.HERE = HERE
    folder = HERE/batch
    work = verify.matrix(batch)
    if (len(work)!=60 or len(list(folder.glob("*.json.gz")))!=300
            or json.loads((folder/"receipt.json").read_text())["exit"]!="0"):
        raise ValueError("The registered 30-mother study is incomplete")
    records, counts, err = [], Counter(), 0.
    with ProcessPoolExecutor(max_workers=2) as workers:
        for rows,tallies,error in workers.map(audit_block,[(folder,*one) for one in work]):
            records.extend(rows)
            counts.update(tallies)
            err = max(err,error)
    a = pd.DataFrame(records)
    a.to_csv(folder/"endpoints.csv",index=False)
    primary, external = "reuse_spatial18","cached_ALNS"
    contrasts = [(primary,external),(primary,"economic"),("heatmap_start",primary),
                 ("permuted_heat",primary),("heatmap_start","permuted_heat")]
    effects = pd.DataFrame([effect(a,(l,"fixed"),(r,"fixed"),m) for l,r in contrasts
                            for m in ("start_U","U45","U60","start_s","wall_s")])
    effects.to_csv(folder/"effects.csv",index=False)
    measures = ["end_U","loss_cost","quality_loss","distance_cost","cold","vehicles"]
    maternal = a.groupby(["source","mother","arm"])[measures].mean()
    paired = maternal.xs(external,level="arm")-maternal.xs(primary,level="arm")
    paired["gain_U"] = -paired.pop("end_U")
    paired["cost_reduction_pct"] = 100*paired.loss_cost/maternal.xs(external,level="arm").loss_cost
    paired.to_csv(folder/"primary_by_mother.csv")
    delta = paired.gain_U
    wins,non_ties = int((delta>.01).sum()),int((delta.abs()>.01).sum())
    test = binomtest(wins,non_ties,p=.5,alternative="greater") if non_ties else None
    p = test.pvalue if test else 1.
    low = test.proportion_ci(confidence_level=.95).low if test else 0.
    audit = dict(endpoints=len(a),counts=counts,max_error_U=err,wins=wins,non_ties=non_ties,
                 exact_one_sided_p=p,lower_95_pct_win_probability=low)
    (folder/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf-8")
    def stats(left,right):
        r=effects[(effects.left==left+"/fixed")&(effects.right==right+"/fixed")].set_index("metric")
        return r.loc["start_U","mean"],r.loc["U45","mean"],r.loc["U60"]
    _,_,main_effect=stats(primary,external)
    strata="、".join(f"{s} {v:+,.2f} U" for s,v in delta.groupby("source").mean().items())
    losses="、".join(f"{m}（{v:+,.2f} U）" for (_,m),v in delta[delta<-.01].sort_values().items()) or "无"
    worst_id=delta.idxmin()
    worst=paired.loc[worst_id]
    lines=["# 三十个新 XLTW 母例的 500 客主检验","",
           f"同种子、同物理核、从原始输入计时 60 秒，本轮 V2 相对缓存 ALNS 平均 {main_effect['mean']:+,.2f} U"
           f"（母例分层重采样 95% 描述区间 [{main_effect.lo:+,.2f}, {main_effect.hi:+,.2f}] U），"
           f"30 个母例中 {wins} 胜、{30-non_ties} 平、{non_ties-wins} 负。预登记单侧精确符号检验 p={p:.4g}，"
           f"非平局胜率的单侧 95% 置信下限为 {low:.1%}。", "",
           f"分层平均增益为{strata}。母例中位差 {delta.median():+,.2f} U，等价损失成本平均降低 {paired.cost_reduction_pct.mean():.2f}%。"
           f"负差母例为{losses}。","",
           "| 左侧减右侧 | 初解 ΔU | 45 秒 ΔU | 60 秒 ΔU [95% 描述区间] | 母例胜/平/负 |",
           "|---|---:|---:|---:|---:|"]
    names={primary:"本轮 V2",external:"缓存 ALNS","economic":"改动前经济配方",
           "heatmap_start":"真实热图开局","permuted_heat":"打乱热图开局"}
    for left,right in contrasts:
        initial,mid,s=stats(left,right)
        lines.append(f"| {names[left]} − {names[right]} | {initial:+,.2f} | {mid:+,.2f} | "
                     f"{s['mean']:+,.2f} [{s.lo:+,.2f}, {s.hi:+,.2f}] | {int(s.wins)}/{int(s.ties)}/{int(s.losses)} |")
    lines+=["",f"相对缓存 ALNS 的差额最小母例为 {worst_id[1]}（{worst.gain_U:+,.2f} U）。"
            f"其品质折损、里程和制冷的节省分别为 {worst.quality_loss:+,.2f}、{worst.distance_cost:+,.2f}、{worst.cold:+,.2f} U，"
            f"本轮 V2 对该对照的平均车辆数差为 {-worst.vehicles:+.1f} 辆。"]
    admission=json.loads((HERE/"admission.json").read_text())
    checks=[r["maximum_overlap"] for r in admission["decisions"] if r["status"]=="admitted"]
    lines+=["",f"各层十个原始母例均按作者顺序保留前 500 客，准入案例与历史几何及此前入组案例的最大坐标重合率为 {max(checks):.2%}。"
            f"每臂须从原始实例完成硬约束下的配送。五臂、两种子合计 {len(a)} 个端点，独立复算 "
            f"{counts['accepted']:,} 个接受状态与 {counts['alns_walk']:,} 个 ALNS 行走状态，最大误差 {err:.3g} U。"
            "三层均来自同一公开基准的冷链投影，不能用于估计真实运营区域之间的差异。",
            "","[预登记](PROTOCOL.md) · [母例准入](admission.json) · [逐母例差额](extended01/primary_by_mother.csv) · "
            "[五臂数据](extended01/endpoints.csv) · [严格复算](extended01/audit.json)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(lines[2],flush=True)


if __name__=="__main__":
    main()
