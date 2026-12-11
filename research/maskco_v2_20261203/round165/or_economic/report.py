"""Replay the timed OR-Tools cold-chain comparison with the continuous strict scorer."""
import gzip
import json
from pathlib import Path
import sys
from functools import lru_cache
import math
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import solve


def integer_scorer(task,row):
    nodes=np.asarray(row["nodes"])
    km=np.asarray(task.ins["distance"])
    load=np.ceil(nodes[:,3]*1_000_000-1.e-8).astype(np.int64)
    cap=math.floor(task.c["routing"]["capacity_kg"]*1_000_000)
    transit=np.ceil(100*(km/task.c["routing"]["speed_km_per_min"]+nodes[:,6,None])-1.e-10).astype(np.int64)
    fare=np.rint(1.e7*km*task.c["money"]["distance_U_per_km"]).astype(np.int64)
    a=np.ceil(nodes[:,4]*100-1.e-8).astype(np.int64)
    b=np.floor(nodes[:,5]*100+1.e-8).astype(np.int64)
    weight=np.rint(1.e5*nodes[:,3]*task.model.price*task.model.rate).astype(np.int64)
    max_age=np.floor(100*((1-task.model.minimum)/task.model.rate-nodes[:,6])+1.e-8).astype(np.int64)
    cooling=round(task.model.cold*1.e5)
    const=task.model.price*task.model.rate*float(nodes[:,3]@nodes[:,6])
    nominal=task.model.price*sum(nodes[:,3])
    @lru_cache(maxsize=16000)
    def route_cost(route):
        after=0
        latest=b[0]
        if sum(load[k] for k in route)>cap:
            return None
        for i in reversed(route):
            latest=min(b[i],latest-transit[i,after])
            if latest<a[i]:
                return None
            after=i
        dep=latest-transit[0,after]
        if dep<a[0]:
            return None
        old,t,cost=0,dep,0
        for i in route:
            t=max(a[i],t+transit[old,i])
            if t>b[i] or t-dep>max_age[i]:
                return None
            cost+=fare[old,i]+weight[i]*(t-dep)
            old=i
        return int(cost+fare[old,0]+cooling*(t+transit[old,0]-dep))
    return route_cost,const,nominal


def main(n=100):
    folder=HERE/("main01" if n==100 else f"xltw{n}")
    panels=("fresh","field") if n==100 else ("fresh",)
    rows={r["case"]:(panel,r) for panel in panels
          for r in json.loads((HERE.parent/panel/"panel.json").read_text()) if r["N"]==n}
    records=[]
    for case,(panel,row) in rows.items():
        task=solve.trial.ProjectionTask(row)
        price,const,nominal=integer_scorer(task,row)
        for arm in ("V2","OR-Tools"):
            with gzip.open(folder/f"{case}_{arm}.json.gz","rt",encoding="utf-8") as f:
                a=json.load(f)
            if a["case"]!=case or a["arm"]!=arm or a["core"]!=[6 if n==100 else 2] or a["seed"]!=74151:
                raise ValueError(f"Unexpected paired run {case}, {arm}")
            history=a["history"]
            groups=[history]
            if a.get("restart_history"):
                groups.append(a["restart_history"])
            round_error=0.
            compared=0
            largest_schedule_gap=0.
            for events in groups:
                prev=-float("inf")
                for e in events:
                    evaluation=task.evaluate(tuple(tuple(r) for r in e["routes"]),audit=True)
                    if (e["elapsed_s"]>60 or abs(evaluation["net_benefit_U"]-e["U"])>1.e-6 or
                            e["U"]<prev-1.e-7):
                        raise ValueError(f"Unreproducible accepted fleet in {case}, {arm}")
                    if arm=="OR-Tools" and "integer_loss" in e:
                        costs=[price(tuple(z)) for z in e["routes"]]
                        if None in costs or sum(costs)>e["integer_loss"]:
                            raise ValueError("Stored integer assignment beats its optimal fixed-route schedule")
                        total=sum(costs)
                        compared+=1
                        largest_schedule_gap=max(largest_schedule_gap,(e["integer_loss"]-total)/1.e7)
                        round_error=max(round_error,abs(nominal-e["U"]-(total/1.e7+const)))
                    prev=e["U"]
            if abs(history[-1]["U"]-a["terminal_U"])>1.e-6:
                raise ValueError("Terminal fleet differs from the stored history")
            end=task.evaluate(tuple(tuple(r) for r in history[-1]["routes"]),audit=True)
            checkpoints={f"U{t}":next((e["U"] for e in reversed(history) if e["elapsed_s"]<=t),None)
                         for t in (15,30,45)}
            records.append(dict(panel=panel,source=row["source"],mother=row["mother"],case=case,arm=arm,
                core=a["core"][0],seed=a["seed"],initial_U=history[0]["U"],end_U=a["terminal_U"],wall_s=a["wall_s"],
                best_s=history[-1]["elapsed_s"],strict_improvements=len(history)-1,states=sum(len(x) for x in groups),
                quality_U=end["quality_loss_value_U"],distance_U=end["distance_km"]*task.c["money"]["distance_U_per_km"],
                cold_U=end["refrigeration_cost_U"],vehicles=end["used_vehicles"],**checkpoints,
                or_accepted=a.get("accepted"),or_initial_schedule=a.get("initial_assignment"),
                or_exact_integer_cost_checks=a.get("objectives_reconstructed"),setup_s=a.get("setup_s"),
                compared_integer_fleets=compared,largest_fixed_route_rounding_U=round_error,
                largest_integer_schedule_gap_U=largest_schedule_gap))
    a=pd.DataFrame(records)
    if len(a)!=2*len(rows):
        raise ValueError("Paired original instances are incomplete")
    a.to_csv(folder/"endpoints.csv",index=False)
    ranked=a.pivot(index=["panel","source","mother"],columns="arm",values="end_U")
    ranked["V2_minus_OR_U"]=ranked.V2-ranked["OR-Tools"]
    for metric in ("quality_U","distance_U","cold_U","vehicles","U30","U45"):
        piece=a.pivot(index=["panel","source","mother"],columns="arm",values=metric)
        ranked[metric]=piece["OR-Tools"]-piece.V2 if metric in ("quality_U","distance_U","cold_U") else piece.V2-piece["OR-Tools"]
    if (ranked[["quality_U","distance_U","cold_U"]].sum(axis=1)-ranked.V2_minus_OR_U).abs().max()>1.e-6:
        raise ValueError("Physical cost components fail to recover the paired net benefit")
    ranked.to_csv(folder/"paired.csv")
    oronly=a[a.arm=="OR-Tools"]
    lines=[f"# 直接计入货龄、里程与制冷的 {n} 客 OR-Tools 比较","",
           "从原始客户起计 60 秒，冻结 V2 与 OR-Tools 的同一母例使用同一逻辑核。OR-Tools 对绝对时窗与相对离仓货龄使用同步时钟。每次新低整数目标出现时，同时按原连续时间冷链目标重排并保留已获得的最好车队。","",
           "| 来源 | 母例 | V2 − OR-Tools ΔU [母例范围] | 胜/平/负 | OR-Tools 相对自身最近邻 ΔU | OR-Tools 有严格改善的母例 |",
           "|---|---:|---:|---:|---:|---:|"]
    effects=[]
    for panel,g in ranked.groupby(level=0):
        d=g.V2_minus_OR_U
        orpanel=oronly[oronly.panel==panel]
        gain=orpanel.end_U-orpanel.initial_U
        wins,ties,losses=int((d>.01).sum()),int((d.abs()<=.01).sum()),int((d<-.01).sum())
        effects.append(dict(panel=panel,N=n,mean=d.mean(),wins=wins,ties=ties,losses=losses,
                            or_gain_from_start=gain.mean(),or_improved=int((gain>.01).sum())))
        lines.append(f"| {'XLTW' if panel=='fresh' else 'Routific'} | {len(d)} | {d.mean():+,.2f} [{d.min():+,.2f}, {d.max():+,.2f}] | "
                     f"{wins}/{ties}/{losses} | {gain.mean():+,.2f} | {(gain>.01).sum()}/{len(d)} |")
    pd.DataFrame(effects).to_csv(folder/"effects.csv",index=False)
    lines+=["","| 来源 | 30 秒 V2 − OR ΔU | 45 秒 ΔU | 60 秒品质折损节省 U | 里程费节省 U | 制冷费节省 U | V2 多用车辆 |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for panel,g in ranked.groupby(level=0):
        pieces=g.mean(numeric_only=True)
        lines.append(f"| {'XLTW' if panel=='fresh' else 'Routific'} | {pieces.U30:+,.2f} | {pieces.U45:+,.2f} | "
                     f"{pieces.quality_U:+,.2f} | {pieces.distance_U:+,.2f} | {pieces.cold_U:+,.2f} | {pieces.vehicles:+.2f} |")
    compared=int(oronly.compared_integer_fleets.sum())
    if compared:
        rounding=(f"另把 {compared:,} 个改善车队按整数模型的最晚可行离仓时刻重新排程，"
                  f"其相对连续模型的最大净效益偏差为 {oronly.largest_fixed_route_rounding_U.max():.3f} U。")
    else:
        rounding="所有母例在 60 秒结束时均返回预先提供的严格可行最近邻车队，未取得可用于估计舍入误差的整数模型改善车队。"
    checks=int(oronly.or_exact_integer_cost_checks.sum())
    agreement=(f"有 {checks:,} 个刷新整数目标记录的时间安排可逐项重算，距离、全车制冷和货量加权货龄三项之和与求解器目标一致。"
               if checks else "")
    lines+=["",f"在 {len(oronly)} 个母例中，OR-Tools 共接受 {int(oronly.or_accepted.sum()):,} 个整数模型车队。"
            f"{agreement}该臂建模与装入初始时刻表的中位时间 {oronly.setup_s.median():.2f} 秒。两臂共复核 {a.states.sum():,} 个保存状态。"
            f"{rounding}","",
            "同一区组中以新种子 74151 重跑 V2，单列本机实验。其他外部方法和主方法的四方法检验使用各自已登记的运行。OR-Tools 的计时、时间窗与需求作保守整数化，主终点为原连续模型下的净效益。","",
            f"[试验范围与求解器参数](PROTOCOL.md) · [执行入口](compare.py) · [逐母例差额]({folder.name}/paired.csv) · [各端点与运行时长]({folder.name}/endpoints.csv)"]
    dest=HERE/("RESULTS.md" if n==100 else f"RESULTS_{n}.md")
    dest.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(pd.DataFrame(effects).to_string(index=False))


if __name__=="__main__":
    main(int(sys.argv[1]) if len(sys.argv)>1 else 100)
