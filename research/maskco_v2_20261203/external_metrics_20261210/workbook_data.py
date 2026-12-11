"""Assemble the workbook's display tables from the metric extracts."""
import math
from pathlib import Path

import numpy as np

from collect import ATHENS, HERE, PROJECT, R165, ROOT, file, json, pd


SHEETS = []
ID = {"panel": "实验面板", "scenario": "数据集 / 情景", "n": "客数", "method": "方法"}
PAIR_ID = dict(ID, ref="外部对手")


def sheet(name, description, rows, columns=None, widths=None):
    if columns:
        data = rows[list(columns)].astype(object)
        rows = [list(columns.values()), *data.where(pd.notna(data), None).values.tolist()]
    SHEETS.append(dict(name=name, description=description, rows=[list(r) for r in rows], widths=widths))


def load(name):
    return pd.read_csv(HERE / f"{name}.csv")


def certified_bounds(case):
    folder = R165 / "bounds"
    rows = pd.concat([pd.read_csv(folder / f"{p}_gaps.csv") for p in ("fresh", "field")], ignore_index=True)
    better = pd.read_csv(folder / "fragments/gap100.csv").set_index("case").benefit_upper_U
    upper = pd.to_numeric(rows.benefit_upper_U, errors="coerce")
    tightened = rows.case.map(pd.to_numeric(better, errors="coerce"))
    rows["upper"] = pd.concat([upper, tightened], axis=1).min(axis=1)
    rows = rows[["case", "nominal_U", "upper"]]
    m = case[case.panel.isin(["XLTW主批", "Routific主批"]) & ~case.scenario.str.contains(" / ")]
    m = m.merge(rows, on="case").dropna(subset=["U", "upper", "nominal_U"])
    m["nominal_U"] = pd.to_numeric(m.nominal_U)
    m["gap_U"] = m.upper - m.U
    if m.gap_U.min() < -1e-6:
        raise ValueError("A feasible incumbent is above its matched upper bound")
    m["gap_pct"] = m.gap_U / (m.nominal_U - m.U) * 100
    return m.groupby(list(ID), sort=False, as_index=False).agg(
        instances=("case", "size"), U=("U", "mean"), upper=("upper", "mean"),
        gap_U=("gap_U", "mean"), gap_pct=("gap_pct", "mean"), worst=("gap_pct", "max"))


def classic():
    path = PROJECT / "round168_journal_development"
    methods = {"MASKCO V2（经典适配）": "classic_v2.json", "PyVRP-HGS（经典原题）": "classic_check.json"}
    detail = []
    for method, name in methods.items():
        result = file(path / name)
        for r in result["results"]:
            category = r["case"].upper()[:-2]
            detail.append(dict(family=category, method=method, budget=result["budget_s"], **{k: r.get(k) for k in (
                "case", "feasible", "vehicles", "bks_vehicles", "distance", "bks_distance",
                "same_vehicle_distance_gap_pct", "seconds")}))
    d = pd.DataFrame(detail)
    s = pd.concat([d.assign(family="全56例"), d])
    s["delta_k"] = s.vehicles - s.bks_vehicles
    m = s.groupby(["family", "method", "budget"], sort=False, as_index=False).agg(
        count=("case", "size"), FR=("feasible", lambda x: 100*x.mean()),
        vehicles=("vehicles", "mean"), bks=("bks_vehicles", "mean"),
        distance=("distance", "mean"), equal=("delta_k", lambda x: (x==0).sum()),
        gap=("same_vehicle_distance_gap_pct", "mean"), seconds=("seconds", "mean"))
    sheet("经典VRPTW", "原题3秒。车数优先，仅在达到相同最佳已知车数的实例上计算距离差。平均距离为描述性统计。",
          m, dict(family="类别", method="方法", budget="搜索预算 s", count="实例数", FR="可行率 %",
                  vehicles="平均车数", bks="最佳已知平均车数", distance="平均距离",
                  equal="同最佳已知车数例数", gap="同车数距离 Gap %", seconds="平均运行秒数"))
    sheet("VRPTW逐例", "经典原题。为车数和距离的同例比较提供原始终点。", d,
          dict(family="类别", case="实例", method="方法", feasible="可行", vehicles="车数",
               bks_vehicles="最佳已知车数", distance="距离", bks_distance="最佳已知距离",
               same_vehicle_distance_gap_pct="同车数距离 Gap %", seconds="实际用时 s"))


METRICS = [
    ("A", "目标函数值", "核心指标", "净效益 U 越高越好。经济损失 L 等于运输费、制冷费与品质折损价值之和，越低越好。"),
    ("A", "相对参考解差距", "核心指标、可证界、经典VRPTW", "同组外部最好参考 RPD = (L−参考L)/参考L。可证界差 = (上界U−所得U)/(满品质价值−所得U)。经典原题按车数优先规则。"),
    ("A", "严格可行率", "核心指标", "合法终点数÷计划运行数。Solomon 56 原例含9个有不可行证书的实例，方法层面同时给出可解集 47 例的口径。"),
    ("A", "总计算时间", "用时与收敛", "实际墙钟和公共准备分列。XLTW/Routific 主批共用准备；原始输入直计面板按原始输入任务计时。"),
    ("B", "总路径长度", "路线与冷链", "冷链公里计费；Routific 道路面板使用有向道路分钟，同时保留原几何计费公里。"),
    ("B", "使用车辆数", "路线与冷链、经典VRPTW", "合法终点的实际非空车辆。"),
    ("在线", "客户服务完成率", "静态计划覆盖率", "合法静态解覆盖全部订单。运营执行完成率、在线拒单率需要订单事件及执行日志。"),
    ("在线", "准时服务率", "静态计划准时率", "合法静态解的硬时窗计划准时率为100%。现场准点率需要实际服务时刻。"),
    ("在线", "平均决策延迟", "未测", "需要事件级输入、决策起止时刻。静态首次可行时间可在收敛表查看。"),
    ("在线", "P95 / P99 决策延迟", "未测", "静态运行墙钟 P95 和首可行 P95 已分列。"),
    ("在线", "决策超时率", "未测", "用时表给出静态墙钟超出标称预算占比，在线需按事件截止时刻统计。"),
    ("在线", "在线合法性违反次数", "未测", "需用在线环境审计未来信息、已执行段、承诺动作和车辆状态。"),
    ("冷链", "运输成本", "路线与冷链", "冻结里程费用。"),
    ("冷链", "制冷成本", "路线与冷链", "冻结制冷费用。"),
    ("冷链", "货损成本", "路线与冷链", "交付品质衰减造成的货值折损，单位 U。"),
    ("冷链", "惩罚成本 / 固定出车费 / 碳排放成本", "当前主目标未计入", "时间窗与全覆盖为硬约束。固定出车费敏感性见雅典报告。"),
    ("冷链", "货损率", "货值折损率可用", "货值折损÷满品质名义货值。实物货损重量及重量货损率缺数据。"),
    ("冷链", "交付新鲜度", "路线与冷链", "已复算面板提供按公斤加权品质、每次运行最低品质、客户品质P05。"),
    ("统计", "原始生成可行率", "统一口径缺测", "原始生成、修复和构造的阶段边界因方法而异。 Time-to-first 可作公共比较。"),
    ("统计", "修复触发率", "部分", "雅典四车恢复版按是否调用恢复计算。外部算法缺少按同一边界采集的记录。"),
    ("统计", "回退触发率", "统一口径缺测", "需要所有方法独立记录回退事件和分母。"),
    ("统计", "目标值标准差", "核心指标", "可行案例各自先对种子取均值，再计算跨案例样本标准差。"),
    ("统计", "95%置信区间", "外部配对", "对共同可行案例的配对差进行1万次重采样。共母例、共仓或少样本面板为描述性区间。"),
    ("统计", "胜／平／负", "外部配对", "实例内先平均种子，以 0.01 U 判断平局；相对每个外部方法分别报告。"),
    ("服务", "行驶、等待、总路线时间及总迟到", "路线与冷链", "三种时间分别报告，合计为车队级分钟，迟到为合法计划值。"),
    ("服务", "车辆装载率和单客户成本", "路线与冷链", "装载率用实际使用车辆总额定载重作分母；单客户成本为 L÷客户数。"),
    ("服务", "品质合格率", "路线与冷链", "合法静态计划中满足最低品质的客户占比。"),
    ("冷链", "温度超限、制冷能耗、碳排放和湿度", "未测", "现有产物提供制冷费与品质估计。缺少实测温度轨迹、能耗、排放和湿度。"),
    ("统计", "最差场景表现", "核心指标、外部配对", "最低已得U受订单面值影响，配对最差ΔU用于比较方法的最差相对表现。"),
    ("预算", "质量–时间、首次可行、停机", "用时与收敛", "固定墙钟里程碑给均值及可用例数。180秒与自适应面板各自保留。"),
    ("场景", "不同规模、几何、时窗、车队和交通", "核心指标、外部配对", "XLTW 100/500/1000，Solomon六类，Routific原车数上限，雅典多交通/车队。"),
    ("场景", "DoD / 有效DoD、到达分布及动态重规划", "未测", "当前主表为静态输入。在线重分配率、已承诺路线扰动和正DoD需要同一事件流。"),
    ("机制", "重构成功、改进率、平均改进、掩码比例", "部分", "当前外部表给可用的严格改进次数及首解/终解。统一重构事件口径缺失。"),
    ("基准", "标准CVRP", "同版对照缺测", "调研中的 HGS、LKH3、POMO、BQ-NCO、LEHD 和原版 MaskCO 属候选。历史任务有 POMO，但使用静态冷链而非标准CVRP。"),
    ("基准", "严格在线DVRP", "同版对照缺测", "Greedy Insertion、Rolling Horizon、Online ALNS/HGS/MaskCO 为调研候选方法。"),
]


def main():
    m, p, data, case = (load(name) for name in ("methods", "pairs", "normalized", "instance_means"))
    cost_std = case.groupby(list(ID), sort=False, as_index=False).total.std().rename(columns={"total": "std_loss"})
    m = m.merge(cost_std, on=list(ID))
    sums = [m, m[m.panel.str.startswith("历史外部档案")]]
    main_m = sums[0][~sums[0].panel.str.startswith("历史外部档案")].copy()
    info = data.groupby(list(ID), as_index=False, sort=False).agg(
        budget=("budget", "first"), certified=("certified", "sum"))
    stamps = [5, 15, 30, 45, 60]
    availability = case.groupby(list(ID), as_index=False, sort=False)[[f"U{t}" for t in stamps]].count()
    availability.rename(columns={f"U{t}":f"n{t}" for t in stamps}, inplace=True)
    main_m = main_m.merge(info, on=list(ID)).merge(availability, on=list(ID))
    main_m["FR_on_possible"] = 100*main_m.eligible / (main_m.runs-main_m.certified)
    main_m["repair_pct"] = 100*main_m.recovery
    main_m["plateau_pct"] = 100*main_m.plateau

    sol = data[data.panel.eq("冷链Solomon")].assign(scenario="六类合计")
    from collect import summarize
    sol_m, sol_pairs, sol_cases = summarize(sol.copy())
    sol_info = sol.groupby("method", as_index=False).agg(budget=("budget", "first"), certified=("certified", "sum"))
    sol_m = sol_m.merge(sol_info, on="method")
    sol_m["std_loss"] = sol_m.method.map(sol_cases.groupby("method").total.std())
    sol_m["FR_on_possible"] = 100*sol_m.eligible / (sol_m.runs-sol_m.certified)
    main_m = pd.concat([sol_m, main_m], ignore_index=True)
    p = pd.concat([sol_pairs, p], ignore_index=True)

    overview = []
    for n in (100, 500, 1000):
        q = p[(p.panel=="XLTW主批") & p.scenario.eq("XLTW") & p.n.astype(str).eq(str(n))]
        best = q.loc[q.delta.idxmin()]
        overview.append(["XLTW主批", str(n), best.ref, best.n_pairs, best.delta,
                         f"{best.wins}/{best.ties}/{best.losses}", "同期四项外部法中的最强对照"])
    for panel, scenario, ref, evidence in [
        ("冷链Solomon", "六类合计", "严格缓存 ALNS", "56个原始实例，47个共同可行"),
        ("冷链Solomon", "六类合计", "经济 OR-Tools", "56个原始实例，47个共同可行"),
        ("XLTW独立500客", "XLTW", "严格缓存 ALNS", "新增30个独立母例"),
        ("经济OR同核-main01", "Routific", "经济 OR-Tools", "Routific 百客，目标对齐复跑"),
        ("雅典运营", "mostlikely / K=6 / OR复跑", "经济 OR-Tools", "典型交通，原9日，6车上限"),
    ]:
        s = p[(p.panel==panel) & (p.scenario==scenario) & (p.ref==ref)]
        if len(s)==1:
            r=s.iloc[0]
            overview.append([panel, str(r.n), r.ref, r.n_pairs, r.delta, f"{r.wins}/{r.ties}/{r.losses}", evidence])
    sheet("总览", "严格静态冷链 · 冻结经济目标 · 2026-12-10。比较值高于0表示V2净效益更高。各试验批次独立使用。",
          [["实验面板", "客数", "外部对手", "共同可行例", "V2减外部 ΔU", "胜／平／负", "样本说明"], *overview],
          widths=[24, 10, 26, 14, 19, 16, 43])
    sheet("核心指标", "同一面板内筛选比较。平均净效益、成本、路线指标按可行实例等权，FR保留全部计划运行。", main_m,
          dict(ID, budget="标称预算 s", instances="实例数", runs="运行数", eligible="合法次数", FR="全样本FR %",
               certified="有证不可行次数", FR_on_possible="排除有证不可行后FR %", U="净效益 U", total="经济损失 U",
               reference_gap="相对同组外部参考RPD %", ref_gap_n="RPD例数", std_U="净效益标准差 U",
               std_loss="经济损失标准差 U", worst_U="最低净效益 U"))
    sheet("外部配对", "同面板共同可行实例；ΔU = V2 − 外部。正的降损百分比表示V2降低损失。配对单位为案例。", p,
          dict(PAIR_ID, n_pairs="共同可行例", delta="平均ΔU", median="中位ΔU", lower="95%区间下界 U",
               upper="95%区间上界 U", wins="V2胜", ties="平", losses="V2负", improvement="经济损失下降 %", worst="最差ΔU"))
    sheet("路线与冷链", "合法终点。品质为模型计算值，货值折损率以满品质名义货值为基数。空格表示此批没有同口径数据。", main_m,
          dict(ID, U_sample="合法得分实例数", total="经济损失 U", transport="运输费 U", cold="制冷费 U", quality="品质折损 U",
               quality_value_pct="货值折损率 %", km="距离 km", vehicles="使用车辆数", drive="行驶 min", duty="路线合计 min", wait="等待 min",
               load="平均载重利用率 %", max_kg="车队最大装载 kg", max_m3="车队最大装载 m³", cost_order="每客经济损失 U",
               weighted="货量加权品质 %", q05="客户品质 P05 %", min_quality="运行最低品质 %", service="计划覆盖率 %",
               on_time="计划准时率 %", tardiness="计划迟到 min", compliance="计划品质合格率 %"))
    sheet("用时与收敛", "静态墙钟分位数。异批准备时间口径见来源。里程碑为可用案例均值，附例数。超出预算指实际返回时间。",
          main_m, dict(ID, budget="标称预算 s", wall_n="墙钟样本数", wall="平均墙钟 s", wall_p95="墙钟P95 s",
                       wall_max="最长墙钟 s", wall_over_pct="返回超标称预算 %", setup="准备 s", first="首次可行 s",
                       first_p95="首可行P95 s", first_U="首可行净效益 U", best="终值首次到达 s", stop="停止 s",
                       improvements="严格改进次数", or_callback="采用OR候选次数", repair_pct="修复触发率 %",
                       plateau_pct="平台期停止比例 %",
                       **{key: label for t in stamps for key,label in [(f"U{t}", f"{t}秒净效益 U"), (f"n{t}",f"{t}秒有值例数")]}))
    sheet("可证界", "证书同原始实例和静态冷链设置。上界−所得值是最多可改进U，除以当前经济损失为损失最多可降比例。",
          certified_bounds(case), dict(ID, instances="例数", U="平均可行净效益 U", upper="平均净效益上界 U",
                                      gap_U="最多可再提高 U", gap_pct="平均损失最多可降 %", worst="最大损失可降比例 %"))
    classic()
    sheet("历史外部结果", "原团队历史外部方法同批结果。当前V2无该批配对。原归档按实例内种子平均。", sums[1],
          dict(ID, instances="实例数", runs="运行数", FR="可行率 %", U="净效益 U", total="经济损失 U",
               transport="运输费 U", cold="制冷费 U", quality="品质折损 U", km="距离 km", vehicles="使用车辆数",
               min_quality="运行最低品质 %", wall="平均墙钟 s", wall_p95="墙钟P95 s", std_U="净效益标准差 U", std_loss="经济损失标准差 U",
               worst_U="最低净效益 U", reference_gap="相对同组外部参考RPD %"))
    sheet("指标口径", "对应调研清单，并列原物流、机制与动态场景补充项。", 
          [["指标范围", "指标", "当前覆盖或表名", "定义与适用范围"], *METRICS], widths=[13, 39, 32, 97])
    sources = file(HERE/"sources.json")
    sources["经济OR同核-xltw1000"][1] += " OR-Tools八例均返回初始合法值，严格改进均为0。"
    sources["冷链Solomon"][1] += " 56个时窗情景共4种坐标布局，区间为已测情景描述。"
    for k, v in {
        "三规模 XLTW 官方主表": (R165/"前瞻验证明细.md", "8母例各取三档前缀，按规模分别比较。PyVRP-HGS使用内部代理目标。"),
        "经典VRPTW 3秒": (PROJECT/"round168_journal_development/classic_v2.json", "同目录classic_check.json为PyVRP。"),
        "小规模精确冷链": (PROJECT/"round168_journal_development/RESULTS.md", "10/15/20客诊断。精确方法给证书，无同批外部性能比较。"),
        "可证界": (R165/"bounds/fresh_gaps.csv", "同目录field_gaps.csv与fragments/gap100.csv提供场景上界。"),
        "严格在线适用范围": (ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md", "主任务是静态全信息冷链，在线实验字段留空。"),
        "对比端点明细": (HERE/"normalized.csv", "所有入表的逐运行提取。读取原始记录用collect.py。批次之间保留独立版本、场景和时间预算。"),
    }.items():
        sources[k] = [v[0].relative_to(ROOT).as_posix(), v[1]]
    sheet("来源", "路径以 MASKCO-Main 为根。实验面板内使用相同输入、硬约束和复算口径。", 
          [["实验面板", "项目相对路径", "数据口径"], *[[k, *v] for k,v in sources.items()]], widths=[32, 95, 83])
    for tab in SHEETS:
        for row in tab["rows"]:
            for i,x in enumerate(row):
                if isinstance(x, np.generic):
                    x=x.item()
                if isinstance(x, float) and not math.isfinite(x):
                    x=None
                row[i]=x
    (HERE/"workbook_data.json").write_text(json.dumps(SHEETS, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(f"{len(data)} individual results, {len(main_m)} current summaries, {len(sums[1])} archival summaries, {len(p)} paired rows")


if __name__ == "__main__":
    main()
