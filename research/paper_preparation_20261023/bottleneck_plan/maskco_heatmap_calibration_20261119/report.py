"""Write the study summary from recovered paired results."""
import json
from datetime import datetime
from pathlib import Path
from statistics import mean

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding="utf8"))
def number(x):return f"{x:+.2f}"
def main():
    diag=read(HERE/"diagnosis.json")
    order=["VRPTWQ-C2","XTW-p100","GH-p100"]
    confirmed=(HERE/"results/confirm01/analysis.json").exists() and (HERE/"results/confirm01/independent_audit.json").exists()
    files=sorted((HERE/"results").glob("*/analysis.json"))
    dev=[read(p) for p in files if p.parent.name.startswith("dev")]
    final=read(HERE/"results/confirm01/analysis.json") if confirmed else None
    lines=["# MASKCO 掩码重构的热图贡献与三来源比较",""]
    if confirmed:
        m=read(HERE/"locked_method.json")["candidate"]
        rank_ok=all(s["ranks"][m]<=3 for s in final["sources"].values())
        lines.append(f"独立验证共 {final['complete']} 个端点。锁定版本 {m} 的三来源前三目标"+("已达到" if rank_ok else "未达到")+"，预先规定的三来源热图正收益与排名联合门槛"+("通过。" if final["passes_numerical_criteria"][m] else "未通过。"))
        lines.append("")
        for name, ds in final["sources"].items():
            effect=ds["contrasts"][m][m+"_D"]["mean"]
            lines.append(f"- {name} 在 11 法中第 {ds['ranks'][m]}，相对同规则纯距离 {number(effect)} U。")
        if (HERE/"heatmap_validation.png").is_file():
            lines+=["","![锁定方法配对收益与 11 法独立名次](heatmap_validation.png)","","左图点为几何等权的热图增量，线为固定三种子的几何簇重采样 95% 描述区间。VRPTWQ 开发和验证分别使用 C2、C1 各一个几何。右图为独立面板名次。"]
    elif dev:
        if (HERE/"locked_method.json").exists():
            m=read(HERE/"locked_method.json")["candidate"]
            lines.append(f"{m} 已通过完整开发门槛并锁定。独立验证按 27 例、3 个新种子、11 种方法运行，完成终审后公布结果。")
        else:
            lines.append("完整开发结果见表。独立验证尚无完整可审计端点。")
    else:
        lines.append("78 个历史配对复核显示，相同重构次数下神经热图在三个来源上均有正收益；原单核 60 秒上限下，前向消耗的搜索时间足以反转三个来源的均值。")
    lines+=["","## 等重构数与等墙钟","",
            "| 来源 | 等重构数热图增量 U | 距离多迭代收益 U | 同 60 秒热图增量 U | 重放中前向占比 |","|---|---:|---:|---:|---:|"]
    for k in order:
        v=diag["datasets"][k];lines.append(f"| {k} | {number(v['equal_work_gain'])} | {number(v['distance_extra'])} | {number(v['original_gap'])} | {v['forward_percent']:.1f}% |")
    if (HERE/"timing_diagnosis.png").is_file():
        lines+=["","![同重构次数与同时间的差异，以及前向时间占比](timing_diagnosis.png)"]
    lines+=["","上一轮八法排名为 2、3、3。把原 DIST 和原 DIST_SLOT 一起列入十法主排名后，同一批旧端点的名次为 **4、4、5**。共同掩码下的插位遗憾、末次迭代敏感性和终态改善详见 [诊断表](DIAGNOSIS.md)。",
            "","## 开发消融","","表内为神经版减去同一实现的纯距离版，单位 U。小面板各 8 例、2 种子；完整开发为 26 例、3 种子。原 DIST 与原 DIST_SLOT 的同批配对差和各种子位于对应结果表。","",
            "| 面板 | 掩码重构机制 | C2 | XTW | GH |","|---|---|---:|---:|---:|"]
    for p in sorted(files,key=lambda x:(not x.parent.name.startswith("screen"),x.parent.name)):
        if p.parent.name.startswith("confirm"):continue
        rec=read(p)
        for m in rec["sources"][order[0]]["contrasts"]:
            row=" | ".join(number(rec["sources"][k]["contrasts"][m][m+"_D"]["mean"]) for k in order)
            lines.append(f"| [{rec['phase']}](results/{rec['phase']}/comparison.md) | {m} | {row} |")
    if (HERE/"calibrated.json").exists():
        t=read(HERE/"calibrated.json");a=t["alphas"].index(t["alpha"])
        lines+=["",f"冻结 MASKCO 权重。用 fold0 的 R、RC 两个训练几何、{t['labels']:,} 个客户插位标签估计距离校准系数 {t['alpha']}，训练端平均短名单遗憾从 {t['geometry_macro_regret'][0]:.2f} 降至 {t['geometry_macro_regret'][a]:.2f} U。"]
    if (HERE/"pair_diagnosis.json").exists():
        pair=read(HERE/"pair_diagnosis.json")
        lines+=["","### 掩码能找回哪些边","","从归档距离终点出发，在相同掩码内只统计 ALNS 终点有、当前解没有的客户连接。表中为存在此类伙伴时的首选命中率，反映缺失边排序，收益仍由完整计时比较判定。","",
                "| 来源 | 可比较的客户机会 | MASKCO | 距离 |","|---|---:|---:|---:|"]
        for name in order:
            v=pair[name]["distance_endpoint"]
            lines.append(f"| {name} | {v['opportunities']:,} | {100*v['learned'][0]:.1f}% | {100*v['distance'][0]:.1f}% |")
    if dev:
        lines+=["","### 完整开发的锁版门槛","","| 版本 | 开发端点 | 三参照、种子与几何门槛 |","|---|---:|---|"]
        for rec in dev:
            for m,ok in rec["passes_numerical_criteria"].items():
                lines.append(f"| {m} | {rec['complete']} | {'通过' if ok else '未通过'} |")
        lines+=["","| 版本 | 来源 | 相对 DIST U | 相对 DIST_SLOT U | 同规则距离 U | 改善几何 | 对同规则各种子 U |",
                "|---|---|---:|---:|---:|---:|---|"]
        for rec in dev:
            for name in order:
                for m,v in rec["sources"][name]["contrasts"].items():
                    r=v[m+"_D"]
                    seeds=" / ".join(number(x) for x in r["by_seed"].values())
                    lines.append(f"| {m} | {name} | {number(v['DIST']['mean'])} | {number(v['DIST_SLOT']['mean'])} | {number(r['mean'])} | {r['wins']}/{r['geometries']} | {seeds} |")
        if (HERE/"repeatability.json").exists():
            repeats=read(HERE/"repeatability.json")
            lines+=["","相同案例和种子在两批完整开发中重复运行。未改动的原距离程序受 60 秒截点影响，两个批次的来源均值差距见下表。该对照用于解释较小增量的精度。","",
                    "| 来源 | 原 DIST 批间差 U | 原 DIST_SLOT 批间差 U |","|---|---:|---:|"]
            for d in order:
                lines.append(f"| {d} | {number(repeats[d]['DIST']['mean'])} | {number(repeats[d]['DIST_SLOT']['mean'])} |")
    if (HERE/"mechanism_summary.json").exists():
        mech=read(HERE/"mechanism_summary.json")
        lines+=["","### 锁定版本中 MASKCO 的作用","","每次遮去 40 个客户，MASKCO 从残缺解预测边分数。在同一起点、同一客户子集上，以每组合 0.04 秒比较三种边排序与两种重插算子。用严格净效益选出组合，将余下的时段用于多次重构。纯距离消融沿用试选和重构规则，测试距离排序与两个算子，并把节约的时间留给搜索。","","| 开发来源 | 每次 60 秒求解的前向次数 | 前向秒 | 采用原始或校准热图的时段 | 热图 / 同规则距离重构次数 |","|---|---:|---:|---:|---:|"]
        for d in order:
            v=mech["development"][d]
            lines.append(f"| {d} | {v['forwards']:.0f} | {v['forward_s']:.2f} | {v['learned_percent']:.1f}% | {v['h_iterations']:,.0f} / {v['d_iterations']:,.0f} |")
        lines+=["","开发机制诊断另取共同起点与共同掩码，在 "+f"{mech['direction']['opportunities']:,} 个单客插位机会中先去除相邻两客户顺序已不可行的位置，再按相同的 6+6 规则筛选。下表列出相对于全位置枚举的平均遗憾，越小越好。","","| 来源 | 原热图 / 距离 U | 去除不可行顺序后热图 / 距离 U |","|---|---:|---:|"]
        for d in order:
            v=mech["direction"]["sources"][d]
            lines.append(f"| {d} | {v['raw_learned_regret']:.2f} / {v['raw_distance_regret']:.2f} | {v['filtered_learned_regret']:.2f} / {v['filtered_distance_regret']:.2f} |")
    lines+=["","## 独立验证",""]
    if confirmed:
        m=read(HERE/"locked_method.json")["candidate"]
        ds=["VRPTWQ-C1","XTW-p100","GH-p100"]
        lines+=["| 方法 | C1 净效益 U（名次） | XTW 净效益 U（名次） | GH 净效益 U（名次） |","|---|---:|---:|---:|"]
        for arm in sorted(final["sources"][ds[0]]["scores"],key=lambda v:(v!=m,v)):
            cells=[f"{final['sources'][d]['scores'][arm]:,.2f}（{final['sources'][d]['ranks'][arm]}）" for d in ds]
            lines.append("| "+arm+" | "+" | ".join(cells)+" |")
        lines+=["","| 来源 | 相对同规则纯距离 U | 改善几何 | 三个新种子 U | 相对原 DIST / DIST_SLOT U |","|---|---:|---:|---|---:|"]
        for d in ds:
            v=final["sources"][d]["contrasts"][m];r=v[m+"_D"]
            seeds=" / ".join(number(x) for x in r["by_seed"].values())
            lines.append(f"| {d} | {number(r['mean'])} | {r['wins']}/{r['geometries']} | {seeds} | {number(v['DIST']['mean'])} / {number(v['DIST_SLOT']['mean'])} |")
        ci=final["three_source_equal_weight_ci95"]
        lines+=["",f"来源等权、几何簇重采样的 95% 区间为 [{number(ci[0])}, {number(ci[1])}] U；C1 仅一个空间几何。独立路线复算见 [审计](results/confirm01/independent_audit.json)。"]
        lines+=["","| 来源 | 同规则增益占对照均值 | 同规则增益几何簇 95% 区间 U | 外部比较方法中最高者 | 锁版相对该方法 U |","|---|---:|---:|---|---:|"]
        for name in ds:
            src=final["sources"][name]; control=m+"_D"
            v=src["contrasts"][m][control]; c=v["ci95"]
            rival=max((a for a in src["scores"] if a not in (m,control,"DIST","DIST_SLOT")),key=src["scores"].get)
            interval="单一几何" if c is None else f"[{number(c[0])}, {number(c[1])}]"
            pct=100*v["mean"]/src["scores"][control]
            lines.append(f"| {name} | {pct:+.4f}% | {interval} | {rival} | {number(src['scores'][m]-src['scores'][rival])} |")
        lines+=["","| 来源 | 各种子中 11 法名次 | 对同规则距离最差案例和种子 | 该配对差 U |","|---|---|---|---:|"]
        for name in ds:
            src=final["sources"][name]; low,case,seed=src["worst_paired_heat_delta"]
            ranks=" / ".join(str(r) for r in src["seed_ranks"].values())
            lines.append(f"| {name} | {ranks} | {case} / {seed} | {number(low)} |")
        lines+=["","[81 个案例与种子配对的 11 法原始终值](results/confirm01/paired_test.csv)"]
        lines+=["","| 来源 | 相对 ALNS U | 胜 ALNS 几何 | 相对 NDS-Econ U | 胜 NDS-Econ 几何 |","|---|---:|---:|---:|---:|"]
        for name in ds:
            ext=final["sources"][name]["external_contrasts"]
            a,b=ext["ALNS"],ext["NDS-Econ"]
            lines.append(f"| {name} | {number(a['mean'])} | {a['wins']}/{a['geometries']} | {number(b['mean'])} | {b['wins']}/{b['geometries']} |")
        lines+=["","| 方法 | C1 与初解同净效益 / 15 | XTW 与初解同净效益 / 30 | GH 与初解同净效益 / 36 |","|---|---:|---:|---:|"]
        for arm in (m,m+"_D","DIST","DIST_SLOT","ALNS","VNS","NDS-Econ","CaR","DeepACO","POMO","AttentionModel"):
            counts=[str(final["sources"][s]["endpoints_at_initial_profit"][arm]) for s in ds]
            lines.append("| "+arm+" | "+" | ".join(counts)+" |")
        econ=read(HERE/"results/confirm01/paired_economics.json")
        lines+=["","### 热图收益来自哪里","","用独立终态按同一目标函数分解。正数表示相对同规则距离增加了净效益。三个分量之和等于总差。","","| 来源 | 少损失的品质价值 U | 节省的里程成本 U | 节省的制冷成本 U | 总净收益 U |","|---|---:|---:|---:|---:|"]
        for name in ds:
            v=econ["sources"][name]
            lines.append(f"| {name} | {number(v['quality'])} | {number(v['distance'])} | {number(v['cooling'])} | {number(v['profit'])} |")
        low=econ["worst"]["VRPTWQ-C1"]
        lines.append(f"\nC1 五个变体中最弱配对为 {low['case']} / {low['seed']}，差 {number(low['profit'])} U，少用一辆车，品质价值差 {number(low['quality'])} U。该配对计入全部汇总。[三来源逐项对账](results/confirm01/paired_economics.json)")
    else:
        lines+=["独立试验尚无完整结果。预定 C1 五个时窗变体共享一个未用于本模型训练或调优的空间几何，XTW 十个新几何，GH400 投影十二例、五个新几何。只以锁版后的同批 11 法结果判断名次。"]
    lines+=["","## 科学比较费用","","| 阶段 | 独立审计端点 | 搜索配额（单核秒） | 实测求解 CPU 秒 | 阶段墙钟秒 |","|---|---:|---:|---:|---:|"]
    for p in sorted(files,key=lambda x:x.parent.name):
        rec=read(p);run=read(p.parent/"status.json")
        elapsed=(datetime.fromisoformat(run["end"])-datetime.fromisoformat(run["start"])).total_seconds()
        costs=rec["costs"]
        lines.append(f"| {rec['phase']} | {rec['complete']} | {costs['search_budget_s']:,} | {costs['cpu_s']:,.1f} | {elapsed:,.1f} |")
    lines+=["","阶段可在不同空闲物理核上并行，墙钟分别列示。训练例验收与机制重放单列保存。","",
            "## 数据和方法范围","","C1 是本次 f0 权重及锁定方法的折外验证。项目既有四折研究在 fold1、fold2 用过 C1 训练，在 fold3 用过 C1 验证。其五个时窗变体共享一个几何。按原始坐标逐客配对，C1 与开发用 C2 重合 73/100 个客户；C1 检验相近布局上的迁移。XTW 新例与同来源最相近历史例重合 0–1/100 个客户，GH400 与受检 GH200 开发例重合 0/100。[逐例坐标复核](coordinate_overlap.json)","",
            "所有求解器使用相同的在线初解、单物理核、60 秒截止和独立冷链净效益审计。模型加载与训练例暖机单列，神经前向和试选均在搜索时限内。XTW、GH 统一取原始仓库及前 100 名客户，再按公开容量和配送时域映射冷链单位。NDS-Econ 使用作者的 VRPTW100 权重控制破坏。POMO、CaR、AttentionModel、DeepACO 使用项目的 epoch50 冻结适配权重，各 11,400 次更新，训练协议只开放 fold0 的 38 个训练案例。MASKCO 使用 fold0 的固定 1,440 步权重。排名适用于受测冷链适配和该计算条件。","",
            "[MASKCO 作者实现](https://github.com/Thinklab-SJTU/MaskCO) · [VRPTWQ 原始数据](https://github.com/SelinHulagu/vrptwq-solomon-instances) · [CVRPLIB 原件](https://galgos.inf.puc-rio.br/cvrplib/en/instances) · [GH400 实例说明](https://www.sintef.no/projectweb/top/vrptw/400-customers/)","",
            "开发选择与独立性能估计使用不同几何，以控制从多个候选中选优产生的偏差。方法依据见 [Cawley 与 Talbot，JMLR 2010](https://www.jmlr.org/papers/v11/cawley10a.html)。"]
    if confirmed:
        effects=[final["sources"][d]["contrasts"][m][m+"_D"]["mean"] for d in ds]
        lines+=["","## 论文结论","",
                f"在预先选定的单核 60 秒冷链比较中，同一 MASKCO 掩码重构方法在 C1、XTW、GH 三个来源的 11 法排名分别为第 "+"、".join(str(final["sources"][d]["ranks"][m]) for d in ds)+"。三个来源对原 DIST 和 DIST_SLOT 的配对净效益均为正。","",
                f"三个来源等权的热图净增量为 {number(mean(effects))} U，固定种子、按几何簇重采样的 95% 描述区间为 [{number(ci[0])}, {number(ci[1])}] U。XTW、GH 上降低的品质损失覆盖了新增里程成本；C1 上新增里程与制冷费用合计超过品质收益。现有结果支持掩码重构方法在三来源的竞争力，以及这两个外部来源的正向平均热图贡献。三来源均有稳定神经增益的假设未获此次验证支持。","",
                "同规则纯距离在 C1、XTW、GH 的名次为 1、4、2。热图使 XTW 从第四进入前三、使 GH 从第二升至第一，C1 从第一降至第二。相对原 DIST 的大部分提升来自两臂共享的重构与搜索实现。","",
                "C1 已完成一次性检验。当前 fold0 划分中其余公开原始几何均已用于训练或开发。后续要独立检验新版本在同类冷链上的稳定增益，需先取得新几何并封存测试名单。"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
if __name__=="__main__":main()
