"""Audit all accepted routes and summarize the complete four-method experiment."""
from collections import Counter
import csv
import gzip
import json
from statistics import mean, median

from full_panel import ARMS, HERE, SEED, ProjectionTask, audit, panel, screen


def load(case,arm,folder="full01"):
    with gzip.open(HERE/folder/f"{case}_{arm}.json.gz","rt",encoding="utf-8") as stream:
        return json.load(stream)


def csv_file(name,rows):
    with (HERE/name).open("w",encoding="utf-8",newline="") as dest:
        writer=csv.DictWriter(dest,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def number(x,spec=",.2f"):
    return "—" if x is None else format(x,spec)


def average(numbers):
    return mean(numbers) if numbers else None


def main():
    screen_rows=[]
    records=[]
    comparisons=[]
    states=0
    high_error=0.
    names=set()
    for row in panel():
        case=row["case"]
        task=ProjectionTask(row)
        failures=screen(task)
        screen_rows.append(dict(case=case,family=row["mother"],geometry=row["geometry"],
                                fold0_training=row["fold0_training"],fold0_validation=row["fold0_validation"],
                                singleton_failures=failures))
        fleet={}
        order=set()
        cpu=set()
        for arm in ARMS:
            rec=load(case,arm)
            expect=(case,row["mother"],arm,SEED,60)
            if tuple(rec[k] for k in ("case","family","arm","seed","budget_s"))!=expect:
                raise ValueError(f"Mismatched run identity for {case}/{arm}")
            history=rec["history"]
            status=("CERTIFIED_INFEASIBLE" if failures else "FEASIBLE" if history else "NO_FEASIBLE_INCUMBENT")
            if rec["status"]!=status or (failures and (history or failures!=rec["failures"])):
                raise ValueError(f"Mismatched feasibility evidence for {case}/{arm}")
            high_error=max(high_error,audit(task,history,60))
            states+=len(history)
            cpu.add(rec["cpu"])
            order.add(rec["order"])
            names.add(f"{case}_{arm}.json.gz")
            end=history[-1] if history else {}
            fleet[arm]=end.get("U")
            price=task.evaluate(end["routes"],audit=True) if end else {}
            records.append(dict(case=case,family=row["mother"],arm=arm,status=status,seed=SEED,
                                cpu=rec["cpu"],run_order=rec["order"],first_feasible_s=history[0]["elapsed_s"] if history else None,
                                selected_s=end.get("elapsed_s"),U=end.get("U"),n_improving=max(0,len(history)-1),
                                vehicles=len(end["routes"]) if end else None,
                                distance_km=price.get("distance_km"),
                                distance_cost_U=price["distance_km"]*row["config"]["money"]["distance_U_per_km"] if end else None,
                                quality_loss_U=price.get("quality_loss_value_U"),
                                refrigeration_cost_U=price.get("refrigeration_cost_U"),
                                wall_s=rec["wall_s"],geometry=row["geometry"],fold0_training=row["fold0_training"],
                                fold0_validation=row["fold0_validation"],or_cold_restart=rec.get("cold_restart"),
                                or_n_accepted=rec.get("accepted"),v1_forward_calls=rec.get("forwards")))
        if len(cpu)!=1 or order!={0,1,2,3}:
            raise ValueError(f"Run-order or processor mismatch in {case}")
        comparisons.append(dict(case=case,family=row["mother"],**fleet,**{
            f"V2_minus_{a}":fleet["V2"]-fleet[a] if fleet["V2"] is not None and fleet[a] is not None else None
            for a in ARMS if a!="V2"}))
    found={p.name for p in (HERE/"full01").glob("*.json.gz")}
    if names!=found:
        raise ValueError("Unexpected output slots")
    (HERE/"feasibility_certificates.json").write_text(json.dumps(screen_rows,indent=2),encoding="utf-8")
    csv_file("endpoints.csv",records)
    csv_file("by_instance.csv",comparisons)
    groups=[("全量",comparisons)]+[(name,[r for r in comparisons if r["family"]==name])
                                  for name in ("C1","C2","R1","R2","RC1","RC2")]
    lines=["# 冷链 Solomon 六类全量对照","",
           "原始 56 例，固定品质、费用及严格评价器。四法各 60 秒，同一实例的方法共享一个逻辑核。"
           "9 例满足不可行的单客证据，四法的可行率分母均包含这 9 例。"
           "均值差是在同题两法都可行的实例上算 V2 减参照，胜负平阈值为 0.01 U。"
           "[逐例结果](by_instance.csv) · [不可行证据和几何](feasibility_certificates.json) · [实验登记](PROTOCOL.md)","",
           "## 可行数与覆盖","",
           "| 类别 | 原例 | 证实不可行 | 冻结 V1 可行 | V2 可行 | 缓存 ALNS 可行 | 经济 OR-Tools 可行 |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for name,rs in groups:
        cert=sum(bool(r["singleton_failures"]) for r in screen_rows if name=="全量" or r["family"]==name)
        rates=[f"{sum(r[a] is not None for r in rs)}/{len(rs)}" for a in ARMS]
        lines.append(f"| {name} | {len(rs)} | {cert} | "+" | ".join(rates)+" |")
    lines+=["","## 共同可行例上的终值","",
            "| 类别 | 对照 | 共同可行 | V2 平均 U | 对照平均 U | V2 配对差 U | 胜 / 平 / 负 |",
            "|---|---|---:|---:|---:|---:|---:|"]
    effects=[]
    for name,rs in groups:
        for ref in ("V1","cached_ALNS","economic_OR-Tools"):
            paired=[r for r in rs if r[f"V2_minus_{ref}"] is not None]
            diff=[r[f"V2_minus_{ref}"] for r in paired]
            w=sum(d>.01 for d in diff)
            l=sum(d<-.01 for d in diff)
            t=len(diff)-w-l
            s=dict(family=name,reference=ref,n=len(paired),V2_U=average([r["V2"] for r in paired]),
                   ref_U=average([r[ref] for r in paired]),delta_U=average(diff),
                   median_delta_U=median(diff) if diff else None,wins=w,ties=t,losses=l)
            effects.append(s)
            lines.append(f"| {name} | {ref} | {s['n']} | {number(s['V2_U'])} | {number(s['ref_U'])} | "
                         f"{number(s['delta_U'],'+,.2f')} | {w} / {t} / {l} |")
    csv_file("by_family.csv",effects)
    lines+=["","## V1 优势保留与退步实例",""]
    for name,rs in groups[1:]:
        effect=next(r for r in effects if r["family"]==name and r["reference"]=="V1")
        diff=effect["delta_U"]
        verdict=("无可比终点" if diff is None else "类均值提升" if diff>.01 else "类均值退步" if diff<-.01 else "类均值持平")
        negative=[r for r in rs if r["V2_minus_V1"] is not None and r["V2_minus_V1"]<-.01]
        negative.sort(key=lambda r:r["V2_minus_V1"])
        text="、".join(f"{r['case']}（{r['V2_minus_V1']:+.2f} U）" for r in negative)
        lines.append(f"- **{name}，{verdict}。** "+(f"低于 V1 的实例为 {text}。" if negative else "共同可行例无退步。"))
    lines+=["","配对成本差按 V2 减 V1 计算。正值代表该项成本增加。","",
            "| 类别 | 里程费用差 U | 品质折损差 U | 制冷费用差 U | 用车数差 |",
            "|---|---:|---:|---:|---:|"]
    cost_fields=("distance_cost_U","quality_loss_U","refrigeration_cost_U","vehicles")
    endpoint={(r["case"],r["arm"]):r for r in records}
    for name,rs in groups:
        pairs=[(endpoint[r["case"],"V2"],endpoint[r["case"],"V1"])
               for r in rs if r["V2_minus_V1"] is not None]
        costs=[average([v2[k]-v1[k] for v2,v1 in pairs]) for k in cost_fields]
        delta=average([v2["U"]-v1["U"] for v2,v1 in pairs])
        if delta is not None and abs(sum(costs[:3])+delta)>1e-6:
            raise ValueError(f"Net benefit and its cost decomposition disagree in {name}")
        lines.append(f"| {name} | "+" | ".join(number(x,"+,.2f") for x in costs)+" |")
    lines+=["","## 运行和数据范围"]
    geom=Counter(row["geometry"] for row in screen_rows)
    reached=sum(r["status"]=="FEASIBLE" for r in records)
    active=sum(r["or_n_accepted"] is not None and r["or_n_accepted"]>0 for r in records)
    fallback=sum(r["or_cold_restart"] is True for r in records)
    maxima={a:max(r["wall_s"] for r in records if r["arm"]==a) for a in ARMS}
    train=sum(r["fold0_training"] for r in screen_rows)
    validation=sum(r["fold0_validation"] for r in screen_rows)
    lines+=["",f"完整面板保留 {len(records)} 条方法–实例记录，其中 {reached} 条有合法终点。"
            f"从原件独立复算 {states:,} 次接受车队，最大误差 {high_error:.3g} U。"
            f"冷链 Solomon 的 56 个时窗情景共有 {len(geom)} 个不同坐标组。"
            f"冻结 V1 的 fold0 数据角色中，训练 {train} 例，验证 {validation} 例。"
            "这些身份逐例保留，类内效应描述用于比较已有基准情景。"
            f"经济 OR-Tools 有 {active} 例进入求解器候选回调，{fallback} 例在温启动拒绝后尝试从零搜索。"
            "[逐运行时间和审计](endpoints.csv) · [各类配对明细](by_family.csv)",
            "","每次只计满 60 秒前通过复核的车队。函数最长返回时间含最后操作和收尾复算，为 "
            +"、".join(f"{arm} {elapsed:.2f} 秒" for arm,elapsed in maxima.items())+"。",
            "","按类的均值方向和胜负数同时报告。论文中的非劣主张还需要独立样本与事前冻结的业务界限。"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(len(records),states,high_error,flush=True)


if __name__=="__main__":
    main()
