"""Independently rescore final fleets and report paired, mother-aggregated development results."""
from collections import defaultdict
from pathlib import Path
import csv
import gzip
import json
from statistics import fmean,median
import numpy as np
from panel import HERE,ProjectionTask

EXTERNAL=("ALNS+","NDS-Econ","PyVRP-HGS")
MODELS=("v1","economic","economic_first")
LABEL={"ALNS+":"增强 ALNS","NDS-Econ":"NDS-Econ","PyVRP-HGS":"PyVRP-HGS",
       "v1":"冻结 V1","economic":"同切点纯经济","economic_first":"四近邻 V2"}

def write_csv(name,rows):
    with (HERE/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def read(path):
    with gzip.open(path,"rt") as f:
        return json.load(f)

def run():
    panel=json.loads((HERE/"panel.json").read_text())
    rows=[]
    graphs=defaultdict(list)
    native=defaultdict(list)
    strict_states=0
    for r in panel:
        task=ProjectionTask(r)
        for seed in (73101,73102):
            cpu=None
            for method in (*EXTERNAL,*MODELS):
                external=method in EXTERNAL
                folder="development" if external else "models"
                p=HERE/folder/f"{r['case']}_{seed}_{method}.json.gz"
                if not p.is_file():
                    if external:
                        raise ValueError(f"Missing external endpoint {p.name}")
                    continue
                record=read(p)
                result=record if external else record["result"]
                history=result["history"]
                affinity=record["cpu"][0] if external else record["cpu"]
                if cpu is not None and affinity!=cpu:
                    raise ValueError("Paired CPU mismatch")
                cpu=affinity
                if (record["method"]!=method or record["case"]!=r["case"] or record["seed"]!=seed
                        or history[0]["routes"]!=r["initial_routes"] or abs(history[0]["U"]-r["initial_U"])>1e-6
                        or abs(history[-1]["U"]-result["U"])>1e-6 or result["budget_s"]!=60
                        or history[-1]["elapsed_s"]!=result["selected_s"] or not 0<=result["selected_s"]<=60):
                    raise ValueError(f"Endpoint mismatch {p.name}")
                audited=task.evaluate(history[-1]["routes"],audit=True)
                if abs(audited["net_benefit_U"]-result["U"])>1e-6:
                    raise ValueError(f"Local final fleet failed {p.name}")
                strict_states+=len(history)+len(result.get("alns_accepted_walk",[]))
                if method=="economic_first":
                    graphs[r["N"]].append(record["audit"]["module"])
                if not external:
                    native[r["N"],method].append((result["iterations"]+result["split_orders"],
                        result["forward_s"]/result["forwards"],result["managed_wall_s"],len(history)))
                rows.append(dict(case=r["case"],source=r["source"],mother=r["mother"],N=r["N"],seed=seed,
                                 method=method,cpu=cpu,initial_U=r["initial_U"],U=result["U"],
                                 gain_U=result["U"]-r["initial_U"],selected_s=result["selected_s"],
                                 U_at_45=next(h["U"] for h in reversed(history) if h["elapsed_s"]<=45),
                                 wall_s=result.get("managed_wall_s",result["elapsed_s"]),
                                 vehicles=audited["used_vehicles"]))
    write_csv("endpoints.csv",rows)
    grouped=defaultdict(list)
    for r in rows:
        grouped[r["N"],r["source"],r["mother"],r["method"]].append(r["U"])
    av={k:fmean(v) for k,v in grouped.items() if len(v)==2}
    def values(n,m,source):
        return {mom:u for (size,s,mom,method),u in av.items() if (size,s,method)==(n,source,m)}
    def source_means(n,m):
        groups=[values(n,m,s) for s in ("GH","XLTW")]
        return [fmean(g.values()) for g in groups] if all(len(g)==4 for g in groups) else None
    sizes=(100,500,1000)
    levels={}
    for n in sizes:
        levels[n]={}
        for m in (*EXTERNAL,*MODELS):
            v=source_means(n,m)
            if v:
                levels[n][m]=fmean(v)
    lines=["# 三规模静态冷链开发基准","",
           f"8 个母例、2 个来源、2 个配对种子。每个区组同初解、同物理核、模型就绪后在线 60 秒。已在本机独立复算 {len(rows)} 个终点；Linux 复算的已保存 incumbent 与 ALNS 接受行走状态合计 {strict_states:,} 项。","",
           "## 各来源等权的车队净效益 U","","| 方法 | 100 客 | 500 客 | 1000 客 |","|---|---:|---:|---:|"]
    for method in (*EXTERNAL,*MODELS):
        vals=[f"{levels[n][method]:,.2f}" if method in levels[n] else "未齐" for n in sizes]
        lines.append("| "+" | ".join((LABEL[method],*vals))+" |")
    starts=[fmean(r["initial_U"] for r in panel if r["N"]==n) for n in sizes]
    lines.append("| 共同初解 | "+" | ".join(f"{x:,.2f}" for x in starts)+" |")
    levels_by_source=[]
    for n in sizes:
        for m in levels[n]:
            for source in ("GH","XLTW"):
                initial=fmean(r["initial_U"] for r in panel if r["source"]==source and r["N"]==n)
                utility=fmean(values(n,m,source).values())
                levels_by_source.append(dict(N=n,source=source,method=m,U=utility,initial_U=initial,
                                             gain_U=utility-initial))
    write_csv("source_means.csv",levels_by_source)
    lines+=["","## V2 的逐规模配对差值","",
            "| 客户数 | 对照 | V2 − 对照 U | GH | XLTW | 胜出母例 | 95% 描述区间 U |",
            "|---:|---|---:|---:|---:|---:|---:|"]
    differences=[]
    for n in sizes:
        for method in (*EXTERNAL,"v1","economic"):
            if not {"economic_first",method}.issubset(levels[n]):
                continue
            diffs=[]
            for s in ("GH","XLTW"):
                a,b=values(n,"economic_first",s),values(n,method,s)
                diffs.append(np.array([a[k]-b[k] for k in sorted(a)]))
            rng=np.random.default_rng(73103)
            samples=np.mean([rng.choice(v,(10000,len(v)),replace=True).mean(axis=1) for v in diffs],axis=0)
            lo,hi=np.percentile(samples,[2.5,97.5])
            mean=fmean(map(np.mean,diffs))
            wins=int((np.concatenate(diffs)>1e-6).sum())
            differences.append(dict(N=n,control=method,delta_U=mean,GH=diffs[0].mean(),XLTW=diffs[1].mean(),
                                    wins=wins,lower_U=lo,upper_U=hi))
            lines.append(f"| {n} | {LABEL[method]} | {mean:+,.2f} | {diffs[0].mean():+,.2f} | "
                         f"{diffs[1].mean():+,.2f} | {wins}/8 | [{lo:+,.2f}, {hi:+,.2f}] |")
    if differences:
        write_csv("paired_effects.csv",differences)
        lines+=["","## 相对该规模最佳外部方法的收益变化","",
                "| 客户数 | 外部参照 | 45 秒时 V2 − 参照 U | 45 至 60 秒差额变化 U | 60 秒时 V2 − 参照 U |",
                "|---:|---|---:|---:|---:|"]
        for n in sizes:
            if "economic_first" not in levels[n]:
                continue
            ref=max(EXTERNAL,key=levels[n].get)
            def at45(m):
                return fmean(r["U_at_45"] for r in rows if r["N"]==n and r["method"]==m)
            early=at45("economic_first")-at45(ref)
            final=levels[n]["economic_first"]-levels[n][ref]
            lines.append(f"| {n} | {LABEL[ref]} | {early:+,.2f} | {final-early:+,.2f} | {final:+,.2f} |")
    if graphs:
        lines+=["","## 四近邻模块的实际使用","","| 客户数 | 图按时返回 | 图被接受 | 至少一次经济改善已提交 | 恢复后模型前向次数均值 |",
                "|---:|---:|---:|---:|---:|"]
        for n,g in sorted(graphs.items()):
            lines.append(f"| {n} | {sum(e['timely'] for e in g)}/{len(g)} | "
                         f"{sum(e['graph_accepted'] for e in g)}/{len(g)} | "
                         f"{sum(e['economic_committed']>0 for e in g)}/{len(g)} | "
                         f"{fmean(e['forwards_after'] for e in g):.1f} |")
    if native:
        lines+=["","## 原生 MASKCO 的限时执行","",
                "| 客户数 | 方法 | 完成原生修复或顺序分车的端点 | 单次前向秒数¹ | 实际调用秒数¹ |",
                "|---:|---|---:|---:|---:|"]
        for (n,m),v in sorted(native.items()):
            lines.append(f"| {n} | {LABEL[m]} | {sum(x[0]>0 for x in v)}/{len(v)} | "
                         f"{median(x[1] for x in v):.2f} | {median(x[2] for x in v):.2f} |")
        lines+=["","¹ 单次前向先按端点计算均值，再取端点中位数；实际调用耗时取端点中位数。"
                "所有成绩均取 60 秒内已接受的车队。同步调用可能在截止后返回。"
                "原生实现给每个搜索轮次 1.6 秒，热图前向与后续修复共用该窗口。"]
        if len(native[1000,"v1"])==16 and all(x[0]==0 and x[3]==1 for x in native[1000,"v1"]):
            lines+=["","千客冻结 V1 全部 16 个端点停在共同初解。千客 V2 的图按时返回数和原生修复数见上表；"
                    "本批千客相对初解的改进来自限时交接中的经济修复。"]
    lines+=["","## 开发判定",""]
    for n in sizes:
        ds=[d for d in differences if d["N"]==n and d["control"]!="economic"]
        if len(ds)!=4:
            status="V2 配对证据未齐"
        else:
            status="达到开发均值门槛" if all(d["delta_U"]>0 for d in ds) else "未达到开发均值门槛"
        ref=max(EXTERNAL,key=levels[n].get)
        lines.append(f"- {n} 客外部均值最高为 {LABEL[ref]}（{levels[n][ref]:,.2f} U）。{status}。")
    lines+=["","本轮 8 个母例用于开发。表中区间按来源分别重采样母例，先在母例内平均两种子。"
            "冻结 V1、纯经济和四近邻 V2 的方法核验以及外部代理成本见预登记。"
            "三种外部方法的相对表现适用于该冷链任务和单核 60 秒预算。","",
            "GH 使用 Gehring–Homberger 的 C1_10_1、R1_10_1、RC1_10_1、R2_10_1；"
            "XLTW 使用 XLTW-Test-n1421、n1468、n1514、n1561 的作者顺序前缀。"
            "[GH 官方原件索引](../../paper_preparation_20261023/bottleneck_plan/unified_external_20261120/new_panel/raw/gh_source_urls.json) · "
            "[XLTW-Test 原件及来源](../confirmation500_01/ADMISSION.md) · [运行面板与共同初解](panel.json)","",
            "[逐种子终点](endpoints.csv) · [分来源结果](source_means.csv) · [外部协议](PROTOCOL.md) · [V2 判定](MODEL_COMPARISON.md)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines),flush=True)

if __name__=="__main__":
    run()
