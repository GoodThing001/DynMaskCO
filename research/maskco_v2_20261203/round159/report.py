"""Replay every saved route and report the paired effects by mother instance."""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean,median
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/"external_scale01"
sys.path.insert(0,str(PRIOR))
from panel import ProjectionTask

GROUPS=("GH","XLTW")

def read(p):
    with gzip.open(p,"rt",encoding="utf8") as f:
        return json.load(f)

def table(out,local,arms,title,intro,refs):
    index={(r["case"],r["seed"],r["arm"]):r for r in local}
    keys=sorted({(r["case"],r["seed"]) for r in local})
    if len(keys)!=16 or len(index)!=len(keys)*len(arms):
        raise ValueError("Incomplete paired matrix")
    lines=[f"# {title}","",intro,"","| 方法 | 45 秒 U | 60 秒 U | 收尾接受动作中位数 | 热图决策耗时中位秒数 |",
           "|---|---:|---:|---:|---:|"]
    for arm,label in arms.items():
        records=[r for r in local if r["arm"]==arm]
        lines.append(f"| {label} | {fmean(r['U45'] for r in records):,.2f} | {fmean(r['U'] for r in records):,.2f} | "
                     f"{median(r['accepted'] for r in records):.1f} | {median(r['policy_s'] for r in records):.2f} |")
    lines+=["","| 方法 − 对照 | 45 秒 ΔU | 60 秒 ΔU | 60 秒胜母例 | GH / XLTW ΔU | 60 秒 95% 描述区间 |",
            "|---|---:|---:|---:|---:|---:|"]
    for a,b in refs:
        d=defaultdict(list)
        early=[]
        for case,seed in keys:
            x,y=index[case,seed,a],index[case,seed,b]
            early.append(x["U45"]-y["U45"])
            d[x["source"],case].append(x["U"]-y["U"])
        groups=[[fmean(v) for (s,_),v in d.items() if s==g] for g in GROUPS]
        means=list(map(fmean,groups))
        rng=np.random.default_rng(73419)
        q=np.percentile(np.mean([rng.choice(g,(10000,len(g)),replace=True).mean(1) for g in groups],axis=0),[2.5,97.5])
        wins=sum(u>1e-6 for g in groups for u in g)
        lines.append(f"| {arms[a]} − {arms[b]} | {fmean(early):+,.2f} | {fmean(means):+,.2f} | {wins}/8 | "
                     f"{means[0]:+,.2f} / {means[1]:+,.2f} | [{q[0]:+,.2f}, {q[1]:+,.2f}] |")
    lines+=["","相同母例先平均种子，再在来源内整簇重采样。结果属于开发集。","",
            "[逐终点](endpoints.csv) · [实验协议](PROTOCOL.md)"]
    (out/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines))

def collect(out,arms,filenames=None,seeds=(73101,73102)):
    panel={r["case"]:r for r in json.loads((PRIOR/"panel.json").read_text()) if r["N"]==1000}
    local=[]
    blocks=defaultdict(set)
    for case,row in panel.items():
        task=ProjectionTask(row)
        for seed in seeds:
            for arm in arms:
                stem=arm if filenames is None else filenames.get(arm,arm)
                r=read(out/"paired"/f"{case}_{seed}_{stem}.json.gz")
                history=r.pop("history")
                u0=history[0]
                if (u0["routes"]!=row["initial_routes"] or abs(u0["U"]-row["initial_U"])>1e-6 or r["U"]!=history[-1]["U"] or
                    r["seconds"]!=60 or (r["case"],r["seed"],r["arm"])!=(case,seed,arm)):
                    raise ValueError("Invalid endpoint identity")
                for h in (next(h for h in reversed(history) if h["elapsed_s"]<=45),history[-1]):
                    audited=task.evaluate(h["routes"],audit=True)
                    if not 0<=h["elapsed_s"]<=60 or abs(audited["net_benefit_U"]-h["U"])>1e-6:
                        raise ValueError("Endpoint audit differs")
                r["events"]=len(history)
                blocks[case,seed].add(r["cpu"])
                local.append(r)
    if any(len(c)!=1 for c in blocks.values()):
        raise ValueError("Core differs inside a paired block")
    with (out/"endpoints.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in local for k in r)))
        w.writeheader()
        w.writerows(local)
    return local

def main():
    arms=dict(alns="增强 ALNS",distance40="40 秒交接·距离",learned40="40 秒交接·MASKCO",
              distance52="52 秒交接·距离",learned52="52 秒交接·MASKCO")
    local=collect(HERE,arms)
    refs=[(m,"alns") for m in arms if m!="alns"]+[(f"learned{cut}",f"distance{cut}") for cut in (40,52)]
    table(HERE,local,arms,"千客 ALNS 前段与严格邻域收尾",
          f"8 个开发母例与 2 个种子，80 个 60 秒终点。所有终点与 45 秒车队均已本地复算，Linux 核验 {sum(r['events'] for r in local):,} 项接受状态。",refs)

if __name__=="__main__":
    main()
