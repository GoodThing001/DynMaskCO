"""Reprice saved vehicle sequences from the original Athens spreadsheets, then pair by day."""
import gzip
import json
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

import pandas as pd

HERE=Path(__file__).resolve().parent
runner_spec=spec_from_file_location("fleet_repair_runner",HERE/"run.py")
runner=module_from_spec(runner_spec)
runner_spec.loader.exec_module(runner)
ATHENS,SEEDS,FIRST_SEEDS,solve=runner.ATHENS,runner.SEEDS,runner.FIRST_SEEDS,runner.solve

AuditDay=solve.load_module("athens_independent_replay",ATHENS/"report.py").AuditDay


def endpoint(path,audit,day,seed,version):
    with gzip.open(path,"rt",encoding="utf-8") as handle:
        run=json.load(handle)
    if (run["day"],run["seed"],run["version"],run["K"],run["budget_s"],run["traffic"],run["N"]) != (
            day,seed,version,4,60,"mostlikely",len(audit.ids)):
        raise ValueError(f"Incorrect endpoint identity in {path}")
    events=run["history"]
    latest,best_u=0.,-float("inf")
    max_error=0.
    for event in events:
        verified=audit.fleet("mostlikely",4,event["routes"])
        if (not verified["complete"] or verified["vehicles"]!=event["used_vehicles"]
                or not latest<=event["elapsed_s"]<=60 or event["U"]<=best_u):
            raise ValueError(f"Ineligible incumbent in {path}")
        max_error=max(max_error,abs(verified["U"]-event["U"]))
        if max_error>1.e-6:
            raise ValueError(f"Net benefit does not agree with the original orders and road matrices in {path}")
        latest,best_u=event["elapsed_s"],verified["U"]
    first=events[0] if events else {}
    end=events[-1] if events else {}
    openings=run["openings"]
    return dict(day=day,seed=seed,version=version,cpu=run["cpu"],order=run["order"],feasible=bool(events),
                nearest_vehicles=openings[0]["vehicles"],economic_vehicles=openings[1]["vehicles"],
                initial_vehicles=run["start_vehicles"],recovery_attempts=run["recovery_attempts"],
                first_s=first.get("elapsed_s"),first_U=first.get("U"),terminal_U=end.get("U"),
                vehicles=end.get("used_vehicles"),km=end.get("distance_km"),wall_s=run["wall_s"],
                states=len(events),max_error_U=max_error)


def number(value,spec=",.2f"):
    return format(value,spec) if pd.notna(value) else "—"


def main():
    rows=[]
    initial_rows=[]
    for day in range(1,10):
        audit=AuditDay(day)
        for folder,seeds,dest in (("paired01",FIRST_SEEDS,initial_rows),("paired_final",SEEDS,rows)):
            for seed in seeds:
                for version in ("before","after"):
                    name=f"d{day}_{seed}_{version}.json.gz"
                    dest.append(endpoint(HERE/folder/name,audit,day,seed,version))
        if day==9:
            preliminary=endpoint(HERE/"day9_check/d9_74309_after.json.gz",audit,9,74309,"after")
            gate=endpoint(HERE/"day9_final/d9_74319_after.json.gz",audit,9,74319,"after")
            regression=endpoint(HERE/"day9_final/d9_74311_after.json.gz",audit,9,74311,"after")
    initial_table=pd.DataFrame(initial_rows)
    initial_table.to_csv(HERE/"elimination_endpoints.csv",index=False)
    runs=pd.DataFrame(rows)
    runs.to_csv(HERE/"endpoints.csv",index=False)
    groups=runs.groupby(["day","seed"])
    if not ((groups.cpu.nunique()==1)&(groups.order.nunique()==2)).all():
        raise ValueError("Day and seed were not matched on CPU and order")
    days=[]
    for day,group in runs.groupby("day"):
        entry={"day":day}
        for version,arm in group.groupby("version"):
            entry[version+"_valid"]=int(arm.feasible.sum())
            entry[version+"_U"]=arm.terminal_U.mean() if arm.feasible.all() else None
        entry["paired_delta_U"]=(entry["after_U"]-entry["before_U"]
                                 if entry["before_U"] is not None and entry["after_U"] is not None else None)
        days.append(entry)
    daily=pd.DataFrame(days).set_index("day")
    daily.to_csv(HERE/"daily.csv")
    common=daily.dropna(subset=["paired_delta_U"])
    paired=runs[runs.day.isin(common.index)].pivot(index=["day","seed"],columns="version",values="terminal_U")
    equal=int(((paired.after-paired.before).abs()<1.e-6).sum())
    valid=runs.groupby("version").feasible.sum()
    n=len(runs)//2
    before_days=(daily.before_valid==len(SEEDS)).sum()
    after_days=(daily.after_valid==len(SEEDS)).sum()
    gain=common.paired_delta_U.mean()
    ok9=runs[(runs.day==9)&(runs.version=="after")]
    recovery=runs[(runs.version=="after")&(runs.recovery_attempts>0)]
    lines=["# 雅典四车初解恢复","",
           f"九日典型交通、每次 60 秒，完整可行率从 **{valid['before']}/{n}** 提高到 **{valid['after']}/{n}**，"
           f"增加 **{100*(valid['after']-valid['before'])/n:.2f} 个百分点**。按同一天两颗种子均成功计，"
           f"覆盖从 {before_days}/9 天提高到 {after_days}/9 天。双方都成功的 {len(common)} 天，"
           f"日均净效益从 {number(common.before_U.mean())} 到 {number(common.after_U.mean())} U，"
           f"配对变化 **{number(gain,'+,.2f')} U（{number(100*gain/common.before_U.mean(),'+.3f')}%）**。","",
           "## 第 9 天的独立验证","",
           f"84 单。在种子 {gate['seed']} 的单独验证中，最近邻和经济构造分别用了 "
           f"{gate['nearest_vehicles']}、{gate['economic_vehicles']} 辆。新版第 {gate['first_s']:.3f} 秒提交首个"
           f"四车解，净效益 {gate['first_U']:,.2f} U。60 秒截止时为 **{gate['terminal_U']:,.2f} U**。"
           "输入只有原始订单、道路矩阵与冻结参数。验证单独计数。","",
           "| 批次 | 种子 | 首个四车解 s | 首解 U | 终值 U | 终值道路 km |",
           "|---|---:|---:|---:|---:|---:|"]
    for label,row in [("新种子验证",gate),("已知困难种子",regression)]+[("九日对照",r) for r in ok9.to_dict("records")]:
        lines.append(f"| {label} | {row['seed']} | {number(row['first_s'],'.3f')} | {number(row['first_U'])} | "
                     f"{number(row['terminal_U'])} | {number(row['km'])} |")
    lines+=["","## 九日同核对照","",
            "每个日–种子区组改前、改后读取相同输入，按预定随机顺序使用同一逻辑核，种子为 74201 与 74321。"
            "所有开局、车数修复与后续精修共享 60 秒。逐日先平均种子，再对完整配对日等权汇总。","",
            "| 日 | 改前可行/2 | 改后可行/2 | 改前净效益 U | 改后净效益 U | 配对 ΔU |",
            "|---:|---:|---:|---:|---:|---:|"]
    for day,r in daily.iterrows():
        lines.append(f"| {day} | {r.before_valid:.0f} | {r.after_valid:.0f} | {number(r.before_U)} | "
                     f"{number(r.after_U)} | {number(r.paired_delta_U,'+,.2f')} |")
    if after_days==9:
        lines+=["",f"新版完整九天的日均车队净效益为 {number(daily.after_U.mean())} U。"]
    lines+=["",f"第 9 天改后的两种子均值为 {number(daily.loc[9,'after_U'])} U。缺少可行终点的运行没有可比较的净效益，"
            "九天全覆盖的改前均值及其差额无定义。","",
            f"九日对照中新恢复步骤触发 {len(recovery)}/{n} 次，涉及的日期为 "
            f"{'、'.join(str(d) for d in sorted(recovery.day.unique()))}。"
            f"共同可行日的 {len(paired)} 个同种子区组中，有 {equal} 个终值差小于 0.000001 U。"
            "未触发时，两版执行相同的构造与精修，固定墙钟内完成的搜索量可随运行负载波动。","",
            "## 实现与证据范围","",
            "两种初解都超限时，先沿用原整线消除。若仍超限，交替使用两种恢复操作。一种从固定的四辆空车开始，"
            "优先安排时窗最紧的客户，如无位置则尝试挪动一个已排客户。另一种清空一条路线，并释放若干其他路线上的客户，"
            "在少一辆车的限制下严格重插。完整车队经逐线检查后采用。"
            "仍然超限就继续尝试，达到车数要求后将余下时间用于原经济精修。合法开局直接沿用原精修。","",
            f"最终九日对照共有 {int(runs.states.sum()):,} 个接受状态，两次单例验证另有 {gate['states']+regression['states']} 个。"
            f"从原工作簿独立核对覆盖、车数、载重、体积、服务时窗、品质、回仓和净效益，最大目标误差 "
            f"{max(gate['max_error_U'],regression['max_error_U'],runs.max_error_U.max()):.3g} U。"
            "第 9 天是已知故障例。九天来自同一家运营商，车型、车数上限和经济费率均沿用第166轮研究情景。","",
            "单用整线消除与随机重插的对照，在第 9 天单例种子 74309 的 "
            f"{preliminary['first_s']:.2f} 秒得到四车解，另两颗配对种子成功 "
            f"{int(initial_table[(initial_table.version=='after') & (initial_table.day==9)].feasible.sum())}/2 次。"
            "[整线修复对照](elimination_endpoints.csv) · [该批原始输出](paired01/)","",
            "[最终实验登记](FIXED_FLEET_PROTOCOL.md) · [逐运行结果](endpoints.csv) · [逐日配对](daily.csv) · "
            "[单例轨迹](day9_final/) · [配对轨迹](paired_final/) · [求解入口](run.py) · [原始订单](https://zenodo.org/records/15310106)","",
            "在项目根目录依次运行：","",
            "```powershell","$r = 'research/maskco_v2_20261203/round167_fleet_repair'",
            'python -B -X utf8 "$r/run.py" day9 --recipe eliminate','python -B -X utf8 "$r/run.py" paired --recipe eliminate',
            'python -B -X utf8 "$r/run.py" day9 --seed 74311','python -B -X utf8 "$r/run.py" day9 --seed 74319',
            'python -B -X utf8 "$r/run.py" paired',
            'python -B -X utf8 "$r/summarize.py"',"```","",
            "已有逐运行文件可直接复算。重新实跑可给求解命令加 `--output` 指向空目录。"
            "通用道路限车求解和雅典主比较均默认启用新版恢复。"
            "[共享车数恢复实现](../round165/road/cap_run.py) · [雅典入口](../round166_athens/benchmark.py)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(daily.to_string(),gate["first_s"],gate["terminal_U"],"mean change",gain,flush=True)


if __name__=="__main__":
    main()
