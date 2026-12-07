"""Reconstruct the research report from completed training, solves and audit receipts."""
import datetime as dt
import json
from pathlib import Path
from statistics import mean
import numpy as np

from panel_report import paired_summary

HERE=Path(__file__).resolve().parent
REC=HERE/"recovered"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def number(case):
    return int(case.split("_")[1][1:])


def interval(values):
    x=np.array(list(values),dtype=float)
    rng=np.random.default_rng(20261118)
    samples=rng.choice(x,size=(20000,len(x)),replace=True).mean(axis=1)
    return list(map(float,np.quantile(samples,[.025,.975])))


def fmt(value):
    return f"{value:+,.2f}"


def data_for(stage,cases,seeds,arms):
    rows=[read(p) for p in sorted((REC/stage/"cells").glob("*.json"))]
    out=paired_summary(rows,cases,seeds,arms)
    recorded=read(REC/stage/"summary.json")
    if recorded["pass_gate"]!=out["pass_gate"]:
        raise ValueError("Recorded gate disagrees with cells")
    for k,v in out["pairs"].items():
        if abs(v["mean_U"]-recorded["pairs"][k]["mean_U"])>1e-7:
            raise ValueError("Pair reconstruction differs")
    for row in rows:
        if (not row["endpoint_audit"]["independently_audited"] or row["selected_s"]>60 or
            abs(row["U"]-row["endpoint_audit"]["net_benefit_U"])>1e-7 or
            sorted(v for route in row["routes"] for v in route)!=list(range(1,101))):
            raise ValueError("Incomplete endpoint audit")
    for c in cases:
        for s in seeds:
            routes=[r["initial_routes"] for r in rows if r["case"]==c and r["seed"]==s]
            if any(x!=routes[0] for x in routes):
                raise ValueError("Initial routes differ")
    return rows,out,recorded


def mechanism(cases,seeds,arms):
    raw=read(REC/"A/mechanism.json")
    ids={(r["case"],r["seed"],r["arm"]) for r in raw}
    if ids!={(c,s,a) for c in cases for s in seeds for a in arms} or len(raw)!=len(ids):
        raise ValueError("Incomplete common reconstruction panel")
    metrics={}
    for arm in arms:
        selected=[r for r in raw if r["arm"]==arm]
        def conditions(rows):
            if not sum(r["economic_eligible"] for r in rows):
                raise ValueError("No feasible non-singleton comparator")
            return dict(hidden=sum(r["hidden_hit_mass"] for r in rows)/sum(r["hidden_total_mass"] for r in rows),
                        economic=sum(r["economic_hits"] for r in rows)/sum(r["economic_eligible"] for r in rows),
                        repair=mean(r["repair_U"] for r in rows),
                        repair_vs_reference=mean(r["repair_U"]-r["reference_U"] for r in rows))
        by_geo={c:conditions([r for r in selected if r["case"]==c]) for c in cases}
        metrics[arm]={k:mean(x[k] for x in by_geo.values()) for k in next(iter(by_geo.values()))}
        metrics[arm].update(eligible=sum(r["economic_eligible"] for r in selected),hits=sum(r["economic_hits"] for r in selected))
    return metrics


def main():
    budget=read(HERE/"budget.json")
    close=read(HERE/"campaign_close.json")
    statuses=close["state"]
    method_names={"BASE":"原损失 MASKCO","BALANCED":"平衡损失 MASKCO","DIST":"距离排序"}
    cases=sorted(read(HERE/"development.json")["derived_instances"],key=number)
    seeds=budget["stage_A"]["search_seeds"]
    active=[s for s in ("A","B") if statuses.get(s,{}).get("status")=="COMPLETE"]
    book={}
    all_rows=[]
    for stage in active:
        rows,summary,record=data_for(stage,cases,seeds,budget["stage_"+stage]["arms"])
        all_rows+=rows
        book[stage]=dict(summary=summary,record=record)
    models={}
    for repeat in (0,1):
        path=REC/f"train_{repeat}/completion.json"
        if path.exists():
            model=read(path)
            rows=[json.loads(txt) for txt in (path.parent/"metrics.jsonl").read_text().splitlines()]
            if [r["step"] for r in rows]!=list(range(1,1441)) or not all(r["updated_parameter_leaves"]>0 for r in rows):
                raise ValueError("Incomplete trained model")
            models[str(model["root"])]=model
    diag=mechanism(cases,seeds,budget["stage_A"]["arms"]) if (REC/"A/mechanism.json").exists() else None
    strong=read(REC/"strong/summary.json") if (REC/"strong/summary.json").exists() else None
    start=dt.datetime.fromisoformat(budget["start_utc"].replace("Z","+00:00"))
    end=dt.datetime.fromisoformat(close["closed_utc"])
    cost=dict(total_wall_s=(end-start).total_seconds(),training_wall_s=sum(x["wall_s"] for x in models.values()),
              training_cpu_s=sum(x["cpu_s"] for x in models.values()),
              panel_wall_s=sum(v["record"]["wall_s"] for v in book.values()),panel_cpu_s=sum(v["record"]["cpu_s"] for v in book.values()),
              registered_search_s=len(all_rows)*60,solve_cpu_s=sum(r["cpu_s"] for r in all_rows),
              forwards=sum(r["forwards"] for r in all_rows),task_route_requests=sum(r["requests"] for r in all_rows),
              task_route_cache_misses=sum(r["misses"] for r in all_rows))
    out=dict(stop=close["status"],training=models,panels=book,mechanism=diag,strong=strong,cost=cost)
    (HERE/"verified_summary.json").write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf8")
    lines=["# MASKCO 可见边与遮蔽边平衡监督实验","",f'**{close["status"]}**。']
    for s in active:
        a=book[s]["summary"]; d=a["pairs"]["BALANCED-BASE"]
        lines.append(f'{s} 阶段平衡损失相对同根原损失的 60 秒几何等权差为 **{fmt(d["mean_U"])} U**，改善 **{d["positive"]}/11** 个几何。')
    lines+=["","| 阶段 | 完整性 | 判定 |","|---|---|---|"]
    for s in ("train0","A","train1","B","strong"):
        state=statuses.get(s)
        if state is None:
            count,decision="NOT_RUN","未触发"
        elif s.startswith("train") and state["exit"]=="0":
            count,decision="1,440/1,440 步","权重已导出"
        elif s in book:
            count=str(book[s]["summary"]["cells"])+" 个搜索与终值审计"
            decision="通过" if book[s]["summary"]["pass_gate"] else "停止此配方"
        elif s=="strong" and strong:
            count,decision="22 个搜索与审计","通过" if strong["pass_gate"] else "停止"
        else:
            count,decision="NOT_COMPLETE","保留部分费用与记录"
        lines.append(f"| {s} | {count} | {decision} |")
    if active:
        lines+=["","## 60 秒净效益","","每个算例先平均两个搜索种子，再对 11 个开发几何等权。区间固定两个搜索种子，对几何整簇重采样 20,000 次。","","| 阶段与配对 | 均差 U | 改善几何 | 种子 24700 / 24701，U | 最差几何，U | 最差单块，U | 描述性 95% 区间，U |","|---|---:|---:|---:|---|---|---|"]
        for s in active:
            for label,p in book[s]["summary"]["pairs"].items():
                lo,hi=interval(p["geometries"].values())
                c=p["worst_geometry"]; wc,ws,wv=p["worst_block"]
                a,b=label.split("-")
                lines.append(f'| {s}，{method_names[a]} − {method_names[b]} | {fmt(p["mean_U"])} | {p["positive"]}/11 | {fmt(p["seeds"][seeds[0]])} / {fmt(p["seeds"][seeds[1]])} | n{number(c)}，{fmt(p["geometries"][c])} | n{number(wc)}/{ws}，{fmt(wv)} | [{fmt(lo)}, {fmt(hi)}] |')
        lines+=["","| A 阶段方法 | 60 秒平均净效益 U | 平均完成迭代 | 每单元神经输入构造、前向及热图归一化，秒 |","|---|---:|---:|---:|"]
        for arm,m in book["A"]["summary"]["arm_means"].items():
            lines.append(f'| {method_names[arm]} | {m["U"]:,.2f} | {m["iterations"]:.1f} | {m["forward_s"]:.2f} |')
        lines+=["","距离排序每个单元首次使用时构造距离矩阵，该时间计入 60 秒。"]
    if diag:
        lines+=["","## 同一处缺口的重构质量","","11 个几何各取两个共同掩码，输入为既有优质路线。前两名邻居恢复率按遮蔽正标签的权重计算。经济命中以存在既有路线可行插位为分母，排除无条件单客开车；表中两项百分比在几何内合并两个掩码后等权。","","| 排序 | 遮蔽邻居恢复率 | 经济最优插位 Top-8 命中率 | 命中 / 可行数 | 一次修复相对原优质解，U |","|---|---:|---:|---:|---:|"]
        for arm,data in diag.items():
            lines.append(f'| {method_names[arm]} | {data["hidden"]:.2%} | {data["economic"]:.2%} | {data["hits"]}/{data["eligible"]} | {fmt(data["repair_vs_reference"])} |')
    if strong:
        lines+=["","## 同种子强基线",""]
        for arm,p in strong["pairs"].items():
            lines.append(f'平衡损失相对 {arm} 为 {fmt(p["mean_U"])} U，改善 {p["positive"]}/11 个几何。')
    lines+=["","## 费用与适用范围","",
            f'总墙钟 {cost["total_wall_s"]:,.1f} / 18,000 秒（起算至本地回收）。已导出 {len(models)} 个新权重，训练墙钟 {cost["training_wall_s"]:,.1f} 秒，训练进程 CPU {cost["training_cpu_s"]:,.1f} 秒。完整 MASKCO/距离面板共 {len(all_rows)} 个 60 秒单元，名义搜索 {cost["registered_search_s"]:,} 秒，整个已完成面板进程墙钟 {cost["panel_wall_s"]:,.1f} 秒、CPU {cost["panel_cpu_s"]:,.1f} 秒。',
            "",f'完整在线单元内发起神经前向 {cost["forwards"]:,} 次；任务路线缓存记录 {cost["task_route_requests"]:,} 次调用、{cost["task_route_cache_misses"]:,} 次未命中。此项计数覆盖 task.route 接口，初始化器直接调用模型、独立审计以及预热另行执行。']
    lines+=["","本轮新权重的启动脚本给训练与编译分配 CPU 0–3；归档原权重采用单 CPU 更新。配对锁定模型初始化、教师、掩码顺序、优化器和更新次数。计时搜索统一绑定 CPU 0，共享 GPU 0。"]
    if strong:lines.append(f'强基线另外使用墙钟 {strong["wall_s"]:.1f} 秒、CPU {strong["cpu_s"]:.1f} 秒。')
    lines+=["","开发门槛为平衡损失相对原损失至少 +25 U、至少 7/11 几何改善，A 还要求相对距离排序均差为正。B 还要求两种子均差均为正。此前已见几何只支持开发判断。","",
           "[预算与实验设计](执行方案.md) · [配对汇总与费用](verified_summary.json) · [阶段关账](campaign_close.json)"]
    if "2000" in models:
        lines+=["","[根 2000 的训练收据](recovered/train_0/completion.json) · [新权重元数据](recovered/train_0/checkpoint/checkpoint.json) · [逐步训练记录](recovered/train_0/metrics.jsonl)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(json.dumps(dict(stop=close["status"],training_roots=list(models),active=active,wall_s=cost["total_wall_s"])))

if __name__=="__main__":
    main()

