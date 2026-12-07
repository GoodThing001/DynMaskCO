"""Summarize the five-hour research campaign from its retained receipts."""
import gzip
import json
from collections import defaultdict
from statistics import mean
from pathlib import Path

from summarize_campaign import collect

ROOT = Path(__file__).resolve().parent


def read(relative):
    path = ROOT / relative
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else None


def metrics(data):
    if not data or data.get("status") != "COMPLETE":
        return "NOT_COMPLETE" if data else "NOT_RUN"
    result = data["comparisons"]["ALNS"]
    lo, hi = result["interval"]
    return (f"均差 **{result['mean']['U']:+.6f} U**，"
            f"{result['improved']}/{len(result['by_geometry'])}几何改善，"
            f"最差{result['worst']:+.6f} U，描述95%区间[{lo:+.6f}, {hi:+.6f}]。"
            f"判定 `{data['decision']}`。")


def geometry_table(data):
    if not data:
        return "NOT_RUN"
    if data.get("status") != "COMPLETE":
        return "NOT_COMPLETE"
    rows = ["| 几何 | 候选−ALNS60 U |", "|---|---:|"]
    for name, value in data["comparisons"]["ALNS"]["by_geometry"].items():
        rows.append(f"| {name} | {value['U']:+.6f} |")
    return "\n".join(rows)


def seed_metrics(phase, data):
    if not data or data.get("status") != "COMPLETE":
        return None
    folder = ROOT / "long_tail_online" / phase
    plan = json.loads((folder / "plan.json").read_text(encoding="utf8"))
    blocks = defaultdict(dict)
    for cell in plan["cells"]:
        path = folder / "recovered/outputs/cells" / cell["id"] / "terminal.json.gz"
        terminal = json.loads(gzip.decompress(path.read_bytes()))
        blocks[(cell["geometry"], cell["block_seed"])][cell["arm"]] = terminal["final"]["net_benefit_U"]
    seeds = defaultdict(list)
    for (geometry, seed), arms in blocks.items():
        seeds[seed].append(dict(geometry=geometry, delta_U=arms["EJECTION"] - arms["ALNS"]))
    return {seed: dict(mean_U=mean(row["delta_U"] for row in rows),
                       improved=sum(row["delta_U"] > 1e-7 for row in rows),
                       tied=sum(abs(row["delta_U"]) <= 1e-7 for row in rows),
                       worsened=sum(row["delta_U"] < -1e-7 for row in rows),
                       geometries=len(rows), paired_deltas=rows)
            for seed, rows in sorted(seeds.items())}


def main():
    snapshot = collect()
    dev = read("long_tail_online/dev/summary.json")
    confirm = read("long_tail_online/confirm/summary.json")
    supported = bool(confirm and confirm.get("decision") == "CONFIRMATION_SUPPORTED"
                     and confirm.get("status") == "COMPLETE")
    sensitivity = {"dev": seed_metrics("dev", dev), "confirm": seed_metrics("confirm", confirm)}
    seed_text = "NOT_RUN"
    if sensitivity["confirm"]:
        seed_text = "；".join(f"种子{seed}均差{value['mean_U']:+.6f} U，"
                            f"{value['improved']}/{value['geometries']}改善"
                            for seed, value in sensitivity["confirm"].items())
    pair_ablation = read("long_paironly_screen/probe/summary.json")
    pair_text = "双路线/三路线消融：NOT_RUN。"
    if pair_ablation and pair_ablation["status"] == "COMPLETE":
        pair = pair_ablation["comparisons"]["archived_full_minus_paironly"]
        lo, hi = pair["interval"]
        pair_text = (f"最终组合的双路线/三路线消融22/22完成。相同归档起点与2秒预算下，"
                     f"完整双/三路线组合减仅双路线组合为{pair['mean']['U']:+.6f} U，"
                     f"{pair['improved']}/11几何改善，最差{pair['worst']:+.6f} U，"
                     f"描述95%区间[{lo:+.6f}, {hi:+.6f}]。"
                     "这是删除三路线组后整体流程的变化，也包含时间和枚举容量重新分配；"
                     "当前证据不足以把三路线组称为稳定的核心增益来源。")
    conclusion = ("当前组合通过本次预登记的独立几何确认，证据支持在该验证范围内相对ALNS60的正向增益。"
                  if supported else
                  "本轮尚未形成通过独立几何确认的稳定ALNS优势，开发与回放收益保留各自证据身份。")
    count = snapshot["counts"]
    elapsed = snapshot["wall_elapsed_s"]
    text = f"""# 五小时自主研究结果

{conclusion}

最后锁定的候选为 **ALNS58＋有界经济重组＋长路线2-opt*＋RR/SWAP**。ALNS运行至58秒，后续算子共享剩余2秒；长路线后缀交换最多使用其中1秒。每个被接受状态均在绝对60秒内完成独立审计，收尾复算单列计账。该候选属于ALNS增强方法；MASKCO学习核心未在本轮建立新的方法贡献。

## 最后候选的同批比较

开发：11个已见几何、每臂1个新种子14800、两臂共22单元。{metrics(dev)}

独立确认：9个保留几何、每臂2个种子14900/14901、两臂共36单元。{metrics(confirm)}

独立确认逐种子敏感性：{seed_text}。逐种子配对值见 `seed_sensitivity.json`，不作为新增或替代门槛。

开发门槛为几何等权均差≥25 U、至少8/11改善。确认门槛为均差≥25 U、至少7/9改善、几何整簇bootstrap描述95%区间下界>0。先按种子平均，再按几何等权；开发和确认不合并估计。n195不参与本轮数值确认。确认未通过时不更换配方或继续读取新几何。

### 开发逐几何结果

{geometry_table(dev)}

### 独立确认逐几何结果

{geometry_table(confirm)}

## 研究路线及完整结果

下表每行使用本阶段自己的比较对象。归档回放、不同种子的在线开发与独立确认分别解释，不能把跨行差值当作因果增量。

| 阶段 | 完成单元 | 比较对象 | 几何均差 U | 改善几何 | 判定 |
|---|---:|---|---:|---:|---|
| 初筛经济SWAP | 132（四臂） | 同起点继续旧流程 | +29.840493 | 9/11 | 选入在线开发 |
| C55＋经济SWAP在线 | 111 | 同批ALNS60 | +10.396790 | 6/11 | STOP_DEVELOPMENT |
| C50/C55时间分配 | 66 | C50−C55配对回放 | −11.136331 | 2/11 | 不推进C50 |
| 经济/距离排序 | 66 | 经济−距离排序 | +4.809349 | 6/11 | 机制证据 |
| 短ALNS暖启动 | 66 | 暖启动−原RR/SWAP | −15.350952 | 2/11 | 不推进 |
| 放开SWAP次数和时限 | 66 | ITER−原RR/SWAP | +3.769349 | 3/11 | 不推进 |
| ALNS55＋RR/SWAP回放 | 33 | 原归档ALNS60 | +6.678523 | 5/11 | 不推进 |
| ALNS55＋LABELLED/RR/SWAP回放 | 33 | 原归档ALNS60 | +53.682146 | 8/11 | 进入在线开发 |
| ALNS55组合在线 | 44 | 同批ALNS60 | +42.205221 | 7/11 | STOP_DEVELOPMENT |
| ALNS58组合回放 | 44（55/58两臂） | 原归档ALNS60 | +42.930115 | 7/11 | 进入新种子开发 |
| ALNS58组合在线 | 22 | 同批ALNS60 | +10.878113 | 3/11 | STOP_DEVELOPMENT |
| 长路线补充回放 | 22 | 原归档ALNS60 | +83.281825 | 10/11 | 进入新种子开发 |
| 长路线补充在线 | 22 | 同批ALNS60 | +46.732808 | 6/11 | STOP_DEVELOPMENT |
| 双／三路线组消融 | 22 | 完整组合−仅双路线 | +5.627568 | 3/11 | 开发机制证据 |

初筛同时包含PAIR和REORDER，两者相对继续旧流程分别为+23.791402 U（10/11）与+9.921816 U（7/11）。第一版111在线单元包含99个XTW单元及12个原R/RC保护单元；表中主指标为XTW。完整阶段指标和账目见 `campaign_snapshot.json`，各阶段原始 `summary.json`、`delivery_close.json`、`RECOVERY.json`和审计收据保留。

## 最有依据的机制解释

有界LABELLED处理总客户数≤13的路线组，长路线2-opt*只处理超过13客户的近邻路线对。两者覆盖不同的搜索范围。最终组合的归档筛查相对原58秒流程增加40.351709 U，其中长路线交换直接贡献35.865570 U，后续RR/SWAP增量为4.486139 U。16次接受中15次涉及多客户重分配，分布于6个几何；31轮完整受限扫描、1轮时间截断，完整候选在截断后经按时审计保留。

n115的3＋4客户后缀交换减少品质损失96.976387 U，同时增加距离费用14.474131 U和制冷费用1.406885 U，净增81.095371 U。n129的2＋2交换允许品质损失增加7.715301 U，换取距离费用下降72.018641 U和制冷费用下降7.000212 U，净增71.303552 U。严格经济目标需要同时评价这些取舍。

55→58秒回放的端点增量为5.159022 U，其中起点改善仅0.327517 U，尾段收益差4.831506 U。时间切换改变了后续路线结构和搜索路径，不能把全部改善归因于延长ALNS。

机制细节、逐动作客户变化和计数见 [长路线机制报告](long_tail_screen/MECHANISM.md) 与 [LABELLED机制报告](alns_labelled_screen/MECHANISM.md)。这些机制结果来自开发归档，独立确认没有额外算子消融。

{pair_text}

### 新种子的收益为何变小

最终在线开发的精确分解为：46.732808 U＝58秒起点差−0.005917 U＋尾段直接收益47.211695 U−ALNS最后2秒机会成本0.472970 U。10/11配对的58秒起点路线完全一致。n110与n115贡献全部正收益的89.46%，其余几何的增量普遍较小。

长路线算子的直接均收益从开发回放35.865570 U降至新种子1.910907 U；该新种子11例均未触发长路线时间或请求截断，10例未接受改善，其中n110、n125没有满足>13客户的路线对。RR有2例、SWAP有9例时间截断，但未探索候选的收益为UNKNOWN，不能把全部门槛失败归因于截断。

n115本批相对ALNS增加104.010387 U，来自RR把13条路线减为12条。n125仅增加0.377926 U，来自native重组；其44条路线各为1–5客户，长路线算子不适用，RR/SWAP完成注册的有界扫描后无改善。该结果表明收益依赖具体起点，不能把一次回放收益当作跨种子保证。详见 [在线诊断](long_tail_online/dev/DIAGNOSTIC.md)。

已有重复种子的进一步拆分见 [在线种子稳定性复核](在线种子稳定性复核.md)。C55＋经济SWAP三个种子的均差为+31.107161、−12.770329、+12.853538 U，仅3/11几何在三个种子中均改善。ALNS55＋经济尾段两个种子的均差为+24.647614、+59.762827 U，仅4/11几何在两个种子中均改善；n125分别为+0.377926和+244.019326 U。两个ALNS58候选各只有一个在线种子，跨种子稳定性未检验。这些拆分不改变原门槛或停止决定。

可视化：[同批开发结果]({(ROOT / 'figures/paired_comparison.svg').as_posix()})；[两个严格经济取舍]({(ROOT / 'figures/economic_tradeoffs.svg').as_posix()})。

## 费用、完整性与边界

授权起点为2026-11-15 08:03:50 UTC，截止13:03:50 UTC。本汇总时实际经过 **{elapsed:.3f}秒（{elapsed / 3600:.3f}小时）**。已关账阶段完成 **{count.get('complete', 0)}** 个单元；模型加载累计 **{count.get('load_sessions', 0)}** 次，新增训练 **0**。最后的ALNS组合阶段均为单CPU、无权重和前向；最早C55在线阶段使用共享5090。实际请求量如下，前向尝试与路线请求分开计数：

```json
{json.dumps(snapshot['request_totals'], ensure_ascii=False, indent=2)}
```

完成单元分为550个回放／消融与199个在线单元，独立确认0。各已完成阶段的独立审计及账本重建均通过，原件见总快照。所有数值作业均已退出；最终候选触发预登记停止条件，剩余时间不足以完成新的候选开发和独立确认，保留未使用额度。未运行方案不计作零收益，不与完成结果混算。正式outer-test保持关闭，未标记METHOD_FINAL，未提交或推送代码。

## 论文证据范围

本轮的统一在线主对照为ALNS60。最终候选相对C60、LABELLED、原不驱逐方法的完整同批比较为 **NOT_RUN**；不能据本轮声称超过全部基线。最终候选的独立机制消融、扩大种子重复和原R/RC回归保护同样为 **NOT_RUN**。9个保留几何的条件确认没有启动，n195也未参与本轮数值评价。

ALNS、RR、SWAP*与2-opt*均有既有研究基础。当前LABELLED保留原路线内客户相对顺序，并有组规模、列长度、时间、前缀及邻近组限制；给定生成列池的划分DP可求该列池最佳覆盖，不能宣称整个邻域全局最优。现有证据支持的贡献范围、原始文献及仍需补充的对照见 [论文证据边界](论文证据边界.md)。研究结果不能替代论文新颖性审查或发表决定。

## 后续研究优先项

理论材料已补充[前缀支配充分条件](前缀支配充分条件.md)，给出冻结模型与精确实数语义下的后缀可行性、净效益支配及有限折点检查证明。它不替代跨种子与独立几何验证，也不认证浮点实现或有限时间完整邻域最优性。

优先区分“同一机制只对部分起点有效”与“固定顺序挤占后段时间”两种解释。前者已有完整扫描无改善和跨种子收益分化支持；后者只记录到截断，尚无配对因果证据。下一轮应在已见开发几何与多个固定种子上，对同一归档起点比较完整组合、native＋RR以及按结构适用性分配时间的版本，共用相同2秒预算和严格审计；同时记录候选池完成度、直接增益、ALNS机会成本和逐种子覆盖率。先获得重复开发证据，再锁定配方进入保留几何。该建议尚未执行，不延续本次已关账预算。
"""
    (ROOT / "RESULTS.md").write_text(text, encoding="utf8")
    (ROOT / "seed_sensitivity.json").write_text(
        json.dumps(sensitivity, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    (ROOT / "campaign_snapshot.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    incomplete = [row["stage"] for row in snapshot["stages"] if row["status"] == "NOT_COMPLETE"]
    close = dict(closed_utc=snapshot["snapshot_utc"],
                 status="NOT_COMPLETE" if incomplete else "COMPLETE",
                 execution_status="NOT_COMPLETE" if incomplete else "COMPLETE",
                 scientific_decision=(confirm or dev or {}).get("decision", "NOT_COMPLETE"),
                 decision=(confirm or dev or {}).get("decision", "NOT_COMPLETE"),
                 closure_reason="REGISTERED_DEVELOPMENT_GATE_FAILED" if not confirm else "CONFIRMATION_CLOSED",
                 independent_confirmation_supported=supported,
                 independent_mechanism_ablation="NOT_RUN", method_final=False,
                 publication_ready=False, deadline_utc=snapshot["deadline_utc"],
                 wall_used_s=elapsed, within_five_hours=elapsed <= 18000,
                 unused_wall_capacity_s=max(0, 18000-elapsed),
                 counts=count, completed_stage_request_totals=snapshot["request_totals"],
                 incomplete_stages=incomplete)
    (ROOT / "campaign_close.json").write_text(
        json.dumps(close, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(close, ensure_ascii=False))


if __name__ == "__main__":
    main()
