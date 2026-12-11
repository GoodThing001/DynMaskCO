"""Audit all four trajectories in every paired block and apply the development criteria."""
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import fmean,median
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "online"))
import analyze as shared

ARMS = ("economic","spatial18","route18","mixed18")
shared.HERE = HERE
shared.ARMS = ARMS


def summarize(blocks):
    comparisons = (("route18","economic"),("route18","spatial18"),("mixed18","economic"),
                   ("spatial18","economic"),("mixed18","spatial18"))
    detail, effects = [], []
    rng = np.random.default_rng(165031)
    for candidate,control in comparisons:
        for sec in (45,60):
            values = defaultdict(list)
            sources = {}
            for group in blocks.values():
                a,b = group[candidate],group[control]
                values[a["mother"]].append(a[f"U{sec}"]-b[f"U{sec}"])
                sources[a["mother"]] = a["source"]
            maternal = {m:fmean(seeds) for m,seeds in values.items()}
            for m,x in maternal.items():
                detail.append(dict(candidate=candidate,control=control,seconds=sec,mother=m,source=sources[m],delta_U=x))
            for source in ("GH","XLTW","all"):
                strata = [np.array([v for m,v in maternal.items() if sources[m]==s]) for s in
                          (("GH","XLTW") if source=="all" else (source,))]
                combined = np.concatenate(strata)
                boot = sum(rng.choice(v,(10000,len(v)),replace=True).sum(axis=1) for v in strata)/len(combined)
                lo,hi = np.percentile(boot,[2.5,97.5])
                effects.append(dict(candidate=candidate,control=control,seconds=sec,source=source,
                                    delta_U=float(combined.mean()),median_U=median(combined),wins=int(sum(combined>1e-7)),
                                    ties=int(sum(abs(combined)<=1e-7)),losses=int(sum(combined< -1e-7)),
                                    bootstrap_low_U=float(lo),bootstrap_high_U=float(hi)))
    return detail,effects


def decide(effects):
    sixty = {(r["candidate"],r["control"],r["source"]):r for r in effects if r["seconds"]==60}
    passed, objective = [], {}
    for name,controls in (("route18",("economic","spatial18")),("mixed18",("economic",))):
        ok = all(sixty[name,control,"all"]["wins"]>=5 and all(
                 sixty[name,control,s]["delta_U"]>0 for s in ("GH","XLTW")) for control in controls)
        if ok:
            passed.append(name)
            objective[name] = min(sixty[name,"economic",s]["delta_U"] for s in ("GH","XLTW"))
    return dict(passed=passed, selected=max(passed,key=objective.get) if passed else None,
                smaller_source_gain_U=objective)


def components(blocks):
    output = []
    for a,b in (("route18","economic"),("route18","spatial18"),("mixed18","economic"),
                ("spatial18","economic"),("mixed18","spatial18")):
        for source in ("GH","XLTW","all"):
            pairs = [(blk[a],blk[b]) for blk in blocks.values() if source in (blk[a]["source"],"all")]
            def saved(key):
                return fmean(y[key]-x[key] for x,y in pairs)
            quality, dist, cold = map(saved,("quality_loss_U","distance_cost_U","cold_cost_U"))
            total = -saved("U60")
            if abs(total-quality-dist-cold)>1e-6:
                raise ValueError("Net-benefit components do not sum")
            output.append(dict(arm=a,control=b,source=source,quality_delta_U=quality,distance_delta_U=dist,
                               refrigeration_delta_U=cold,net_delta_U=total,vehicle_delta=-saved("vehicles")))
    return output


def report(counts,effects,methods,references,decision):
    labels = dict(economic="原经济", spatial18="空间十八客", route18="路线十八客", mixed18="每四次一次路线十八客")
    lines = ["# 500 客大组重启与混合频率的在线结果","",
             f"开发筛选锁定{labels[decision['selected']]}进入新母例复验。" if decision['selected'] else
             "预登记的两项候选均未达到开发晋级条件。","",
             "| 60 秒配对对照 | GH ΔU | XLTW ΔU | 总体 ΔU | 母例胜/平/负 | 分层描述区间 U |",
             "|---|---:|---:|---:|---:|---:|"]
    sixty = {(r["candidate"],r["control"],r["source"]):r for r in effects if r["seconds"]==60}
    for a,b in (("route18","economic"),("route18","spatial18"),("mixed18","economic"),("spatial18","economic")):
        g,x,c = (sixty[a,b,s] for s in ("GH","XLTW","all"))
        lines.append(f"| {labels[a]} − {labels[b]} | {g['delta_U']:+.2f} | {x['delta_U']:+.2f} | {c['delta_U']:+.2f} | "
                     f"{c['wins']}/{c['ties']}/{c['losses']} | [{c['bootstrap_low_U']:+.2f}, {c['bootstrap_high_U']:+.2f}] |")
    if ("mixed18","spatial18","all") in sixty:
        g,x,c=(sixty["mixed18","spatial18",s] for s in ("GH","XLTW","all"))
        lines.extend(["",f"补充对照中，混合路线十八客相对纯空间十八客为 GH {g['delta_U']:+.2f} U、"
                      f"XLTW {x['delta_U']:+.2f} U，整体 {c['delta_U']:+.2f} U。"])
    lines.extend(["","| 方法 | 45 秒均值 U | 60 秒均值 U | 重启数中位数 | 粒度移动数中位数 |",
                  "|---|---:|---:|---:|---:|"])
    for a in methods:
        lines.append(f"| {labels[a['arm']]} | {a['U45']:,.2f} | {a['U60']:,.2f} | {a['median_restarts']:g} | {a['median_moves']:g} |")
    lines.extend(["","| 方法 | 对冻结 V1 ΔU | 对登记原生 V2 ΔU | 对 ALNS+ ΔU |",
                  "|---|---:|---:|---:|"])
    for arm in ARMS:
        refs = {r["reference"]:r["delta_U"] for r in references if r["candidate"]==arm}
        lines.append(f"| {labels[arm]} | {refs['v1']:+.2f} | {refs['current_v2']:+.2f} | {refs['ALNS+']:+.2f} |")
    lines.extend(["","## 数据口径","",
        "八个开放 500 客母例各运行两种子。四臂按母例和种子配对，区组内共用单一物理核与相同经济初解。固定时间包含构造与选组。开发对照采用同期四臂；冻结方法和外部法来自相同母例、种子和预算的第 163 轮存档。",
        "",f"本地严格复算 {counts['endpoints']} 个端点、{counts['states']:,} 个接受状态和 {counts['routes']:,} 条路线，最大绝对差 {counts['maximum_error_U']:g} U。两种在线组构造器在固定父解上复现了诊断中全部 512 个候选的成员及顺序。",
        "","[预登记](PROTOCOL.md) · [逐母例配对](main01/mother_effects.csv) · [所有时间点](main01/effects.csv) · [收益构成](main01/components.csv) · [原始端点](main01)"])
    (HERE / "RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    out = HERE / "main01"
    if sys.argv[1:]==["--from-audited-endpoints"]:
        blocks=defaultdict(dict)
        counts=json.loads((out/"independent_audit.json").read_text())
        with (out/"endpoints.csv").open(encoding="utf-8",newline="") as stream:
            for row in csv.DictReader(stream):
                for k in ("U0","U45","U60","quality_loss_U","distance_cost_U","cold_cost_U","vehicles","restarts","granular_moves"):
                    row[k]=float(row[k])
                row["seed"]=int(row["seed"])
                blocks[row["case"],row["seed"]][row["arm"]]=row
        if counts["endpoints"]!=sum(map(len,blocks.values())):
            raise ValueError("Audited endpoint count differs from table")
    else:
        blocks,counts = shared.audit()
    ends = [row for b in blocks.values() for row in b.values()]
    detail,effects = summarize(blocks)
    decision = decide(effects)
    methods = [dict(arm=a,U45=fmean(x["U45"] for x in ends if x["arm"]==a),U60=fmean(x["U60"] for x in ends if x["arm"]==a),
                    median_restarts=median(x["restarts"] for x in ends if x["arm"]==a),
                    median_moves=median(x["granular_moves"] for x in ends if x["arm"]==a)) for a in ARMS]
    refs = shared.archived_references(ends)
    if not sys.argv[1:]:
        shared.write_table(out/"endpoints.csv",ends)
    for name,rows in (("effects",effects),("mother_effects",detail),("archived_references",refs),("methods",methods),("components",components(blocks))):
        shared.write_table(out / (name+".csv"),rows)
    (out / "decision.json").write_text(json.dumps(decision,indent=2))
    (out / "independent_audit.json").write_text(json.dumps(counts,indent=2))
    report(counts,effects,methods,refs,decision)
    print(json.dumps(dict(decision=decision,audit=counts),indent=2))
