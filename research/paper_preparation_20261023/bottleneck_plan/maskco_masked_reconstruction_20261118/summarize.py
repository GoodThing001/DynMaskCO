"""Summarize closed MASKCO research branches without pooling their comparison arms."""
import datetime as dt
import json
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/"run01"))
sys.path.insert(0,str(HERE/"run02"))
from report import interval,fmt,number
from midpoint import assess


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def cost_contributions(folder,left,right):
    rows=[read(f) for f in folder.glob("*.json")]
    scores={(r["case"],r["seed"],r["arm"]):r["endpoint_audit"] for r in rows}
    cases=sorted({r["case"] for r in rows},key=number)
    seeds=sorted({r["seed"] for r in rows})
    by_geometry={}
    for case in cases:
        samples=[]
        for seed in seeds:
            a,b=(scores[case,seed,arm] for arm in (left,right))
            terms={name:b[key]-a[key] for name,key in (("quality_U","quality_loss_value_U"),
                   ("distance_U","distance_km"),("refrigeration_U","refrigeration_cost_U"))}
            delta=a["net_benefit_U"]-b["net_benefit_U"]
            if abs(sum(terms.values())-delta)>1e-6:
                raise ValueError("Frozen 1 U/km cost components do not close")
            samples.append(dict(**terms,total_U=delta))
        by_geometry[case]={k:mean(r[k] for r in samples) for k in samples[0]}
    worst=min(cases,key=lambda c:by_geometry[c]["total_U"])
    return dict(mean={k:mean(r[k] for r in by_geometry.values()) for k in by_geometry[worst]},
                worst_case=worst,worst=by_geometry[worst])


def make():
    first=HERE/"run01"
    primary=read(first/"verified_summary.json")
    out=primary["panels"].get("A")
    base=out["summary"]["pairs"] if out else {}
    d=primary["mechanism"]
    end=read(first/"campaign_close.json")["closed_utc"]
    start=read(first/"budget.json")["start_utc"]
    fmt_time=lambda t:dt.datetime.fromisoformat(t.replace("Z","+00:00"))
    lines=["# MASKCO 掩码重构改进结果",""]
    if not out:
        lines.extend(["A 阶段未完整，主要终点为 NOT_COMPLETE。",""])
    else:
        a=base["BALANCED-BASE"];dist=base["BALANCED-DIST"]
        lines.extend([f'在 11 个已见 XTW 几何、两个配对搜索种子上，平衡监督相对原损失 **{fmt(a["mean_U"])} U**，改善 {a["positive"]}/11 个几何；相对距离排序 **{fmt(dist["mean_U"])} U**。A 的 66 条 60 秒终值已逐条独立复算。',""])
    if d:
        delta_hidden=100*(d["BALANCED"]["hidden"]-d["BASE"]["hidden"])
        delta_econ=100*(d["BALANCED"]["economic"]-d["BASE"]["economic"])
        delta_repair=d["BALANCED"]["repair"]-d["BASE"]["repair"]
        lines+=["| 在相同 22 处缺口上的配对指标 | 平衡监督减原损失 |","|---|---:|",
                f"| 遮蔽邻居前两名恢复率 | {fmt(delta_hidden)} 个百分点 |",
                f"| 经济最优可行插位 Top-8 命中率 | {fmt(delta_econ)} 个百分点 |",
                f"| 一次修复的完整路线净效益 | {fmt(delta_repair)} U |",""]
    total_cells=sum(v["summary"]["cells"] for v in primary["panels"].values())+(22 if primary["strong"] else 0)
    costs=primary["cost"].copy()
    extra=None
    closed=HERE/"run02/campaign_close.json"
    if closed.exists():
        state=read(closed);end=state["closed_utc"]
        lines+=["## 修复五客后的第二次条件预测",""]
        if state["status"]!="NOT_COMPLETE":
            rec=HERE/"run02/recovered/outputs"
            rows=[read(f) for f in sorted((rec/"cells").glob("*.json"))]
            spec=read(HERE/"run02/plan.json")
            cases=sorted(read(first/"development.json")["derived_instances"],key=number)
            seeds=spec["search_seeds"];arms=spec["arms"]
            for r in rows:
                if (abs(r["U"]-r["endpoint_audit"]["net_benefit_U"])>1e-7 or not r["endpoint_audit"]["independently_audited"]
                    or sorted(i for route in r["routes"] for i in route)!=list(range(1,101))):
                    raise ValueError("Missing valid frozen endpoint")
            extra=assess(rows,cases,seeds)
            logged=read(rec/"summary.json")
            if extra["pass_gate"]!=logged["pass_gate"] or any(abs(v["mean_U"]-logged["pairs"][k]["mean_U"])>1e-7 for k,v in extra["pairs"].items()):
                raise ValueError("Decoder summary differs from receipts")
            fixed=read(rec/"mechanism.json")
            ids={(r["case"],r["seed"],r["arm"]):r for r in fixed}
            if len(ids)!=66 or len(fixed)!=66:raise ValueError("Incomplete mechanism panel")
            fixed_delta=[];changed=0
            for c in cases:
                for s in seeds:
                    single,sham,new=[ids[c,s,a] for a in arms]
                    if single["routes"]!=sham["routes"] or not single["prefix"]==new["prefix"]==sham["prefix"]:
                        raise ValueError("Sham control differs")
                    fixed_delta.append(new["U"]-sham["U"])
                    changed+=new["routes"]!=sham["routes"]
            total_cells+=len(rows)
            extra["fixed_mean_U"]=mean(fixed_delta);extra["fixed_changed"]=changed
            am=out["summary"]["arm_means"]
            extra["vs_previous_distance_U"]=extra["means"]["REFRESH"]["U"]-am["DIST"]["U"]
            names={"REFRESH-REPLAY":"新状态第二次预测 − 重复原状态","REFRESH-SINGLE":"新状态第二次预测 − 单次预测","REPLAY-SINGLE":"重复原状态 − 单次预测"}
            extra["forward_attempts"]=sum(r["forwards"] for r in rows)
            extra["second_forwards"]=sum(r["second_forwards"] for r in rows)
            extra["task_route_requests"]=sum(r["requests"] for r in rows)
            extra["task_route_cache_misses"]=sum(r["misses"] for r in rows)
            extra["wall_s"]=logged["wall_s"];extra["cpu_s"]=logged["cpu_s"]
            lines+=[f'冻结原权重及 Top-8 经济解码。22 个共同起点的前五次放置均一致，重复原状态均精确复现单前向的最终路线。换为新状态后有 {changed}/22 个最终修复发生变化，固定一次修复均差 {fmt(mean(fixed_delta))} U。',"",
                    "| 60 秒配对 | 几何均差 U | 改善几何 | 种子 24700 / 24701，U | 最差几何，U | 整簇重采样 95% 描述区间，U |",
                    "|---|---:|---:|---:|---|---|"]
            for k,v in extra["pairs"].items():
                lo,hi=interval(v["geometries"].values()); c=min(v["geometries"],key=v["geometries"].get)
                lines.append(f'| {names[k]} | {fmt(v["mean_U"])} | {v["positive"]}/11 | {fmt(v["seeds"][seeds[0]])} / {fmt(v["seeds"][seeds[1]])} | n{number(c)}，{fmt(v["geometries"][c])} | [{fmt(lo)}, {fmt(hi)}] |')
            lines+=["","| 解码方式 | 平均净效益 U | 平均迭代 | 每单元前向及构造秒 |","|---|---:|---:|---:|"]
            for arm,name in zip(arms,("单次前向","中点重复旧状态","中点更新状态")):
                m=extra["means"][arm]
                lines.append(f'| {name} | {m["U"]:,.2f} | {m["iterations"]:.1f} | {m["forward_s"]:.2f} |')
            lines+=["",f'此分支的登记门槛要求新状态较重复旧状态至少 +15 U、较单次预测至少 +25 U，两个差额分别改善至少 7/11 个几何，且两个种子的均差均为正。判定为 **{state["status"]}**。与前一阶段同面板距离排序的描述性差额为 {fmt(extra["vs_previous_distance_U"])} U。',""]
        else:
            lines+=["该分支为 NOT_COMPLETE，保留已发生的记录。",""]
    else:
        for key in ("B",):
            if key in primary["panels"]:
                v=primary["panels"][key]["summary"]["pairs"]["BALANCED-BASE"]
                lines+=[f'第二训练根复核较原损失 {fmt(v["mean_U"])} U，改善 {v["positive"]}/11。',""]
        if primary["strong"]:
            for arm,v in primary["strong"]["pairs"].items():
                lines+=[f'同种子开发对照较 {arm} {fmt(v["mean_U"])} U，改善 {v["positive"]}/11。',""]
    breakdown={}
    if out:
        source=first/"recovered/A/cells"
        breakdown["平衡损失 − 原损失"]=cost_contributions(source,"BALANCED","BASE")
        breakdown["原损失 − 距离排序"]=cost_contributions(source,"BASE","DIST")
    if extra:
        source=HERE/"run02/recovered/outputs/cells"
        breakdown["新状态 − 重复旧状态"]=cost_contributions(source,"REFRESH","REPLAY")
        breakdown["新状态 − 单次预测"]=cost_contributions(source,"REFRESH","SINGLE")
    if breakdown:
        lines+=["## 净效益差来自哪些成本","",
                "各列取两种方法的成本差。正值表示左侧方法节省该项成本。三项之和等于同一完整终值的净效益差，距离成本按冻结的 1 U/km 计。","",
                "| 配对 | 几何等权品质损耗 U | 距离 U | 制冷 U | 合计 U | 最差几何及差额 U |",
                "|---|---:|---:|---:|---:|---|"]
        for name,stats in breakdown.items():
            m=stats["mean"]
            lines.append(f'| {name} | {fmt(m["quality_U"])} | {fmt(m["distance_U"])} | {fmt(m["refrigeration_U"])} | {fmt(m["total_U"])} | n{number(stats["worst_case"])}，{fmt(stats["worst"]["total_U"])} |')
        lines.append("")
    assembly=read(HERE/"inference_inputs/archived_input_results.json")
    if assembly["bitwise_equal"]:
        stats=assembly["cpu_measurements"]
        stable=stats["32_masks_per_incumbent"]["median_cpu_ms_per_call"]
        rotated=stats["rotate_six_archived_endpoints"]["median_cpu_ms_per_call"]
        lines+=["## MASKCO 推理输入的 CPU 开销","",
                f'在 {assembly["archived_endpoints"]} 个已审计终值、{assembly["checked_conditions"]:,} 组路线与掩码上，精简构造器交给模型的特征、邻接和时间步逐字节一致。它保留每次路线校验，缓存算例特征和当前完整路线邻接。离线计时以已审计分数查表，隔离输入构造的 CPU 成本。', "",
                "| 本地 CPU 回放 | 原构造，毫秒/次 | 精简构造，毫秒/次 |","|---|---:|---:|",
                f'| 每条路线连续使用 32 个掩码 | {stable["original"]:.3f} | {stable["inference_only"]:.3f} |',
                f'| 轮流使用六个已审计终值 | {rotated["original"]:.3f} | {rotated["inference_only"]:.3f} |',"",
                "这项回放的 GPU 前向、真实路线评价和计时求解均为 0。端到端收益需要在 5090 上用同权重和同掩码配对测量。[构造器](inference_inputs/base_inputs.py) · [逐轮计时](inference_inputs/archived_input_results.json)",""]
        server_receipt=HERE/"inference_inputs/server_replay_close.json"
        if server_receipt.is_file():
            server=read(HERE/"inference_inputs/server_input_results.json")
            cpu=server["cpu_measurements"]
            retained=cpu["32_masks_per_incumbent"]["median_cpu_ms_per_call"]
            rotating=cpu["rotate_six_archived_endpoints"]["median_cpu_ms_per_call"]
            end=read(server_receipt)["closed_utc"]
            lines+=["计时搜索释放 CPU 后，在同一台 5090 服务器、同一逻辑 CPU 上完成了相同的字节校验和 CPU 回放。",
                    f'稳定路线每次构造由 {retained["original"]:.3f} 降至 {retained["inference_only"]:.3f} 毫秒；轮换路线由 {rotating["original"]:.3f} 降至 {rotating["inference_only"]:.3f} 毫秒。[同机原始计时](inference_inputs/server_input_results.json)',""]
    elapsed=(fmt_time(end)-fmt_time(start)).total_seconds()
    lines+=["## 预算与结论范围","",
            f'从总目标起算到最后一批结果回收，墙钟共 **{elapsed:,.1f} / 18,000 秒**。完整 60 秒搜索与终值审计 **{total_cells}/132**，名义搜索时间 {total_cells*60:,} 秒。完成新训练权重 {len(primary["training"])} 个。']
    if extra:
        lines+=[f'解码分支墙钟 {extra["wall_s"]:,.1f} 秒、CPU {extra["cpu_s"]:,.1f} 秒；在线前向 {extra["forward_attempts"]:,} 次，其中第二次前向 {extra["second_forwards"]:,} 次。任务路线缓存记录 {extra["task_route_requests"]:,} 次调用、{extra["task_route_cache_misses"]:,} 次未命中。']
    if not primary["strong"]:
        lines+=["","本轮对冻结 ALNS 与完整经济邻域 R 的同期比较为 **NOT_RUN**。本轮几何均为历史开发面板，独立新几何为 **NOT_RUN**。"]
    if extra and not extra["pass_gate"] and not out["summary"]["pass_gate"]:
        lines+=["","## 研究判断","",
                f'保留原损失和单次 MASKCO 前向。与距离排序相比，原模型的一次完整修复净效益差为 {fmt(d["BASE"]["repair"]-d["DIST"]["repair"])} U，完整 60 秒净效益差为 {fmt(base["BASE-DIST"]["mean_U"])} U。重复预测旧状态消耗了搜索时间，更新为新状态改变了 {extra["fixed_changed"]}/22 个固定修复。两项模型改动均停止。',
                "下一项值得检验的机制是在八个插位里给最小新增里程位置留一个名额。当该位置已在原热图前八名时，沿用原名单。模型仍在每轮重构决定其余插位。先在共同掩码上统计名单实际改变的比例、减少的里程成本及损失的品质价值，再决定是否进行同时间比较。此规则是下一轮假设。"]
    if (HERE/"paired_geometry.png").is_file():
        lines+=["","![11 个几何上两个种子及其均值的 60 秒审计差额](paired_geometry.png)"]
    lines+=["","[总预算及两条互斥分支](总目标与预算.md) · [训练、遮蔽恢复和配对终值明细](run01/RESULTS.md) · [第二解码试验门槛](run02/plan.json)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    facts=dict(loss_stop=primary["stop"],decoder_stop=read(closed)["status"] if closed.exists() else "NOT_RUN",
               complete_searches=total_cells,nominal_search_s=total_cells*60,elapsed_through_recovery_s=elapsed,
               new_models=len(primary["training"]),independent_new_geometry="NOT_RUN",cost_contributions=breakdown,decoder=extra)
    (HERE/"program_close.json").write_text(json.dumps(facts,indent=2,allow_nan=False),encoding="utf8")
    print(json.dumps({k:v for k,v in facts.items() if k!="decoder"}))

if __name__=="__main__":make()

