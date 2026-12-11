"""Replay start-specific traces and quantify the cost and benefit of the third start."""
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent
V2=HERE.parents[1]
sys.path[:0]=[str(V2/"round142"),str(V2/"round153"),str(V2.parents[1]/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit")]
from native_size import ProjectionTask


def save(name,rows):
    with (HERE/"main01"/name).open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def audit():
    panels={v["case"]:v for v in json.loads((V2/"external_scale01/panel.json").read_text()) if v["N"]==100}
    outcomes,stages=[],[]
    max_err=0.
    rebuilt={}
    states=routes=0
    for path in sorted((HERE/"main01").glob("*.json.gz")):
        x=json.load(gzip.open(path,"rt"))
        arm,case,seed=x["arm"],x["case"],x["seed"]
        base=dict(case=case,mother=x["mother"],source=x["source"],arm=arm,seed=seed)
        task=ProjectionTask(panels[case])
        phases=x["phases"]
        expected=["economic","nearest"] + ([] if arm=="dual" else ["economic" if arm=="triple" else "bearing"])
        if [s["kind"] for s in phases]!=expected or x["N"]!=100 or x["cap_s"]!=60:
            raise ValueError("Unexpected start schedule")
        global_trace=[]
        endpoints=[]
        last_time=0.
        for i,p in enumerate(phases):
            h=p["history"]
            if p["search_seed"]!=seed+i*1000000 or not h:
                raise ValueError("Invalid phase search seed or empty trace")
            identity=(case,p["kind"])
            if rebuilt.setdefault(identity,h[0]["routes"])!=h[0]["routes"]:
                raise ValueError("Independent start fleets differ across arms or seeds")
            last_u=-float("inf")
            for e in h:
                calc=task.evaluate(e["routes"],audit=True)["net_benefit_U"]
                error=abs(calc-e["U"])
                max_err=max(error,max_err)
                if not last_time<=e["elapsed_s"]<=p["cap"] or not last_u<e["U"] or error>1e-6:
                    raise ValueError("Phase trace failed independent replay")
                last_u,last_time=e["U"],e["elapsed_s"]
                states+=1
                routes+=len(e["routes"])
                if not global_trace or e["U"]>global_trace[-1]["U"]+1e-7:
                    global_trace.append(e)
            endpoints.append(last_u)
            stages.append(dict(**base,phase=i+1,kind=p["kind"],seed_search=p["search_seed"],initial_U=h[0]["U"],
                               terminal_U=last_u,construct_s=p["construct_s"],first_s=h[0]["elapsed_s"],
                               last_gain_s=last_time,states=len(h)))
        if global_trace!=x["history"] or abs(max(endpoints)-x["terminal_U"])>1e-6:
            raise ValueError("Portfolio trace differs from phase replay")
        terminal=task.evaluate(global_trace[-1]["routes"],audit=True)
        if any(abs(terminal[k]-x["terminal_score"][k])>1e-6 for k in
               ("net_benefit_U","distance_km","quality_loss_value_U","refrigeration_cost_U","used_vehicles")):
            raise ValueError("Inconsistent objective decomposition")
        for t in (45,60):
            if next(e["U"] for e in reversed(global_trace) if e["elapsed_s"]<=t)!=x["snapshots"][str(t)]:
                raise ValueError("Snapshot differs from timed trace")
        winners=[i+1 for i,u in enumerate(endpoints) if max(endpoints)-u<=1e-7]
        outcomes.append(dict(**base,core=x["core"][0],U45=x["snapshots"]["45"],U60=x["terminal_U"],
                             winner="+".join(map(str,winners)),third_gain_U=max(0.,endpoints[2]-max(endpoints[:2])) if len(endpoints)==3 else 0.,
                             distance_km=terminal["distance_km"],quality_loss_U=terminal["quality_loss_value_U"],
                             refrigeration_U=terminal["refrigeration_cost_U"],vehicles=terminal["used_vehicles"]))
    blocks=defaultdict(dict)
    for r in outcomes:
        key=(r["case"],r["seed"])
        if r["arm"] in blocks[key]:
            raise ValueError("Duplicate endpoint")
        blocks[key][r["arm"]]=r
    if len(blocks)!=16 or any(set(g)!={"dual","triple","bearing"} or len({r["core"] for r in g.values()})!=1
                              for g in blocks.values()) or {r["seed"] for r in outcomes}!={74011,74012}:
        raise ValueError("Incomplete or nonpaired campaign")
    return outcomes,stages,blocks,dict(endpoints=len(outcomes),phase_states=states,route_appearances=routes,max_error_U=max_err)


def summarize(blocks):
    mothers,effects=[],[]
    for a,b in (("triple","dual"),("bearing","dual"),("bearing","triple")):
        for t in (45,60):
            by=defaultdict(list)
            for g in blocks.values():
                by[g[a]["source"],g[a]["mother"]].append(g[a][f"U{t}"]-g[b][f"U{t}"])
            rows=[dict(candidate=a,control=b,seconds=t,source=s,mother=m,delta_U=fmean(v)) for (s,m),v in by.items()]
            mothers.extend(rows)
            for s in ("GH","XLTW","all"):
                vals=[r["delta_U"] for r in rows if s in (r["source"],"all")]
                effects.append(dict(candidate=a,control=b,seconds=t,source=s,delta_U=fmean(vals),
                                    wins=sum(v>1e-7 for v in vals),ties=sum(abs(v)<=1e-7 for v in vals),
                                    losses=sum(v< -1e-7 for v in vals)))
    return mothers,effects


def mechanisms(outcomes,stages,blocks):
    lookup={(r["case"],r["seed"],r["arm"],r["phase"]):r for r in stages}
    rows=[]
    for (case,seed),blk in blocks.items():
        dual=blk["dual"]["U60"]
        for arm in ("triple","bearing"):
            first=lookup[case,seed,arm,1]
            nearest=lookup[case,seed,arm,2]
            third=lookup[case,seed,arm,3]
            two=max(first["terminal_U"],nearest["terminal_U"])
            rows.append(dict(case=case,source=first["source"],mother=first["mother"],seed=seed,arm=arm,
                             first_two_minus_dual_U=two-dual,third_retained_U=max(0.,third["terminal_U"]-two),
                             third_initial_vs_economic_U=third["initial_U"]-first["initial_U"],
                             third_terminal_U=third["terminal_U"],third_initial_U=third["initial_U"]))
    return rows


def write_report(verified,chosen,mech,effects,resources):
    labels=dict(dual="经济与最近邻 30/30",triple="三开局重复经济",bearing="三开局方位经济")
    decision=(f"开发筛选锁定{labels[chosen]}进入新母例复验。" if chosen else
              "两种三开局配方均未达到开发晋级条件，百客继续沿用经济与最近邻各 30 秒。")
    lines=["# 100 客的 60 秒开局预算", "",decision,"",
           "| 配方对照 | 时刻 | GH ΔU | XLTW ΔU | 全体 ΔU | 母例胜/平/负 |","|---|---:|---:|---:|---:|---:|"]
    rowmap={(r["candidate"],r["control"],r["seconds"],r["source"]):r for r in effects}
    for a,b in (("triple","dual"),("bearing","dual"),("bearing","triple")):
        for t in (45,60):
            g,x,c=(rowmap[a,b,t,k] for k in ("GH","XLTW","all"))
            lines.append(f"| {labels[a]} − {labels[b]} | {t} 秒 | {g['delta_U']:+.2f} | {x['delta_U']:+.2f} | "
                         f"{c['delta_U']:+.2f} | {c['wins']}/{c['ties']}/{c['losses']} |")
    lines.extend(["","| 配方 | 45 秒 U | 60 秒 U | 仅第一/第二/第三段最佳 | 多段并列最佳 | 第三段独立提高次数 |",
                  "|---|---:|---:|---:|---:|---:|"])
    for a,m in mech.items():
        winners=m["winner"]
        simple=[winners.get(str(i),0) for i in (1,2,3)]
        ties=sum(v for k,v in winners.items() if "+" in k)
        third=f"{m['third_positive']}/16" if a!="dual" else "—"
        lines.append(f"| {labels[a]} | {m['U45']:,.2f} | {m['U60']:,.2f} | {'/'.join(map(str,simple))} | {ties} | {third} |")
    lines.extend(["","| 配方 | 前两段 40 秒相对双开局 60 秒 ΔU | 第三段保留的收益 U | 第三次初解相对原经济初解 ΔU |",
                  "|---|---:|---:|---:|"])
    for a in ("triple","bearing"):
        sub=[r for r in resources if r["arm"]==a]
        vals=[fmean(r[key] for r in sub) for key in ("first_two_minus_dual_U","third_retained_U","third_initial_vs_economic_U")]
        lines.append(f"| {labels[a]} | {vals[0]:+.2f} | {vals[1]:+.2f} | {vals[2]:+.2f} |")
    lines.extend(["","## 数据范围","",
        "原始 8 个开放百客母例，GH、XLTW 各四个，两种搜索种子。所有方案共用严格定价复用内核，60 秒计入每个新初解和三段间切换。两种三开局均按 20/20/20 秒切分，两者第三段用相同搜索种子。表内差额先按母例平均种子，再对母例等权。",
        "",f"本机重新评价 {verified['endpoints']} 个端点对应的 {verified['phase_states']:,} 个各段接受状态、"
        f"{verified['route_appearances']:,} 条路线出现，净效益最大误差 {verified['max_error_U']:g} U；各阶段的有效改善按实际时钟合并后逐项复现全局最优轨迹。",
        "","[预登记](PROTOCOL.md) · [逐母例差额](main01/mother_effects.csv) · [分段明细](main01/stages.csv) · [完整轨迹](main01)"])
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    outcomes,stages,blocks,verified=audit()
    mothers,effects=summarize(blocks)
    sixty={(r["candidate"],r["control"],r["source"]):r for r in effects if r["seconds"]==60}
    valid={a:min(sixty[a,"dual",s]["delta_U"] for s in ("GH","XLTW")) for a in ("triple","bearing")
           if sixty[a,"dual","all"]["wins"]>=5 and all(sixty[a,"dual",s]["delta_U"]>0 for s in ("GH","XLTW"))}
    chosen=max(valid,key=valid.get) if valid else None
    mech={}
    for a in ("dual","triple","bearing"):
        rows=[r for r in outcomes if r["arm"]==a]
        mech[a]=dict(U45=fmean(r["U45"] for r in rows),U60=fmean(r["U60"] for r in rows),
                     winner=dict(Counter(r["winner"] for r in rows)),third_positive=sum(r["third_gain_U"]>1e-7 for r in rows),
                     third_gain_U=fmean(r["third_gain_U"] for r in rows))
    resources=mechanisms(outcomes,stages,blocks)
    for n,r in (("endpoints",outcomes),("stages",stages),("mother_effects",mothers),("effects",effects),("start_effects",resources)):
        save(n+".csv",r)
    result=dict(audit=verified,passed=list(valid),selection=chosen,mechanism=mech)
    (HERE/"main01/summary.json").write_text(json.dumps(result,indent=2))
    write_report(verified,chosen,mech,effects,resources)
    print(json.dumps(result))
