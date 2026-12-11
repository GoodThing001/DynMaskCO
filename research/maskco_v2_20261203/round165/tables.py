"""Write the paired three-scale results for the two independent, prespecified panels."""
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
EXTERNAL=["ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS"]
NAMES={"reuse":"严格计价复用","mixed18":"原内核混合十八客","reuse_mixed18":"复用＋混合十八客",
       "reuse_spatial18":"复用＋空间十八客","cached_ALNS":"缓存 ALNS","economic":"改动前经济配方",
       "ALNS+":"增强 ALNS","NDS-Econ":"NDS-Econ","PyVRP-HGS":"PyVRP-HGS"}
SOURCES={"fresh":"XLTW 新母例","field":"Routific 运营实例"}


def one(x):
    return f"{x:+,.2f}"


def dist(mean):
    return f"{one(mean['mean'])} [{one(mean.lo)}, {one(mean.hi)}]"


def panel_summary(key,batch,lock):
    folder=HERE/key/batch
    a=pd.read_csv(folder/"endpoints.csv")
    all_effects=pd.read_csv(folder/"effects.csv")
    costs=pd.read_csv(folder/"cost_effects.csv")
    sensitivity=pd.read_csv(folder/"fixed_fleet_sensitivity.csv")
    gaps=pd.read_csv(HERE/"bounds"/f"{key}_gaps.csv")
    hundred=pd.read_csv(HERE/"bounds/fragments/gap100.csv").query("panel==@key").copy()
    hundred["absolute_gap_U"]=hundred.benefit_upper_U-hundred.primary_U
    hundred["N"]=100
    gaps=pd.concat([hundred,gaps[gaps.N!=100]],ignore_index=True)
    sections={k:[] for k in ("main","internal","opening","trade","external","risk","scale")}
    for n,group in a.groupby("N"):
        primary=lock[str(n)]["primary"]
        effects=all_effects[all_effects.N==n].set_index(["metric","left","right"])
        refmean=group.groupby(["source","mother","arm"]).end_U.mean().groupby(["source","arm"]).mean().groupby("arm").mean()
        ext=refmean[EXTERNAL].idxmax()
        def eff(left,right,stat="U60"):
            return effects.loc[(stat,left+"/fixed",right+"/fixed")]
        x=eff(primary,ext)
        wins=f"{int(x.wins)}/{int(x.ties)}/{int(x.losses)}"
        source=SOURCES[key]
        m=group.mother.nunique()
        sections["main"].append(f"| {source} | {n} | {m} | {refmean[primary]:,.2f} | {one(eff(primary,'v1')['mean'])} | "
                                f"{one(eff(primary,'current_v2')['mean'])} | {NAMES[ext]} | {dist(x)} | {wins} |")
        old=eff(primary,"economic")
        vs_reuse=eff(primary,"reuse") if primary!="reuse" else None
        source_cols=[s for s in group.source.unique()]
        segments=" / ".join(f"{s} {one(old[s])}" for s in sorted(source_cols))
        sections["internal"].append(f"| {source} | {n} | {NAMES[primary]} | {dist(old)} | {segments} | "
                                    f"{(one(vs_reuse['mean']) if vs_reuse is not None else '同配方')} |")
        for arm,label in (("nearest_start","最近邻"),("heatmap_start","经济＋冻结热图")):
            h=eff(arm,primary)
            so=group[group.arm==arm]
            sections["opening"].append(f"| {source} | {n} | {label} | {one(eff(arm,primary,'start_U')['mean'])} | "
                                       f"{one(eff(arm,primary,'U45')['mean'])} | {dist(h)} | {int(h.wins)}/{int(h.ties)}/{int(h.losses)} | "
                                       f"{so.start_s.median():.2f} |")
        c=costs[(costs.N==n)&(costs.left==primary+"/fixed")&(costs.right==ext+"/fixed")].iloc[0]
        sections["trade"].append(f"| {source} | {n} | {one(c.quality_saved_U)} | {one(c.distance_saved_U)} | "
                                 f"{one(c.cold_saved_U)} | {c.vehicles_added:+.2f} | {c.relative_loss_reduction_pct:+.2f}% |")
        cols=[one(eff(primary,ref)["mean"]) for ref in EXTERNAL]
        sections["external"].append(f"| {source} | {n} | "+" | ".join(cols)+" |")
        corners=sensitivity[(sensitivity.N==n)&(sensitivity.reference==sensitivity.best_external)&(sensitivity.price_factor!=1)]
        gap=gaps[gaps.N==n]
        sections["risk"].append(f"| {source} | {n} | {int((corners.gain_U>0).sum())}/8 | "
                                f"{one(corners.gain_U.min())} 至 {one(corners.gain_U.max())} | {gap.absolute_gap_U.mean():,.2f} | "
                                f"{gap.loss_gap_pct.mean():.2f}% |")
        primary_rows=group[group.arm==primary]
        sections["scale"].append(f"| {source} | {n} | {primary_rows.shared_setup_s.median():.2f} | {primary_rows.shared_setup_s.max():.2f} | {primary_rows.start_s.median():.2f} | {primary_rows.wall_s.median():.2f} | "
                                 f"{primary_rows.wall_s.max():.2f} | {group.wall_s.max():.2f} |")
    return sections


def main():
    lock=json.loads((HERE/"fresh/methods.json").read_text())
    parts=[panel_summary(key,batch,lock) for key,batch in (("fresh","verify01"),("field","field01"))]
    out=["# 两个新面板的独立配对结果","",
         "净效益以 U 计，差额为左侧方法减去对照。重复种子先在母例内取均值，XLTW 的两个分层等权，Routific 按运营实例等权。三个规模分别统计，95% 区间由母例分层重采样得到。所有固定预算结果均从原始实例构造起计。",""]
    headers=[
        ("main","固定 60 秒","面板 | 客数 | 母例 | 入选配方净效益 U | 对冻结 V1 ΔU | 对四近邻 V2 ΔU | 同面板最强外部 | 对最强外部 ΔU [95% 区间] | 胜/平/负"),
        ("internal","本轮改动的净增量","面板 | 客数 | 入选配方 | 对改动前经济配方 ΔU [95% 区间] | 来源或分层均值 ΔU | 对仅复用内核 ΔU"),
        ("external","各外部方法同预算结果","面板 | 客数 | 对增强 ALNS ΔU | 对 NDS-Econ ΔU | 对 PyVRP-HGS ΔU | 对缓存 ALNS ΔU"),
        ("opening","把首个经济开局替换后能保留多少收益","面板 | 客数 | 替换开局 | 初解 ΔU | 45 秒 ΔU | 60 秒 ΔU [95% 区间] | 60 秒胜/平/负 | 首个车队秒数中位数"),
        ("trade","相对最强外部法的成本分解","面板 | 客数 | 减少品质折损 U | 减少里程费 U | 减少制冷费 U | 增加车辆数 | 等价损失成本降幅"),
        ("scale","计时口径","面板 | 客数 | 区组共享准备中位秒数 | 共享准备最长秒数 | 初解中位秒数 | 入选配方返回中位秒数 | 入选配方最晚返回秒数 | 全方法最晚返回秒数"),
        ("risk","经济情景及绝对解质量","面板 | 客数 | 八个价格角点领先数 | 对该角点最强外部 ΔU 范围 | 可证净效益差距上限 U | 占当前等价损失成本")]
    for k,title,head in headers:
        out += ["## "+title,"","| "+head+" |","|"+"---|"*(head.count("|")+1)]
        for x in parts:
            out.extend(x[k])
        out.append("")
    out+=["共享准备包括冻结负载的尺寸化推理、模型与库预热，以及在当下实例上运行后丢弃的参考求解探测。各臂从原始客户重新构造，60 秒仅计实际构造与搜索；区组共享时长不分摊为各方法独立冷启动时间。区间描述所选母例的差异。Routific 的四个母例只有三个仓库地理组，千客只有三个母例。价格情景只重算已选车队的经济价值。上界放宽路线约束，可证差距容许真实最优更近。","",
          "[XLTW 原始轨迹](fresh/verify01/) · [Routific 原始轨迹](field/field01/) · [百客分段上界](bounds/fragments/RESULTS.md) · [指派与容量割](bounds/BOUND.md) · [独立母例或区域的方向检验](external_sign_tests.csv)"]
    (HERE/"前瞻验证明细.md").write_text("\n".join(out)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
