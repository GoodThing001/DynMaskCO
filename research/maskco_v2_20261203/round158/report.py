"""Replay strict scores and aggregate paired 45-second and terminal development outcomes."""
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean,median
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/"external_scale01"
sys.path.insert(0,str(BASE))
from panel import ProjectionTask

ARMS=("v1","current","alns","reuse","local")
LABEL=dict(v1="冻结 V1",current="当前 V2",alns="增强 ALNS",reuse="复用热图",local="局部推断")
SEEDS=(73101,73102)

def read(p):
    with gzip.open(p,"rt",encoding="utf8") as f:
        return json.load(f)

def csv_out(name,rows):
    with (HERE/name).open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def verify(task,fleet,u):
    score=task.evaluate(fleet,audit=True)
    if not score["independently_audited"] or abs(score["net_benefit_U"]-u)>1e-6:
        raise ValueError("Independent net benefit mismatch")

def overall(rows,key):
    return fmean(fmean(r[key] for r in rows if r["source"]==s) for s in ("GH","XLTW"))

def main():
    panel=[r for r in json.loads((BASE/"panel.json").read_text()) if r["N"]==1000]
    gate,rows,rounds=[],[],[]
    checks=0
    for row in panel:
        task=ProjectionTask(row)
        case=row["case"]
        paired_masks=defaultdict(list)
        for g in read(HERE/"gate"/f"{case}.json.gz")["records"]:
            verify(task,g["routes"],g["U"])
            if g["timely"]!=(g["elapsed_s"]<=1.6):
                raise ValueError("Gate deadline mismatch")
            paired_masks[g["step"]].append((g["mask"],g["repair_mask"]))
            gate.append(dict(case=case,source=row["source"],**{k:g[k] for k in
                ("arm","step","kind","elapsed_s","heat_s","repair_s","timely","changed","U")}))
        if len(paired_masks)!=9 or any(len(x)!=2 or x[0]!=x[1] for x in paired_masks.values()):
            raise ValueError("Gate pair mismatch")
        for seed in SEEDS:
            group=[]
            for arm in ARMS:
                rec=read(HERE/"paired"/f"{case}_{seed}_{arm}.json.gz")
                r=rec["result"]
                hist=r["history"]
                if (rec["case"]!=case or rec["seed"]!=seed or rec["arm"]!=arm or r["cpu_affinity"]!=[rec["cpu"]]
                        or r["budget_s"]!=60 or r["online_budget_s"]!=60 or hist[0]["routes"]!=row["initial_routes"]
                        or abs(hist[0]["U"]-row["initial_U"])>1e-6 or r["selected_s"]!=hist[-1]["elapsed_s"]
                        or not 0<=r["selected_s"]<=60 or r["U"]!=hist[-1]["U"]):
                    raise ValueError("Registered paired block differs")
                group.append(rec["cpu"])
                p45=next(h for h in reversed(hist) if h["elapsed_s"]<=45)
                for h in (p45,hist[-1]):
                    verify(task,h["routes"],h["U"])
                checks+=rec["audit"]["strict_states"]
                rows.append(dict(case=case,source=row["source"],mother=row["mother"],seed=seed,cpu=rec["cpu"],
                                 arm=arm,U45=p45["U"],U60=r["U"],start_U=row["initial_U"],
                                 selected_s=r["selected_s"],wall_s=r["managed_wall_s"],iterations=r.get("iterations"),
                                 calls=r.get("forwards"),orders=r.get("split_orders")))
                for i,t in enumerate(rec["rounds"]):
                    for e in (t["first"],t["learned"]):
                        if e:
                            verify(task,e["routes"],e["U"])
                            if e["timely"]!=(e["elapsed_s"]<=t["window_s"]):
                                raise ValueError("Live deadline mismatch")
                    a,b=t["first"],t["learned"]
                    rounds.append(dict(case=case,seed=seed,arm=arm,epoch=i,kind=t["kind"],window_s=t["window_s"],
                                blocks=t["blocks"],customers=t.get("customers"),first_s=a and a["elapsed_s"],
                                timely=bool(a and a["timely"]),learned_s=b and b["elapsed_s"],
                                learned_timely=bool(b and b["timely"])))
            if len(set(group))!=1:
                raise ValueError("Different CPUs within the block")
    if len(rows)!=80 or len(gate)!=144:
        raise ValueError("Incomplete paired matrix")
    csv_out("gate.csv",gate)
    csv_out("rounds.csv",rounds)
    csv_out("endpoints.csv",rows)
    index={(r["arm"],r["case"],r["seed"]):r for r in rows}
    effects=[]
    for arm in ("reuse","local"):
        for ref in ("v1","current","alns",*(("reuse",) if arm=="local" else ())):
            for t in ("U45","U60"):
                grouped=[[fmean(index[arm,r["case"],s][t]-index[ref,r["case"],s][t] for s in SEEDS)
                          for r in panel if r["source"]==source] for source in ("GH","XLTW")]
                rng=np.random.default_rng(73205)
                boot=np.mean([rng.choice(x,(10000,len(x)),replace=True).mean(axis=1) for x in grouped],axis=0)
                lo,hi=np.percentile(boot,[2.5,97.5])
                effects.append(dict(arm=arm,ref=ref,time=t,delta=fmean(map(fmean,grouped)),
                                    GH=fmean(grouped[0]),XLTW=fmean(grouped[1]),wins=int((np.array(grouped)>1e-6).sum()),
                                    lo=lo,hi=hi))
    csv_out("effects.csv",effects)
    lines=["# 千客开发集的热图复用与局部推断","","8 个母例（GH、XLTW 各 4 个），每例 2 个配对种子。"
           "五臂共 80 个 60 秒终点。每个区组的初解、物理核、种子相同。45 秒和 60 秒均取该时间以内最后一个严格接受的车队。"
           f"Linux 独立复算 {checks:,} 项原生接受状态和 ALNS 行走状态，本机从登记面板复算全部 45 秒与终点车队、固定父解诊断和在线首个修复观测。",
           "","## 固定父解的 1.6 秒验收","","| 热图策略 | 及时修复 | 热图耗时中位数 s | 整轮耗时中位数 s（含热图和复算） | 区别于父解 |",
           "|---|---:|---:|---:|---:|"]
    kinds=(("refresh","整图刷新"),("reuse","沿用已存热图"),("local","受影响路线局部推断"))
    for kind,label in kinds:
        g=[r for r in gate if r["kind"]==kind]
        lines.append(f"| {label} | {sum(r['timely'] for r in g)}/{len(g)} | {median(r['heat_s'] for r in g):.3f} | "
                     f"{median(r['elapsed_s'] for r in g):.3f} | {sum(r['changed'] for r in g)}/{len(g)} |")
    lines+=["","诊断使用相同父解、相同 40 客遮蔽池和相同 12 客严格修复集合。每个母例 9 轮，复用方案在第 1、9 轮重算全图。",
            "","## 60 秒原生搜索的实际修复","","| 热图策略 | 有效原生轮数 | 及时完成首个修复 | 其中完整窗口及时/完整窗口 | 模型或校准排序及时修复 |",
            "|---|---:|---:|---:|---:|"]
    for kind,label in kinds:
        g=[r for r in rounds if r["kind"]==kind]
        full=[r for r in g if r["window_s"]>=1.6]
        lines.append(f"| {label} | {len(g)} | {sum(r['timely'] for r in g)}/{len(g)} | "
                     f"{sum(r['timely'] for r in full)}/{len(full)} | {sum(r['learned_timely'] for r in g)}/{len(g)} |")
    lines+=["","首个修复可由原生距离、热图或校准排序提出。最后一列专门计数原生搜索确实使用模型或校准排序，"
            "完成重构并通过独立复算的轮次。终值计入所有原生动作和经济交接。"]
    g=[r for r in rounds if r["kind"]=="local"]
    misses=[r for r in g if not r["timely"]]
    late=sum(r["first_s"] is not None for r in misses)
    detail=(f"局部推断的 {len(misses)} 个未及时轮次中，{len(misses)-late} 轮没有返回原生修复候选，"
            f"{late} 轮在本轮剩余时限后才完成首次严格复算。及时轮与未及时轮涉及的客户数中位数分别为 "
            f"{median(r['customers'] for r in g if r['timely']):g} 和 {median(r['customers'] for r in misses):g}。")
    lines+=["",detail,"","## 来源等权的车队净效益","","| 方法 | 45 秒 U | 60 秒 U | 实际调用中位秒数 |","|---|---:|---:|---:|"]
    for a in ARMS:
        g=[r for r in rows if r["arm"]==a]
        lines.append(f"| {LABEL[a]} | {overall(g,'U45'):,.2f} | {overall(g,'U60'):,.2f} | {median(r['wall_s'] for r in g):.2f} |")
    lines+=["","## 配对差值","","| 候选 | 对照 | 45 秒 ΔU | 60 秒 ΔU | 终值胜出母例 | 终值 GH / XLTW ΔU | 终值 95% 描述区间 |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for a,b in zip(effects[::2],effects[1::2]):
        lines.append(f"| {LABEL[a['arm']]} | {LABEL[a['ref']]} | {a['delta']:+,.2f} | {b['delta']:+,.2f} | "
                     f"{b['wins']}/8 | {b['GH']:+,.2f} / {b['XLTW']:+,.2f} | [{b['lo']:+,.2f}, {b['hi']:+,.2f}] |")
    lines+=["","区间先按母例平均种子，再于来源内重采样母例。8 个母例均已用于开发。局部方法包含块外距离先验。"
            "成对成绩反映完整策略的差额。","",
            "[固定协议](PROTOCOL.md) · [逐种子端点](endpoints.csv) · [在线轮次](rounds.csv) · [固定父解逐轮明细](gate.csv) · [两时点完整区间](effects.csv)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines),flush=True)

if __name__=="__main__":
    main()
