"""Audit complete submitted fleets against original spreadsheets and aggregate by operating day."""
from functools import lru_cache
import gzip
from io import BytesIO
import json
import math
from zipfile import ZipFile

import numpy as np
import pandas as pd

from data import ARCHIVE,CONFIG,HERE,PAYLOAD_KG,VOLUME_M3


class AuditDay:
    def __init__(self,day,capacity_kg=PAYLOAD_KG,volume_m3=VOLUME_M3):
        self.capacity_kg,self.volume_m3=capacity_kg,volume_m3
        config=json.loads(CONFIG.read_text(encoding="utf-8"))
        q=config["quality"]
        p=q["profiles"]["main_Product1"]
        self.rate=60*p["k_ref_per_s"]*math.exp(-p["Ea_J_per_mol"]/q["R_J_per_mol_K"]*(1/q["T_cabin_K"]-1/q["T_ref_K"]))
        self.price=config["money"]["reference_value_U_per_kg"]
        self.km_fee=config["money"]["distance_U_per_km"]
        self.cold=config["money"]["refrigeration"]["cost_U_per_vehicle_min"]
        with ZipFile(ARCHIVE) as z:
            def sheet(path,**kw):
                return pd.read_excel(BytesIO(z.read(path)),**kw)
            order=sheet("orders/orders.xlsx",sheet_name=f"Day {day}").dropna(subset=["NODE_ID"]).set_index("NODE_ID")
            self.ids=sorted(order.index.astype(int))
            keys=[0,*self.ids]
            order=order.reindex(keys)
            order.loc[0,["WEIGHT","VOLUME","EAT","LAT","SERVICE_TIME"]]=[0,0,0,480,0]
            self.kg,self.vol,self.a,self.b,self.service=order[["WEIGHT","VOLUME","EAT","LAT","SERVICE_TIME"]].to_numpy(float).T
            self.clock={}
            for tag in ("distance_matrix","optimistic","mostlikely","pessimistic"):
                name=tag if tag=="distance_matrix" else f"time_matrix_{tag}"
                arr=sheet(f"time_and_distance_matrices/day_{day}/{name}_{day}.xlsx",index_col=0)
                values=arr.loc[keys,keys].to_numpy(float)
                if tag=="distance_matrix":
                    self.distance=values
                else:
                    self.clock[tag]=values
        self.route=lru_cache(maxsize=65000)(self.route_detail)

    def route_detail(self,traffic,route):
        path=(0,*route,0)
        arr=self.clock[traffic]
        mass=sum(self.kg[i] for i in route)
        vol=sum(self.vol[i] for i in route)
        if mass>self.capacity_kg+1.e-7 or vol>self.volume_m3+1.e-7:
            return "capacity",None
        # Prefix lengths exclude waiting. The tightest latest visit or return bounds departure.
        prefix=0.
        departure=480.
        km=0.
        for i,j in zip(path,path[1:]):
            prefix+=self.service[i]+arr[i,j]
            km+=self.distance[i,j]
            departure=min(departure,self.b[j]-prefix)
        if departure < -1.e-7:
            return "time",None
        t=departure
        loss=0.
        min_quality=1.
        for i,j in zip(path,path[1:]):
            t=max(self.a[j],t+self.service[i]+arr[i,j])
            if t>self.b[j]+1.e-7:
                return "time",None
            if j:
                quality=1.-self.rate*(t+self.service[j]-departure)
                if quality<.8-1.e-7:
                    return "quality",None
                min_quality=min(min_quality,quality)
                loss+=self.price*self.kg[j]*(1.-quality)
        duration=t-departure
        return None,(km,loss,self.cold*duration,mass,vol,duration,min_quality)

    def fleet(self,traffic,limit,routes):
        if not routes or any(not r for r in routes) or sorted(i for r in routes for i in r)!=self.ids:
            raise ValueError("Coverage mismatch against the source order identifiers")
        values=[self.route(traffic,tuple(r)) for r in routes]
        invalid=sum(reason is not None for reason,_ in values)
        diagnostics=dict(vehicles=len(routes),invalid_routes=invalid,
                         time_failures=sum(reason=="time" for reason,_ in values),
                         quality_failures=sum(reason=="quality" for reason,_ in values),
                         complete=len(routes)<=limit and invalid==0)
        if not diagnostics["complete"]:
            return diagnostics
        km,quality,cold,kg,volume,minutes,retained=zip(*(v for _,v in values))
        return diagnostics|dict(U=self.kg.sum()*self.price-self.km_fee*sum(km)-sum(quality)-sum(cold),
                                km=sum(km),quality_loss=sum(quality),cold=sum(cold),max_kg=max(kg),
                                max_m3=max(volume),route_minutes=sum(minutes),min_quality=min(retained))


def read_endpoints(complete):
    rows,transfer,source=[],[],[]
    states=0
    maxerr=0.
    for day in range(1,10):
        obj=AuditDay(day)
        source.append(dict(day=day,orders=len(obj.ids),kg=obj.kg.sum(),m3=obj.vol.sum()))
        for batch in ("paired01","or01"):
            for file in sorted((HERE/batch).glob(f"d{day}_*.json.gz")):
                with gzip.open(file,"rt",encoding="utf-8") as stream:
                    rec=json.load(stream)
                k,traffic=rec["K"],rec["traffic"]
                key=dict(batch=batch,day=day,traffic=traffic,K=k,seed=rec["seed"],arm=rec["arm"],cpu=rec["cpu"],
                         order=rec["order"],N=rec["N"])
                if rec["case"]!=f"athens_day_{day}" or rec["day"]!=day or rec["N"]!=len(obj.ids) or rec["budget_s"]!=60:
                    raise ValueError(f"Endpoint identity mismatch in {file}")
                best=dict(complete=False)
                prev_t,prev_u=0.,-np.inf
                u45=np.nan
                for event in rec["history"]:
                    best=obj.fleet(traffic,k,event["routes"])
                    err=abs(best["U"]-event["U"]) if best["complete"] else np.inf
                    if err>1.e-6 or not prev_t<=event["elapsed_s"]<=60 or not prev_u<event["U"]:
                        raise ValueError(f"Route, objective or eligibility mismatch in {file}")
                    prev_t,prev_u=event["elapsed_s"],event["U"]
                    if prev_t<=45:
                        u45=prev_u
                    maxerr=max(err,maxerr)
                    states+=1
                first=rec["history"][0] if rec["history"] else {}
                least=rec.get("least_vehicles") or {}
                if not first and least:
                    relaxed=obj.fleet(traffic,len(least["routes"]),least["routes"])
                    if not relaxed["complete"] or abs(relaxed["U"]-least["U"])>1e-6:
                        raise ValueError(f"Unconfirmed fleet count with relaxed K in {file}")
                rows.append(key|best|dict(U45=u45,first_legal_U=first.get("U"),first_legal_s=first.get("elapsed_s"),
                                          last_gain_s=prev_t if first else np.nan,
                                          least_seen_vehicles=least.get("used_vehicles"),
                                          selected_opening_U_before_fleet_cap=rec.get("start_U"),wall_s=rec["wall_s"],
                                          accepted=len(rec["history"]),or_accepts=rec.get("accepted"),
                                          initial_vehicles=rec.get("start_vehicles"),openings=rec.get("start_selected")))
                if batch=="paired01" and k==6:
                    alternatives=("optimistic","pessimistic") if traffic=="mostlikely" else ("optimistic","mostlikely")
                    for alt in alternatives:
                        result=(obj.fleet(alt,k,rec["history"][-1]["routes"]) if rec["history"] else dict(complete=False))
                        transfer.append(key|dict(replay=alt,original_complete=best["complete"])|result)
    a=pd.DataFrame(rows)
    if complete:
        required={(day,k,t,s,m,"paired01") for day in range(1,10)
                  for k,t,seeds in ((6,"mostlikely",(74201,74202)),(4,"mostlikely",(74201,)),
                                    (8,"mostlikely",(74201,)),(6,"pessimistic",(74201,)))
                  for s in seeds for m in ("V2","cached_ALNS")}
        required.update((day,6,"mostlikely",74203,m,"or01") for day in range(1,10) for m in ("V2","OR-Tools"))
        found=list(a[["day","K","traffic","seed","arm","batch"]].itertuples(index=False,name=None))
        if len(found)!=len(required) or set(found)!=required:
            raise ValueError(f"Only {len(found)} of {len(required)} distinct registered endpoint slots")
        pairs=a.groupby(["day","K","traffic","seed","batch"])
        if not ((pairs.size()==2)&(pairs.cpu.nunique()==1)&(pairs.order.nunique()==2)).all():
            raise ValueError("Incomplete method pairing or core mismatch")
    return a,pd.DataFrame(transfer),pd.DataFrame(source),dict(states=states,max_error_U=maxerr,endpoints=len(a))


def summarize(a):
    output=[]
    days=[]
    for (batch,traffic,k),group in a.groupby(["batch","traffic","K"]):
        ref="OR-Tools" if batch=="or01" else "cached_ALNS"
        good=group.groupby("day").complete.all()
        for d,g in group.groupby("day"):
            arms=g.groupby("arm")
            row=dict(batch=batch,traffic=traffic,K=k,day=d,V2_valid=int(arms.complete.sum()["V2"]),
                     ref_valid=int(arms.complete.sum()[ref]),seeds=g.seed.nunique(),ref=ref)
            if good.loc[d]:
                for metric in ("U","km","quality_loss","cold","vehicles","route_minutes","U45"):
                    means=arms[metric].mean()
                    row[metric]=means["V2"]-means[ref]
                row["V2_U"]=arms.U.mean()["V2"]
                row["ref_U"]=arms.U.mean()[ref]
                row["dispatch_break_even_U"]=row["U"]/row["vehicles"] if row["vehicles"] else np.nan
            days.append(row)
        pairs=pd.DataFrame([x for x in days if (x["batch"],x["traffic"],x["K"])==(batch,traffic,k) and "U" in x])
        def effect(name):
            return pairs[name].mean() if len(pairs) else np.nan
        diff=pairs["U"] if len(pairs) else pd.Series(dtype=float)
        arms=group.groupby("arm")
        output.append(dict(batch=batch,traffic=traffic,K=k,reference=ref,per_arm=int(arms.size()["V2"]),
                           v2_complete=int(arms.complete.sum()["V2"]),ref_complete=int(arms.complete.sum()[ref]),
                           paired_days=len(pairs),v2_U=effect("V2_U"),ref_U=effect("ref_U"),
                           gain=effect("U"),km=effect("km"),quality=effect("quality_loss"),
                           cold=effect("cold"),vehicles=effect("vehicles"),wins=int((diff>.01).sum()),
                           ties=int((diff.abs()<=.01).sum()),losses=int((diff<-.01).sum())))
    return pd.DataFrame(output),pd.DataFrame(days)


def find_loading_witness(day,traffic,limit):
    """Find a saved full fleet satisfying a smaller cap on the identical orders and clock."""
    best=None
    for batch in ("or01","paired01"):
        for path in sorted((HERE/batch).glob(f"d{day}_{traffic}_k*.json.gz")):
            with gzip.open(path,"rt",encoding="utf-8") as stream:
                run=json.load(stream)
            if run["K"]<=limit:
                continue
            for event in run["history"]:
                if len(event["routes"])<=limit and (best is None or event["U"]>best["U"]):
                    best=dict(day=day,traffic=traffic,checked_K=limit,source_K=run["K"],arm=run["arm"],
                              seed=run["seed"],raw=str(path.relative_to(HERE).as_posix()),**event)
    if best is not None:
        check=AuditDay(day).fleet(traffic,limit,best["routes"])
        if not check["complete"] or abs(check["U"]-best["U"])>1.e-6:
            raise ValueError("Candidate from a larger fleet cap fails the original lower cap")
        best["independent_check"]=check
    return best


def write_report():
    a,replays,source,audit=read_endpoints(True)
    effects,days=summarize(a)
    for name,table in (("endpoints",a),("scenario_effects",effects),("daily_effects",days),
                       ("traffic_transfer",replays),("source_days",source)):
        table.to_csv(HERE/f"{name}.csv",index=False)
    (HERE/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf-8")
    rules=effects.set_index(["batch","traffic","K"])
    main=rules.loc["paired01","mostlikely",6]
    external=rules.loc["or01","mostlikely",6]
    primary=a[(a.batch=="paired01")&(a.traffic=="mostlikely")&(a.K==6)]
    focal=days[(days.batch=="paired01")&(days.traffic=="mostlikely")&(days.K==6)].set_index("day")
    second=days[days.batch=="or01"].set_index("day")
    congested=replays[(replays.traffic=="pessimistic")&(replays.replay=="mostlikely")].copy()
    typical=primary[primary.seed==74201][["day","arm","complete","U"]].rename(
        columns={"U":"optimized_typical_U","complete":"optimized_typical_complete"})
    congested=congested.merge(typical,on=["day","arm"],validate="one_to_one")
    all_traffic=replays[replays.traffic=="pessimistic"].groupby(["day","arm"]).complete.all()
    congested["all_three_feasible"]=[all_traffic.loc[r.day,r.arm] for r in congested.itertuples()]
    congested["typical_U_cost"]=congested.optimized_typical_U-congested.U
    congested.to_csv(HERE/"congestion_tradeoff.csv",index=False)
    def number(v,fmt="+,.2f"):
        return format(v,fmt) if pd.notna(v) else "—"
    lines=["# 雅典药品配送九日同预算比较","",
           f"一家独立于 Routific 的希腊第三方物流商，九天共 {source.orders.sum()} 个原始订单。"
           f"模拟六辆冷藏车、典型交通、60 秒时，V2 对缓存 ALNS 的配对日均净效益差为 **{number(main.gain)} U**"
           f"（{int(main.paired_days)} 个双种子完整配对日，{main.wins:.0f} 胜、{main.ties:.0f} 平、{main.losses:.0f} 负）。"
           f"另一颗种子在同一核分别重跑 V2 与目标对齐的 OR-Tools，V2 日均差 **{number(external.gain)} U**"
           f"（{external.wins:.0f} 胜、{external.ties:.0f} 平、{external.losses:.0f} 负）。","",
           "## 原始来源与情景参数","",
           "订单的公斤、体积来自真实运营系统，服务分钟和收货时窗由作者按收货方类别整理，道路公里和三档行驶分钟来自交通 API。"
           "数字工作簿来自数据论文引用的 Zenodo v2，v3 发布页列出的 data.zip 与本地原件相同。"
           "该面板保持配送日原貌，规模为 63–84 单，覆盖订单 687.6–1,880.5 kg/日。"
           "[数据论文](https://doi.org/10.1016/j.dib.2025.111762) · [Zenodo v2](https://zenodo.org/records/15310106) · [Zenodo v3](https://zenodo.org/records/15672291) · [逐日汇总](source_days.csv)","",
           "车辆取市售冷藏 Renault Trafic 的 745 kg 和 3.65 m³。08:00–16:00 班次、4/6/8 辆可用车、每车一趟和项目冻结的品质、货值、制冷及里程参数均属于情景。"
           "作者后续论文报告，优化方案在九天中的四天比原排班多启用一辆既有车。其公开摘要给出汇总变化。本表的各算法车队均从原始订单生成。"
           "[车型规格](https://www.lecapitaine.com/en-gb/refrigerated-vehicles/vans) · [作者运营案例](https://doi.org/10.3389/ffutr.2026.1987703) · [实验登记](PROTOCOL.md)","",
           "## 60 秒完整车队与净效益","",
           "| 交通 | 可用车 | 对照 | V2 可行/运行 | 对照可行/运行 | 完整配对日 | V2 − 对照 U | 胜/平/负 |",
           "|---|---:|---|---:|---:|---:|---:|---:|"]
    for key in (("paired01","mostlikely",6),("or01","mostlikely",6),("paired01","mostlikely",4),
                ("paired01","mostlikely",8),("paired01","pessimistic",6)):
        r=rules.loc[key]
        lines.append(f"| {'典型' if key[1]=='mostlikely' else '悲观'} | {key[2]} | {r.reference} | "
                     f"{r.v2_complete:.0f}/{r.per_arm:.0f} | {r.ref_complete:.0f}/{r.per_arm:.0f} | {r.paired_days:.0f}/9 | "
                     f"{number(r.gain)} | {r.wins:.0f}/{r.ties:.0f}/{r.losses:.0f} |")
    lines+=["","模型净效益为品质折算货值减去公里及制冷费用。每个配送日等权，先平均同日两颗种子。"
            "典型六车主比较以外各组为单种子。45 秒快照和每次运行时长在逐端点表中。"
            "[完整端点](endpoints.csv) · [逐日配对图](paired_days.pdf) · [所有逐日差额](daily_effects.csv) · [分组统计](scenario_effects.csv)","",
            "| 配送日 | 订单 | kg | m³ | V2 对缓存 ALNS ΔU | V2 对 OR-Tools ΔU | 对 ALNS 道路公里差 | 对 ALNS 车辆差 |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s in source.itertuples(index=False):
        f,o=focal.loc[s.day],second.loc[s.day]
        lines.append(f"| {s.day} | {s.orders} | {s.kg:,.1f} | {s.m3:.2f} | {number(f.get('U'))} | "
                     f"{number(o.get('U'))} | {number(f.get('km'))} | {number(f.get('vehicles'),'+.1f')} |")
    lines+=["","逐日影响诊断采用删除一个配送日后的均值。"]
    for name,frame in (("缓存 ALNS",focal),("OR-Tools",second)):
        differences=frame.U.dropna()
        if len(differences)>1:
            omitted=(differences.sum()-differences)/(len(differences)-1)
            lines.append(f"对{name}，剩余配送日的平均差介于 {number(omitted.min())} 至 {number(omitted.max())} U。")
    missing=a[~a.complete]
    lines+=["","全部比较的候选提交上限为 60 秒。包含末次算子和统计收尾，函数最长返回用时分别为 "
            + "、".join(f"{name} {seconds:.2f} 秒" for name,seconds in a.groupby("arm").wall_s.max().items())+"。"]
    if len(missing):
        lines+=["","未获得符合车数限制终点的运行如下。车数列来自满足逐车约束且完整覆盖的已见车队。"
                "V2 只有取得车数合规的开局才进入常规搜索。函数返回时间含本轮最后一次操作的收尾，提交截止为 60 秒。","",
                "| 日 | 交通 | K | 方法 | 见到的最少车数 | 函数用时 s |","|---:|---|---:|---|---:|---:|"]
        for r in missing.itertuples():
            lines.append(f"| {r.day} | {'典型' if r.traffic=='mostlikely' else '悲观'} | {r.K} | {r.arm} | "
                         f"{number(r.least_seen_vehicles,'.0f')} | {r.wall_s:.2f} |")
        witnesses=[]
        for day,traffic,limit in missing[["day","traffic","K"]].drop_duplicates().itertuples(index=False,name=None):
            w=find_loading_witness(day,traffic,limit)
            if w:
                witnesses.append(w)
                lines+=["",f"第 {day} 天的 {limit} 车情景已有可行解。{w['arm']} 在上限 {w['source_K']} 车的独立运行中"
                        f"于 {w['elapsed_s']:.2f} 秒提交了 {len(w['routes'])} 辆车、净效益 {w['U']:.2f} U 的完整车队。"
                        f"原表按 {limit} 车上限复算通过。这解释了同日失败来自求解过程。该记录仅为可行性证明，"
                        "不纳入限车主批胜负。[可行车队及来源](fleet_witnesses.json)"]
        (HERE/"fleet_witnesses.json").write_text(json.dumps(witnesses,indent=2),encoding="utf-8")
    lines+=["","## 派车、费用与装载","",
            f"六车完整配对日上，主批 V2 和缓存 ALNS 日均净效益分别为 {number(main.v2_U,',.2f')}、"
            f"{number(main.ref_U,',.2f')} U。另一颗种子的 V2 与 OR-Tools 分别为 "
            f"{number(external.v2_U,',.2f')}、{number(external.ref_U,',.2f')} U。","",
            f"在六车主比较的完整配对日，以对照的成本减去 V2 成本，里程费、品质折损和制冷费分别为 "
            f"{number(-main.km)}、{number(-main.quality)}、{number(-main.cold)} U/日，"
            f"V2 平均用车差为 {number(main.vehicles,'+.2f')} 辆。"]
    if abs(main.vehicles)>.00001:
        fee=main.gain/main.vehicles
        lines.append(f"设每次出车固定收 F U，保持两臂已得车队，日均差额为 {main.gain:.2f} − F × ({main.vehicles:+.4f}) U。"
                     +(f"两组在 F={fee:.2f} U 时持平。" if fee>=0 else "在非负费用内两条固定车队收益线不相交。"))
    else:
        lines.append("两组日均用车数相同；向这两组固定车队逐车计同一派车费，平均差额保持不变。")
    for arm,g in primary[primary.complete].groupby("arm"):
        lines.append(f"六车典型交通的 {arm} 可行终点中，最重单车 {g.max_kg.max():.1f}/745 kg，"
                     f"最大单车体积 {g.max_m3.max():.3f}/3.65 m³。")
    if (HERE/"capacity_endpoints.csv").is_file():
        capacity=pd.read_csv(HERE/"capacity_endpoints.csv")
        lines+=["","另用一颗种子做装载约束消融。完整模型取得 "
                f"{capacity[capacity.condition=='both'].both_feasible.sum()}/9 个可按车型装载的配送日。"]
        for r in capacity[capacity.eligible & ~capacity.both_feasible].itertuples():
            quantity=f"超载 {r.kg_excess:.2f} kg" if r.condition=="relax_kg" else f"超容 {r.m3_excess:.3f} m³"
            label="载重" if r.condition=="relax_kg" else "容积"
            lines.append(f"只放宽{label}时，第 {r.day} 天出现单车{quantity}。[逐项装载消融](CAPACITY_RESULTS.md)")
    lines+=["",f"以 V2 减去 OR-Tools 计算费用差，里程费为 {number(external.km)} U/日，品质折损为 "
            f"{number(external.quality)} U/日，制冷费为 {number(external.cold)} U/日，用车差为 "
            f"{number(external.vehicles,'+.2f')} 辆/日。"]
    lines+=["","## 改变交通后的可行性","",
            "将典型交通所得路线保持客户顺序，切换作者的道路分钟并重新安排各车离仓时刻。"
            "分母同时列出原预算运行次数、已有合法车队数。悲观交通下从零重解的表现见上表。","",
            "| 重新计时 | 方法 | 原运行 | 原合法车队 | 换时长后完整合法 | 违反时窗或回仓的路线次数 |",
            "|---|---|---:|---:|---:|---:|"]
    for (traffic,arm),g in replays[replays.traffic=="mostlikely"].groupby(["replay","arm"]):
        lines.append(f"| {'乐观' if traffic=='optimistic' else '悲观'} | {arm} | {len(g)} | {int(g.original_complete.sum())} | "
                     f"{int(g.complete.sum())} | {int(g.time_failures.sum())} |")
    lines+=["","[逐车队交通复核](traffic_transfer.csv)","",
            "在发现典型交通方案遇拥堵失去可行性后，补充测量另一方向。将同种子悲观交通的终点路线分别放回典型和乐观交通，"
            "允许重新安排离仓。下表费用为同日同法直接按典型交通求解的净效益，减去拥堵预案在典型交通下复算的净效益。"
            "只有两组均可行的配送日进入费用均值。","",
            "| 方法 | 悲观规划后三档皆可行/9 | 可比日 | 典型交通下拥堵预案代价 U/日 |",
            "|---|---:|---:|---:|"]
    for arm,g in congested.groupby("arm"):
        lines.append(f"| {arm} | {int(g.all_three_feasible.sum())}/9 | {g.typical_U_cost.count()} | "
                     f"{number(g.typical_U_cost.mean())} |")
    lines+=["","[拥堵预案逐日复算](congestion_tradeoff.csv)","",
            "## 证据范围与复现","",
            f"独立程序从原订单表和原道路矩阵重算 {audit['endpoints']} 次完整运行中提交的 {audit['states']:,} 个合法车队，"
            f"净效益最大误差 {audit['max_error_U']:.3g} U。逐车检查公斤、体积、时窗、返仓和品质阈值，并要求每单恰好服务一次。"
            "未找到合法终点的运行只计入可行率，不能据此断言数学不可行。"
            "[独立复算](audit.json) · [主实验原始轨迹](paired01/) · [OR-Tools 原始轨迹](or01/)","",
            "本研究增加一个运营来源，九天共用同一地区与运营方。道路限车 V2 独立构造最近邻与严格经济开局，在可行车队上进行经济搜索。"
            "本轮新增的模型输入为有向公里及逐单体积。学习热图贡献需另据同搜索消融判断。U 的数值依赖研究设定的货值和品质参数。"
            "商业净收益、药品效价及车载制冷能耗仍需匹配同一线路的实测温度、交付结果、实际可用车辆、派车和能耗账单。"
            "[运行说明](README.md) · [公斤与体积单项消融](CAPACITY_RESULTS.md)","",
            "法国 INRAE 的草莓运输记录包含三段共 876 个配对分钟。中央货芯与上方空气平均绝对温差 2.88°C，最大 5.60°C。"
            "[逐段测温结果](temperature/RESULTS.md) · [现场数据](https://doi.org/10.57745/OSN23F)"]
    lines+=["","## 论文判断与优先修改","",
            "雅典九日可作为第二个运营商的自然规模验证。典型六车情景下，V2 与两项强方法都覆盖全部订单，对不同参照的净效益排序发生变化。"
            "悲观交通下的重新规划揭示了一个可复现的成本取舍，可同时报告三档交通能否履约和典型日的收益代价。","",
            "最具体的求解改动是让车数超限的初解在剩余时间中继续寻找可行车队。第 9 天已有能按四辆车交付的原始访问顺序，可作为回归实例。"
            "改进后应在其他配送日或另一运营区域确认，雅典当前九日可用于解释已有方法的表现。"]
    lines+=["","## 与 100、500、1000 客既有证据的关系","",
            "雅典的单日订单数均小于 100，按原日独立验证，未构造三档投影。下表是第165轮八个 XLTW 母例的固定 60 秒结果，"
            "用于定位本轮新增证据。500、1000 客的 V1 采用冻结检查点与适配相应规模的求解策略。","",
            "| 既有客数 | 相对冻结 V1 ΔU | 该批最强外部对照 | 相对外部 ΔU |",
            "|---:|---:|---|---:|","| 100 | +94.00 | NDS-Econ | +113.97 |",
            "| 500 | +24,099.80 | 缓存 ALNS | +1,674.38 |","| 1000 | +59,983.47 | 缓存 ALNS | +4,384.43 |","",
            "第165轮独立于调试的三个 Routific 道路母例，限车版分别比缓存 ALNS 高 7.97、144.93、269.44 U。"
            "三档实际覆盖的独立母例数分别为 3、3、2。不同来源使用不同货量和道路计费口径，各表单独解释。"
            "[第165轮主报告](../round165/RESULTS.md) · [道路限车原比较](../round165/road/RESULTS.md)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(effects.to_string(index=False),audit,flush=True)


if __name__=="__main__":
    write_report()
