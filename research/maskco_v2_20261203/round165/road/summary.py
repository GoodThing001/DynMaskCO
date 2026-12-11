"""Summarize full timed road-search endpoints after source-level audit."""
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent


def value(x):
    return "—" if pd.isna(x) else f"{x:+,.2f}"


def main():
    main=HERE/"main01"
    df=pd.read_csv(main/"endpoints.csv")
    effects=pd.read_csv(main/"effects.csv")
    audit=json.loads((main/"audit.json").read_text())
    lines=["# 有向道路行驶时长与原车队上限下的冷链求解",
           "",
           "Routific 的 4 个脱敏运营母例产生 11 个嵌套投影。两个种子 74131、74132 各自从原始投影开始，在同一物理核上配对，每方法 60 秒。作者的有向 OSRM 行驶时长用于构造、搜索、时窗、品质、制冷和回仓。货量按各实例的同维比例映射为 20 吨车辆载重，运输费用按投影的几何公里。pb-0068、0095、0215、0223 的原车队上限分别为 14、10、17、12 辆。", "",
           "## 直接使用道路时间求解", "",
           "| 客户 | 种子区组 | 经济 V2 可行数（构造 / 45 秒 / 60 秒） | 缓存 ALNS 可行数（构造 / 45 秒 / 60 秒） | 60 秒完整配对母例 | 经济 V2 − 缓存 ALNS（U） | 母例胜/平/负 |",
           "|---:|---:|---:|---:|---:|---:|---:|"]
    for n,g in df.groupby("N"):
        rows=[]
        for arm in ("V2","cached_ALNS"):
            a=g[g.arm==arm]
            rows.append(f"{((a.construct_vehicles<=a.source_vehicle_limit)&(a.construct_s<=a.cap_s)).sum()} / {a.U45.count()} / {a.U60.count()}")
        e=effects[(effects.N==n)&(effects.t==60)].iloc[0]
        lines.append(f"| {n} | {int(e.blocks)} | {rows[0]} | {rows[1]} | {int(e.complete_mothers)}/{g.mother.nunique()} | {value(e.mean_delta_U)} | {int(e.wins)}/{int(e.ties)}/{int(e.losses)} |")
    lines+=["","构造、45 秒和 60 秒三次均要求在对应时限内覆盖全部客户，且每条路线满足容量、服务时窗、品质和回仓要求，总车数符合原上限。同一母例的两个种子在两臂均有合法终点时，该母例才进入差值平均。胜平阈值为 0.01 U。","",
            "| 客户 | 母例 | 原车数 | 经济 V2 合法种子 / 最少车数 | 缓存 ALNS 合法种子 / 最少车数 |",
            "|---:|---|---:|---:|---:|"]
    for (n,m),g in df.groupby(["N","mother"]):
        vals=[]
        for arm in ("V2","cached_ALNS"):
            a=g[g.arm==arm]
            counts=a.sort_values("seed").min_vehicles.tolist()
            vals.append(f"{a.U60.count()}/2 · "+"/".join(str(int(x)) if pd.notna(x) else "—" for x in counts))
        lines.append(f"| {n} | {m} | {g.source_vehicle_limit.iloc[0]} | {vals[0]} | {vals[1]} |")
    wall=df.groupby("arm").wall_s.max()
    lines+=["","最少车数按种子 74131、74132 顺序给出，表示满足逐路线硬约束并覆盖全部客户的完整中间车队。相同车队可能超出原车数上限。","",
            f"原始道路矩阵的索引映射和内核编译属于统一输入准备。任务初始化、构造、合法性核验及搜索计入每臂 60 秒。算法只提交 60 秒内的车队，计入末尾统计处理后，经济 V2 和缓存 ALNS 的最长函数返回时间分别为 {wall['V2']:.2f}、{wall['cached_ALNS']:.2f} 秒。","",
            f"本机用作者原件重新构造 {audit['independent_source_matrices']} 个有向矩阵，复核 {audit['endpoints']} 个终点单元、{audit['states']:,} 个完整车队和 {audit['route_occurrences']:,} 次路线出现。目标最大误差 {audit['max_U_error']:.2e} U。距离、制冷和品质损失分别复核。[逐端点](main01/endpoints.csv) · [配对结果](main01/effects.csv) · [原始轨迹](main01/) · [独立复算](main01/audit.json)"]
    cap=HERE/"cap_main01"
    if (cap/"audit.json").exists():
        k=pd.read_csv(cap/"endpoints.csv")
        effects=pd.read_csv(cap/"effects.csv")
        audited=json.loads((cap/"audit.json").read_text())
        lines+=["","## 有原车数限制的双构造经济搜索","",
                "同一个 60 秒内分别构造道路最近邻和经济车队。挑选符合车数限制且净效益最高的开局；若均超限，先尝试整条路线消除。粒度搜索和后悔重插在精修期间始终满足原车数限制。pb-0068 是选方案所用的开发母例。另三个母例单独计数，其千客投影只有两个。","",
                "| 评价范围 | 客户 | 限车 V2 可行 / 总数 | 原经济 V2 可行 | 缓存 ALNS 可行 | 对原 V2 ΔU（配对母例数） | 对缓存 ALNS ΔU（配对母例数） | 比缓存 ALNS 胜/平/负 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for scope,label in [("independent","独立母例"),("development","开发母例"),("all","全体母例")]:
            for n,g in effects[(effects.scope==scope)&(effects.t==60)].groupby("N"):
                v=g[g.reference=="V2"].iloc[0]
                a=g[g.reference=="cached_ALNS"].iloc[0]
                lines.append(f"| {label} | {n} | {v.arm_feasible}/{v.blocks} | {v.reference_feasible} | {a.reference_feasible} | {value(v.mean_delta_U)}（{v.complete_mothers}） | {value(a.mean_delta_U)}（{a.complete_mothers}） | {a.wins}/{a.ties}/{a.losses} |")
        lines+=["",f"本轮 {len(k)} 个单元中，选取最近邻开局 {int((k.opening_selected=='nearest').sum())} 次、经济开局 {int((k.opening_selected=='economic').sum())} 次。整条消除共尝试 {int(k.consolidate_attempts.sum())} 次。精修评估 {int(k.search_evaluations.sum()):,} 个完整车队，逐次核对车数。独立重建原件复核 {audited['states']:,} 个完整车队、{audited['route_occurrences']:,} 次路线出现，目标最大误差 {audited['max_U_error']:.2e} U。[预登记](CAP_PROTOCOL.md) · [两种开局与终点](cap_main01/endpoints.csv) · [分母例范围的 45 和 60 秒结果](cap_main01/effects.csv) · [原始轨迹](cap_main01/) · [独立复算](cap_main01/audit.json)"]
    abl=HERE/"cap_ablation01"
    if (abl/"audit.json").exists():
        opened=pd.read_csv(abl/"endpoints.csv")
        eff=pd.read_csv(abl/"effects.csv")
        audited=json.loads((abl/"audit.json").read_text())
        lines+=["","## 重插车数限制消融","","两臂每个区组从零构造的两个车队的车数、净效益和初解选择一致。自由重插允许在搜索中临时增加车辆，限车重插在已有路线达到上限时关闭开新车选项。两种方法提交终点时均执行原车数约束。","",
                "| 范围 | 客户 | 合法种子（限车 / 自由 / 总数） | 限车重插 − 自由重插（U） | 母例胜/平/负 | 自由重插的超限评估数 / 精修评估数 |", "|---|---:|---:|---:|---:|---:|"]
        for scope,label in [("independent","独立母例"),("development","开发母例"),("all","全体母例")]:
            subset=opened if scope=="all" else opened[(opened.mother=="pb-0068")== (scope=="development")]
            for e in eff[(eff.scope==scope)&(eff.t==60)&(eff.arm=="K_V2")].itertuples():
                cells=subset[subset.N==e.N]
                lines.append(f"| {label} | {e.N} | {e.arm_feasible} / {e.reference_feasible} / {e.blocks} | {value(e.mean_delta_U)} | {e.wins}/{e.ties}/{e.losses} | {int(cells.excess_search_evaluations.sum()):,} / {int(cells.search_evaluations.sum()):,} |")
        lines+=["",f"自由重插的 {audited['endpoints']} 个单元均已从作者矩阵独立复算，覆盖 {audited['states']:,} 个完整车队和 {audited['route_occurrences']:,} 次路线出现，最大目标误差 {audited['max_U_error']:.2e} U。[两种独立开局及精修计数](cap_ablation01/endpoints.csv) · [与原经济 V2、缓存 ALNS、限车 V2 的条件差值](cap_ablation01/effects.csv) · [原始轨迹](cap_ablation01/) · [复算](cap_ablation01/audit.json)"]
        lines+=["","选取原车数内的双开局后，自由重插和限车重插都取得全部 22 个合法终点。千客开发母例 pb-0068 的第二个种子在自由重插中产生 1,108 个超出 14 辆上限的工作车队，最高达 17 辆。维持上限使该母例的两种子平均终值提高 49.17 U。其余两个千客母例的自由重插始终在上限内，限车版本分别低 25.20 和 0.78 U。本组的覆盖改善可归于合法开局，后续严守车数的获益集中在车数受限的开发例。"]
        all_arms=pd.concat([df,k,opened],ignore_index=True)
        by_mother=[]
        lines+=["","## 各运营母例的 60 秒配对差额","","| 客户 | 母例 | 原车数 | 原经济 V2 − 缓存 ALNS（U） | 限车 V2 − 缓存 ALNS（U） | 限车重插 − 自由重插（U） |","|---:|---|---:|---:|---:|---:|"]
        for (n,m),g in all_arms.groupby(["N","mother"]):
            for t in (45,60):
                wide=g.pivot(index="seed",columns="arm",values=f"U{t}")
                cols=[("V2","cached_ALNS"),("K_V2","cached_ALNS"),("K_V2","dual_open"),("dual_open","V2")]
                record=dict(N=n,mother=m,scope="development" if m=="pb-0068" else "independent",
                            t=t,source_vehicle_limit=int(g.source_vehicle_limit.iloc[0]))
                for arm in wide:
                    record[arm+"_feasible_seeds"]=int(wide[arm].count())
                    record[arm+"_mean_U"]=wide[arm].mean() if wide[arm].count()==2 else None
                diffs=[]
                for arm,ref in cols:
                    diff=wide[arm]-wide[ref]
                    d=diff.mean() if diff.count()==2 else None
                    record[f"{arm}_minus_{ref}_U"]=d
                    diffs.append(d)
                by_mother.append(record)
                if t==60:
                    lines.append(f"| {n} | {m} | {record['source_vehicle_limit']} | {value(diffs[0])} | {value(diffs[1])} | {value(diffs[2])} |")
        pd.DataFrame(by_mother).to_csv(HERE/"paired_mothers.csv",index=False)
        lines+=["","破折号表示至少一个种子无法在双方同时取得合法车队。[逐母例合法种子数、均值与配对差额](paired_mothers.csv)"]
    lines+=["","## 证据范围","","另一次原始输入计时实验采用几何行驶模型和单一种子 73983。固定这些车队的客户顺序，再按道路时长与原车数上限重新核算，经济 V2 在 100、500、1000 客分别有 3/4、1/4、0/3 个合法终点，缓存 ALNS 分别有 1/4、0/4、0/3。该复核衡量固定车队迁移，表中的新实验直接在有向道路时长下生成车队。","",
            "客户前缀在单个运营母例内嵌套。道路时间由路网引擎估算，冷链商品质量与成本依照研究中设定的情景计算。原始负载单位经比例映射，净效益 U 属于该情景模型。4 个运营母例来自同一家数据提供商。","",
            "[道路实验登记](PROTOCOL.md) · [原始字段映射](prepare.py) · [几何车队迁移复核](../field/道路时长复核.md) · [独立审计入口](report.py) · 实跑版本 [两臂主实验](main01/source/) / [限车搜索](cap_main01/source/) / [重插消融](cap_ablation01/source/)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
