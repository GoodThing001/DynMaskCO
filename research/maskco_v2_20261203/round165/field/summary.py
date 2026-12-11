"""Report the locked methods on operating-instance projections after strict replay."""
import gzip
import json
from pathlib import Path

import pandas as pd

HERE=Path(__file__).resolve().parent
OUT=HERE/"field01"
SIZES=(100,500,1000)
EXTERNAL=("ALNS+","NDS-Econ","PyVRP-HGS","cached_ALNS")
LABELS={"economic":"原经济搜索","reuse":"严格定价复用","mixed18":"四次一次路线十八客",
        "reuse_mixed18":"定价复用与四次一次路线十八客","reuse_spatial18":"定价复用与空间十八客",
        "cached_ALNS":"严格缓存 ALNS","nearest_start":"最近邻开局","heatmap_start":"局部热图开局",
        "v1":"冻结 V1","current_v2":"登记原生 V2","triple":"三开局经济","bearing":"三开局方位经济"}


def main():
    a=pd.read_csv(OUT/"endpoints.csv")
    verified=json.loads((OUT/"audit.json").read_text())
    methods=json.loads((HERE.parent/"fresh/methods.json").read_text())
    admitted=json.loads((HERE/"admission.json").read_text())
    region={r["mother"]:r["region"] for r in admitted["cases"] if r["status"]=="admitted"}
    common=json.loads((HERE.parent/"data_scope/routific.json").read_text())["cases"]
    fleet={Path(r["member"]).name.split(".")[0]:r["vehicles"] for r in common}
    cols=["U45","U60","start_U","start_s","heat_s","prices","quality_loss","distance","distance_cost","cold","vehicles","loss_cost"]
    by=a.groupby(["N","mother","arm"])[cols].mean()
    means=by.groupby(["N","arm"]).mean()
    eff=pd.read_csv(OUT/"effects.csv")
    costs=pd.read_csv(OUT/"cost_effects.csv")
    lines=["# Routific 运营实例的冷链迁移","",
           "四个运营母例形成 11 个客户前缀。每个前缀使用两个固定搜索种子，同一区组的各臂共用物理核，按 60 秒内获得的最好可行解计分。固定主方法由原开发母例确定。","",
           "| 客户 | 母例数 | 固定主方法 | 主方法平均 U | 最强外部对照 | 对其差额 U | 母例胜/平/负 | 母例重采样 95% 描述区间 U |",
           "|---:|---:|---|---:|---|---:|---:|---:|"]
    best={}
    detail=[]
    def label(k):
        return LABELS.get(k,k)
    def record(n,l,r,metric="U60"):
        return eff[(eff.N==n)&(eff.left==l+"/fixed")&(eff.right==r+"/fixed")&(eff.metric==metric)].iloc[0]
    for n in SIZES:
        primary=methods[str(n)]["primary"]
        best[n]=max(EXTERNAL,key=lambda k:means.loc[(n,k),"U60"])
        d=record(n,primary,best[n])
        cases=sorted(a[a.N==n].mother.unique())
        lines.append(f"| {n} | {len(cases)} | {label(primary)} | {means.loc[(n,primary),'U60']:,.2f} | {label(best[n])} | "
                     f"{d['mean']:+,.2f} | {d.wins:g}/{d.ties:g}/{d.losses:g} | [{d.lo:+,.2f}, {d.hi:+,.2f}] |")
        for mother in cases:
            key=by.xs((n,mother),level=("N","mother"))
            row=dict(N=n,mother=mother,depot_region=region[mother],primary=primary,primary_U45=key.loc[primary,"U45"],
                     primary_U60=key.loc[primary,"U60"],strong_external=best[n],
                     published_fleet=fleet[mother],mean_used_vehicles=key.loc[primary,"vehicles"])
            for ref in ("economic","reuse","v1","current_v2",*EXTERNAL,"nearest_start","heatmap_start"):
                row[f"vs_{ref}_U"]=key.loc[primary,"U60"]-key.loc[ref,"U60"]
            row["vs_strong_external_U"]=row[f"vs_{best[n]}_U"]
            detail.append(row)
    pd.DataFrame(detail).to_csv(OUT/"operating_mothers.csv",index=False)
    lines.extend(["","## 同时限的逐方法比较","",
                  "数值为冻结主方法相对同档参照的母例平均净效益差，正值表示主方法效益更高。严格缓存 ALNS 与 ALNS+ 分列。",
                  "","| 参照 | 100 客 ΔU | 500 客 ΔU | 1000 客 ΔU |","|---|---:|---:|---:|"])
    for ref in ("v1","current_v2",*EXTERNAL,"economic","reuse"):
        cells=[]
        for n in SIZES:
            primary=methods[str(n)]["primary"]
            cells.append("同一配方" if primary==ref else f"{record(n,primary,ref)['mean']:+,.2f}")
        lines.append(f"| {label(ref)} | "+" | ".join(cells)+" |")
    thousand=a[a.N==1000]
    unchanged={}
    for key in ("v1","current_v2"):
        sub=thousand[thousand.arm==key]
        unchanged[key]=int((sub.U60-sub.start_U).abs().le(1e-7).sum())
    lines.extend(["",f"千客的 6 个种子端点中，冻结 V1 有 {unchanged['v1']} 个、登记原生 V2 有 {unchanged['current_v2']} 个在 60 秒内保持初始最近邻车队的净效益。"])
    lines.extend(["","## 开局及后段机制","",
                  "三种开局共享该规模的冻结后段，差额按同母例同种子配对。热图与纯经济的严格定价候选数相同。","",
                  "| 客户 | 经济−最近邻初解 U | 经济−最近邻 45 / 60 秒 U | 热图−经济初解 U | 热图−经济 45 / 60 秒 U | 热图平均推理秒 |",
                  "|---:|---:|---:|---:|---:|---:|"])
    for n in SIZES:
        p=methods[str(n)]["primary"]
        def arm_diff(x,y,metric):
            return float(record(n,x,y,metric)["mean"])
        lines.append(f"| {n} | {arm_diff(p,'nearest_start','start_U'):+,.2f} | {arm_diff(p,'nearest_start','U45'):+,.2f} / {arm_diff(p,'nearest_start','U60'):+,.2f} | "
                     f"{arm_diff('heatmap_start',p,'start_U'):+,.2f} | {arm_diff('heatmap_start',p,'U45'):+,.2f} / {arm_diff('heatmap_start',p,'U60'):+,.2f} | {means.loc[(n,'heatmap_start'),'heat_s']:.2f} |")
    lines.extend(["","各项成本按节省方向记录，正值提高净效益。","",
                  "| 客户 | 对同档最强外部 | 品质折损节省 U | 里程成本节省 U | 制冷节省 U | 用车数差 |",
                  "|---:|---|---:|---:|---:|---:|"])
    for n in SIZES:
        p=methods[str(n)]["primary"]
        c=costs[(costs.N==n)&(costs.left==p+"/fixed")&(costs.right==best[n]+"/fixed")].iloc[0]
        lines.append(f"| {n} | {label(best[n])} | {c.quality_saved_U:+,.2f} | {c.distance_saved_U:+,.2f} | {c.cold_saved_U:+,.2f} | {c.vehicles_added:+.2f} |")
    lines.extend(["","## 运营母例","",
                  "| 母例 | 规模 | 主方法 60 秒 U | 平均用车 / 原发布车数 | 对该档最强外部 ΔU | 对冻结 V1 ΔU | 对登记原生 V2 ΔU |",
                  "|---|---:|---:|---:|---:|---:|---:|"])
    for r in sorted(detail,key=lambda r:(r["mother"],r["N"])):
        lines.append(f"| {r['mother']} | {r['N']} | {r['primary_U60']:,.2f} | {r['mean_used_vehicles']:g} / {r['published_fleet']} | {r['vs_strong_external_U']:+,.2f} | {r['vs_v1_U']:+,.2f} | {r['vs_current_v2_U']:+,.2f} |")
    adaptive=HERE/"fieldadaptive01"
    long_effects=pd.read_csv(adaptive/"effects.csv")
    long_ends=pd.read_csv(adaptive/"endpoints.csv")
    lines.extend(["","## 中大规模的自适应停止","",
                  "每个运营母例另用一个固定种子配对比较共同自适应停止和 180 秒。前者最早 60 秒停止，最多 180 秒。","",
                  "| 客户 | 自适应主方法对自适应缓存 ALNS ΔU | 胜/平/负 | 自适应主方法对自身 180 秒 ΔU | 节省时间中位数（秒） |",
                  "|---:|---:|---:|---:|---:|"])
    for n in (500,1000):
        arm=methods[str(n)]["anytime"]
        part=long_effects[(long_effects.N==n)&(long_effects.metric=="end_U")&(long_effects.left==arm+"/adaptive")]
        ext=part[part.right=="cached_ALNS/adaptive"].iloc[0]
        own=part[part.right==arm+"/long"].iloc[0]
        duration=long_ends[(long_ends.N==n)&(long_ends.arm==arm)].pivot(index="mother",columns="kind",values="wall_s")
        lines.append(f"| {n} | {ext['mean']:+.2f} | {ext.wins:g}/{ext.ties:g}/{ext.losses:g} | {own['mean']:+.2f} | {(duration['long']-duration['adaptive']).median():.2f} |")
    lines.extend(["","42 个配对端点的效果与时间明细见[时间策略比较](fieldadaptive01/effects.csv)。"])
    fixed=a[a.arm==a.N.map({n:methods[str(n)]["primary"] for n in SIZES})]
    excess=int((fixed.vehicles>fixed.mother.map(fleet)).sum())
    setups=[]
    for r in fixed.itertuples(index=False):
        path=OUT/f"{r.case}_{r.seed}_{r.arm}_fixed.json.gz"
        with gzip.open(path,"rt",encoding="utf-8") as stream:
            raw=json.load(stream)
        setups.append(dict(N=r.N,case=r.case,mother=r.mother,seed=r.seed,shared_setup_s=raw["shared_setup_s"],
                           shared_prepare=raw.get("shared_prepare_policy","full_original_routes")))
    setup=pd.DataFrame(setups)
    setup.to_csv(OUT/"block_setup.csv",index=False)
    times=setup.groupby("N").shared_setup_s.median()
    setup_counts=setup.shared_prepare.value_counts().to_dict()
    counts=verified["counts"]
    lines.extend(["","## 适用范围","",
           "运营数据来自同一数据商。pb-0095 和 pb-0223 的脱敏仓库坐标在 5 公里内，按仓库地理邻近性共计三个区域；四个母例之间没有完全相同的客户坐标。各规模是同一运营实例按发布顺序截取的嵌套前缀，1000 客仅三例，所有差额均先在母例内平均两种子。公开文件未给出真实城市或客户企业名称。",
           "",
           "每个运营母例的原始访问点需求等量，服务时长均为 3 分钟且具有给定时窗。映射后的 20 吨单车容量足以容纳每个投影的总需求，该组主要检验时窗、里程与品质的取舍。匿名坐标按仓库中心投影为公里，使用冻结速度及冷链品质、成本参数。真实客户的货品、实际配送利润和行驶轨迹均未观测。原数据的路网矩阵单位为秒。[Routific 字段与脱敏说明](https://github.com/routific/route-quality-benchmark/blob/ab0f89e0b24c00d5888379c8bdf81e4626b3bf6c/docs/standard-io-contract.md)",
           "",f"冻结模型允许启用最多与客户数相同的车辆，原运营实例发布 10 至 17 辆。主方法的 {len(fixed)} 个投影种子端点中，实际用车数超过原车队数量的有 {excess} 个。",
           f"固定主方法的搜索返回用时为 {fixed.wall_s.min():.2f}–{fixed.wall_s.max():.2f} 秒。所有比较均以时间戳截取 60 秒内的接受解；参照方法完成最后一次调用可能较晚，实际最晚返回 {a.wall_s.max():.2f} 秒。",
           f"每个区组共用的运行库、模型与比较器准备时间单列。100、500、1000 客的准备时间中位数分别为 {times[100]:.1f}、{times[500]:.1f}、{times[1000]:.1f} 秒，端到端构造与搜索的 60 秒预算从各臂独立求解时开始。旧版比较器的编译预热中，{setup_counts.get('full_original_routes',0)} 个区组使用原完整路线，{setup_counts.get('feasible_segments8',0)} 个区组使用同批客户构成的至多八客可行短段。预热仅返回编译函数，实测初解独立从实例构造。[区组准备时间](field01/block_setup.csv)",
           "",
           f"独立复核覆盖 {verified['endpoints']} 个端点、{counts.get('accepted',0):,} 个接受的最优状态、{counts.get('alns_walk',0):,} 个 ALNS 行走状态及 {counts.get('route_occurrences',0):,} 条路线出现，最大目标差 {verified['max_error_U']:.3g} U。",
           "","[研究协议](PROTOCOL.md) · [数据准入](admission.json) · [逐运营母例](field01/operating_mothers.csv) · [外部方法与消融](field01/effects.csv) · [成本分解](field01/cost_effects.csv) · [独立复算](field01/audit.json)"])
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
