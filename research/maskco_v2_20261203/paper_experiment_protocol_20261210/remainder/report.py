"""Render the paper-facing results and link to the registered-cell evidence."""
from pathlib import Path

from summarize import PROTOCOL,read

SUMMARY=PROTOCOL/"summary"
RESULT=PROTOCOL/"七项补充实验结果.md"


def cell(x):
    return "NA" if x in ("",None) else f"{float(x):,.2f}"


def delta(x):
    return "NA" if x in ("",None) else f"{float(x):+,.2f}"


def ratio(a,b):
    return f"{a}/{b}"


def record(name):
    path=SUMMARY/f"{name}.csv"
    return read(path) if path.is_file() else []


def table(headers,lines):
    return ["| "+" | ".join(headers)+" |","|"+"|".join("---" for _ in headers)+"|",
            *["| "+" | ".join(map(str,row))+" |" for row in lines],""]


def main():
    names={"P0-1":"冷链经济目标分项消融","P0-2":"经济参数扰动与重规划","P0-3":"路线定价复用和空间重启",
           "P0-4":"多种子稳定性与已知负例","P1-1":"冷链目标最优性证书","P1-2":"严格约束强度","P1-3":"端到端硬截止"}
    index=record("运行收据索引")
    states=[]
    for item,name in names.items():
        registered=[r for r in index if r["experiment"]==item]
        done=[r for r in registered if r["verified_status"]!="PENDING"]
        fresh=[r for r in registered if r["role"]=="NEW"]
        completed=[r for r in done if r["role"]=="NEW"]
        states.append((item,name,ratio(len(done),len(registered)),ratio(len(completed),len(fresh))))
    total=len(index)
    done=sum(r["verified_status"]!="PENDING" for r in index)
    objective=read(PROTOCOL/"p0_1_objective/run02_summary/配对差与统计.csv")
    distance={r["N"]:cell(r["delta_U"]) for r in objective if r["against"]=="D_DISTANCE"}
    spoilage={r["N"]:cell(r["delta_U"]) for r in objective if r["against"]=="B_NO_SPOILAGE"}
    paragraphs=[
        "# 冻结 V2 的七项补充实验","",
        "实验评估严格冷链约束下的经济搜索。净效益和成本单位为 U。每个方法端点保留可行状态，净效益差在共同可行的登记区组上配对。各例有多个种子时，先在例内合并。","",
        f"已核对 **{done:,}/{total:,} 个登记单元**。其中 P0-3 引用 114 个 P0-1 完整臂端点，P0-4 引用 342 个既有同机端点。",
        "",*table(("编号","实验","登记单元齐备","新增单元齐备"),states),
        "[运行登记](运行登记.csv) · [逐格证据索引](summary/运行收据索引.csv) · [实例清单](实例清单.csv) · [执行环境](执行环境.json)","",
        "## P0-1 冷链经济目标","",
        f"完整目标相对仅按里程优化，500 客平均提高 {distance['500']} U，1000 客提高 {distance['1000']} U。去货损计价分别使完整口径的净效益降低 {spoilage['500']} 和 {spoilage['1000']} U。制冷项对净效益的增量较小，按规模的成本变化和配对区间见分项报告。","",
        "[目标消融分项报告](p0_1_objective/run02_summary/P0-1实验结果.md)","",
    ]
    sensitivity=record("P0-2_scenarios")
    if sensitivity:
        paragraphs+=["## P0-2 经济参数扰动","",
            *table(("规模","经济情景","V2 可行","缓存 ALNS 可行","V2−缓存 ALNS","V2 重规划收益","V2 路线用主价复算的变化"),
                [(r["N"],r["scenario"],ratio(r["feasible"],r["registered"]),
                  next(ratio(c["feasible"],c["registered"]) for c in sensitivity if c["arm"]=="ALNS_cached"
                       and c["N"]==r["N"] and c["scenario"]==r["scenario"]),
                  delta(r["mean_delta_U"]),delta(r["replan_U"]),delta(r["baseline_difference_U"]))
                 for r in sensitivity if r["arm"]=="MASKCO_V2"]),
            "重规划收益将该方法的主配置路线和场景路线放在同一场景下计价。硬约束失效的跨参数路线记为 NA。","",
            "[双向逐运行复算](summary/P0-2_双向复算.csv) · [成本、路线和配对差](summary/P0-2_scenarios.csv)",""]
    factor=record("P0-3_factorial")
    if factor:
        terms={"R":"路线定价复用","S":"空间 18 客重启","RS":"交互","full_vs_original":"两项启用相对两项关闭"}
        paragraphs+=["## P0-3 搜索机制","",
            *table(("规模","效应","平均净效益差","95% 区间","胜／平／负"),
              [(r["N"],terms[r["effect"]],delta(r["mean_delta_U"]),f'{cell(r["CI95_low_U"])} 至 {cell(r["CI95_high_U"])}',
                f'{r["W"]}/{r["T"]}/{r["L"]}') for r in factor]),
            "每个规模都以共同经济初解比较四组。原定价和复用定价在资格实例上返回相同候选。空间重启的平均效应大于路线定价复用。","",
            "[路线定价与空间重启图](figures/图_路线定价与空间重启.pdf) · [因子配对](summary/P0-3_逐实例配对.csv) · [原生算子调用](summary/P0-3_算子计数.csv)",""]
    seeds=record("P0-4_seeds")
    if seeds:
        panels={"CORE_HISTORICAL":"核心既有三种子","CORE_NEW":"核心新增两种子","CORE_ALL":"核心五种子","PRIOR_LOSS":"已知负例新种子"}
        paragraphs+=["## P0-4 多种子稳定性","",
            *table(("面板","规模","外部对照","母例净效益差","母例胜／平／负","运行负差次数／共同可行"),
                 [(panels[r["panel"]],r["N"],r["comparator"],delta(r["mean_delta_U"]),f'{r["W"]}/{r["T"]}/{r["L"]}',
                   ratio(r["run_losses"],r["run_pairs"])) for r in seeds]),
            "已知负例面板用于诊断回落能否在新种子复现。","",
            "[种子配对](summary/P0-4_逐种子配对.csv) · [逐例回落](summary/P0-4_已知负例诊断.csv)",""]
    proof=record("P1-1_分规模证书")
    if proof:
        paragraphs+=["## P1-1 最优性证书","",
            *table(("客户数","方法","已证最优例","已证不可行例","超时有界例","最优命中","平均最优差","最差最优差","超时平均可证差上限"),
                 [(r["N"],r["arm"],r["proved_optimal"],r["proved_infeasible"],r["time_limit_bounded"],
                   ratio(r["optimal_hits"],r["proven_runs"]),cell(r["mean_gap_U"]),cell(r["worst_gap_U"]),
                   cell(r["timeout_mean_upper_gap_U"])) for r in proof]),
            "最优命中以 0.01 U 为容差。超时例给出数学上界和配对可行值，最优差统计使用已证最优例。严格缓存 ALNS 沿用每轮移除 10 客的冻结设置。在 10 客前缀中，该设置等于全量重建，比较主要反映这种小尺寸适配的行为。","",
            "[证书、可行下界与逐次差距](summary/P1-1_certificates.csv)",""]
    pressure=record("P1-2_pressure")
    if pressure:
        paragraphs+=["## P1-2 约束强度","",
            *table(("规模","约束情景","V2 可行／可求解","缓存 ALNS 可行／可求解","V2−缓存 ALNS","V2 已证不可行记录"),
                 [(r["N"],r["scenario"],ratio(r["feasible"],r["admissible"]),
                   next(ratio(c["feasible"],c["admissible"]) for c in pressure if c["arm"]=="ALNS_cached"
                        and c["N"]==r["N"] and c["scenario"]==r["scenario"]),
                   delta(r["mean_delta_U"]),r["proved_infeasible"]) for r in pressure if r["arm"]=="MASKCO_V2"]),
            "可求解区组由几何实例的全覆盖单点路线给出见证。已证不可行记录仍计入登记总数。","",
            "[分项结果](summary/P1-2_pressure.csv) · [场景逐例准入](summary/P1-2_准入逐例.csv)",""]
    cutoff=record("P1-3_deadline")
    if cutoff:
        paragraphs+=["## P1-3 端到端硬截止","",
            *table(("规模","来源","时限","方法","按时可行","首解中位秒","截止终止","V2−缓存 ALNS"),
               [(r["N"],r["source"],r["budget_s"],r["arm"],ratio(r["feasible"],r["registered"]),
                 cell(r["first_received_median_s"]),r["killed"],delta(r.get("mean_delta_U"))) for r in cutoff]),
            "计时包含进程创建、读取、建模、求解和接收已核验的结果。首解时间为父进程完整接收时刻。被截止终止的工作器，其操作计数截至最后一个携带计数的回传帧。","",
            "[首解交付图](figures/图_硬截止首解交付.pdf) · [截止汇总和峰值内存](summary/P1-3_deadline.csv) · [逐次交付与计时](summary/P1-3_逐次交付.csv)",""]
    RESULT.write_text("\n".join(paragraphs),encoding="utf-8")
    print(RESULT)


if __name__=="__main__":
    main()
