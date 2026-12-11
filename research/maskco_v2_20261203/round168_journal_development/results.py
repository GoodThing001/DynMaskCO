"""Reprice the archived raw routes and build the development summary."""
import gzip
import json
from statistics import mean
from time import perf_counter

from cold_solomon import eligible
from exact_panel import HERE, ProjectionTask, audit_source, panels, small_task


def result(path):
    if path.suffix==".gz":
        with gzip.open(path,"rt",encoding="utf-8") as stream:
            return json.load(stream)
    return json.loads(path.read_text(encoding="utf-8"))


def fmt(value,style=",.2f"):
    return format(value,style) if value is not None else "—"


def main():
    cases,screen=eligible()
    cold=[]
    checked=0
    for row in cases:
        audit=ProjectionTask(row)
        scores={"family":row["mother"],"case":row["case"]}
        for arm in ("V2","cached_ALNS","economic_OR-Tools"):
            record=result(HERE/"cold180_development"/f"{row['case']}_{arm}.json.gz")
            previous=-float("inf")
            previous_t=0.
            for event in record["history"]:
                value=audit.evaluate(event["routes"],audit=True)["net_benefit_U"]
                if abs(value-event["U"])>1e-6 or not previous_t<=event["elapsed_s"]<=60 or event["U"]<=previous:
                    raise ValueError(f"Invalid saved fleet for {row['case']}: {arm}")
                previous=event["U"]
                previous_t=event["elapsed_s"]
                checked+=1
            scores[arm]=previous if record["history"] else None
            if arm=="economic_OR-Tools":
                scores["OR_endpoints"]=len(record["history"])
        cold.append(scores)
    classic=result(HERE/"classic_check.json")
    c=classic["results"]
    good=[r for r in c if r["feasible"]]
    comparable=[r for r in good if r["vehicles"]==r["bks_vehicles"]]
    matched=[r for r in comparable if round(r["distance"],2)==r["bks_distance"]]
    exact=[result(f) for f in sorted((HERE/"small_exact").glob("*.json"))]
    mothers={row["case"]:(row,arrays) for row,arrays in panels()}
    for record in exact:
        row,arrays=mothers[record["case"].rsplit("_first",1)[0]]
        audit_source(small_task(row,arrays,record["n"],perf_counter(),0.),arrays,record)
    heat=[result(f) for f in sorted((HERE/"heat_development").glob("*.json.gz"))]
    lines=["# 投稿开发试验","",
           "## Solomon 百客","",
           f"冷链原件共 {len(screen)} 例。{sum(bool(r['singleton_failures']) for r in screen)} 例的单客直送已违反必要条件，"
           "其余按类别各取首个可行例运行 60 秒。以下为六个开发例。冻结 V1 同机复跑仍缺本地原 V1 的 Unix 原生库，"
           "故本轮没有可用的同预算 V1 差额。","",
           "| 类别 | 算例 | V2 U | 对缓存 ALNS ΔU | 对经济 OR-Tools ΔU | OR-Tools 接受状态 |",
           "|---|---|---:|---:|---:|---:|"]
    def cold_diff(row,arm):
        return fmt(row["V2"]-row[arm],"+,.2f") if row["V2"] is not None and row[arm] is not None else "—"
    for row in cold:
        lines.append(f"| {row['family']} | {row['case']} | {fmt(row['V2'])} | {cold_diff(row,'cached_ALNS')} | "
                     f"{cold_diff(row,'economic_OR-Tools')} | {row['OR_endpoints']} |")
    deltas=[r["V2"]-r["cached_ALNS"] for r in cold if r["V2"] is not None and r["cached_ALNS"] is not None]
    lines+=["",f"六例中 V2 对缓存 ALNS 的均值差为 {fmt(mean(deltas),'+,.2f')} U。"
             "经济 OR-Tools 在 c105 和 c205 上只提交初解，解释这两例时以缓存 ALNS 为主要参照。"]
    cv2=result(HERE/"classic_v2.json") if (HERE/"classic_v2.json").is_file() else None
    if cv2:
        match={r["case"]:r for r in cv2["results"]}
        v2_feasible=sum(r["feasible"] for r in match.values())
        v2_same=sum(r["vehicles"]==r["bks_vehicles"] and r["feasible"] for r in match.values())
        same_method=[(match[r["case"]],r) for r in good if match[r["case"]]["feasible"]
                     and match[r["case"]]["vehicles"]==r["vehicles"]]
        different=[(match[r["case"]],r) for r in good if match[r["case"]]["feasible"]
                   and match[r["case"]]["vehicles"]!=r["vehicles"]]
        lines+=["",f"以原题目标运行道路 V2 的经典适配，{v2_feasible}/56 个可行终点，"
                f"{v2_same} 个达到参考车数。与 PyVRP 比较时，V2 使用更少的车辆 "
                f"{sum(a['vehicles']<b['vehicles'] for a,b in different)} 例，更多 "
                f"{sum(a['vehicles']>b['vehicles'] for a,b in different)} 例。"
                f"{len(same_method)} 个双方同车数的原例上，V2 距离平均差 "
                f"{fmt(mean([a['distance']-b['distance'] for a,b in same_method]) if same_method else None,'+,.2f')}。"
                "这是短预算开发校准。[经典 V2 端点](classic_v2.json)"]
    lines+=["",f"按原题做 PyVRP {classic['version']} 校准。每例时间预算 {classic['budget_s']:.0f} 秒含建模。"
            f"双精度复算 {len(good)}/56 个可行终点，{len(comparable)} 个达到 SINTEF 参考车数，"
            f"其中 {len(matched)} 个达到同车数的两位小数参考距离。"
            "PyVRP 内层采用整数分辨率，原题输出的距离由原始坐标双精度重算。"
            "[经典原题端点](classic_check.json) · [56 例单客核对](solomon_screen.json)","",
            "## 同一目标下的精确参照","",
            "| 原始前缀 | 证书状态 | 净效益上界 U | 小尺寸 V2 U | 可证净效益差最多 U |",
            "|---|---|---:|---:|---:|"]
    proof=[r for r in exact if r["status"]=="PROVED_OPTIMAL"]
    timed=[r for r in exact if r["status"]=="TIME_LIMIT"]
    impossible=[r for r in exact if r["status"]=="PROVED_INFEASIBLE"]
    if len(exact)!=12 or len(heat)!=8 or len(c)!=56:
        raise ValueError("The registered development panel is incomplete")
    for r in exact:
        v=r["V2"]["U"] if r["V2"] else None
        ub=r.get("upper_U")
        lines.append(f"| {r['case']} | {r['status']} | {fmt(ub)} | {fmt(v)} | "
                     f"{fmt(max(0.,ub-v) if v is not None and ub is not None else None)} |")
    hits=sum(r.get("V2") is not None and abs(r["V2"]["U"]-r["upper_U"])<=1e-6 for r in proof)
    known=[(r["upper_U"]-r["V2"]["U"],r["nominal_U"]-r["upper_U"])
           for r in proof if r.get("V2") is not None]
    relative=[max(0.,gap)/min_loss*100 for gap,min_loss in known if min_loss>0]
    lines+=["",f"{len(proof)}/{len(exact)} 个前缀得到最优性证书，{len(impossible)} 例证实不可行，"
            f"{len(timed)} 例到达证书时限并保留有效上界。V2 在已证最优的前缀中有 {hits} 例达到最优。"
            f"在两者都有解的 {len(known)} 个前缀上，平均绝对差为 {fmt(mean([g for g,_ in known]) if known else None)} U，"
            f"最差为 {fmt(max([g for g,_ in known]) if known else None)} U，"
            f"相对最优等价损失的平均差 {fmt(mean(relative) if relative else None,'.3f')}%。"
            "小例 V2 复用严格经济与最近邻开局、车数恢复和经济精修。四个母例的不同长度共享订单。"
            "[小例证书与路线](small_exact/)","",
            "## 热图开发","",
            "| 母例前缀 | 开局短名单 | 首解 U | 60 秒 U | 热图新增槽位 | 新增槽位入选次数 | 热图秒数 |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for r in heat:
        s=r["screening"]
        lines.append(f"| {r['case']} | {r['arm']} | {fmt(r['first_fleet_U'])} | {fmt(r['terminal_U'])} | "
                     f"{s.get('learned_slots','—')} | {s.get('learned_wins','—')} | {fmt(s.get('heatmap_s'))} |")
    lines+=["","热图四臂沿用冻结权重、相同后续搜索和第二次最近邻开局，推理纳入 60 秒。"
            "这组结果用于评估是否值得冻结配方。独立三臂验证见第165轮。"
            "[热图原始轨迹](heat_development/) · [此前的三臂结果](../round165/heat100/RESULTS.md)","",
            f"六类冷链的 {checked:,} 个接受状态用原始实例逐线复算。"
            "[实验口径](PROTOCOL.md) · [冷链轨迹](cold180_development/)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
