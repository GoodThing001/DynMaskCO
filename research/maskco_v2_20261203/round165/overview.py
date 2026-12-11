"""Assemble the research report from the audited primary and field experiments."""
import json
import gzip
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
EXT=["cached_ALNS","ALNS+","NDS-Econ","PyVRP-HGS"]
LABEL={"cached_ALNS":"缓存 ALNS","ALNS+":"增强 ALNS","NDS-Econ":"NDS-Econ","PyVRP-HGS":"PyVRP-HGS"}


def fixed():
    locks=json.loads((HERE/"fresh/methods.json").read_text())
    result=[]
    for source,title,sub in (("fresh","XLTW","verify01"),("field","Routific","field01")):
        folder=HERE/source/sub
        raw=pd.read_csv(folder/"endpoints.csv")
        effects=pd.read_csv(folder/"effects.csv")
        costs=pd.read_csv(folder/"cost_effects.csv")
        for n,data in raw.groupby("N"):
            primary=locks[str(n)]["primary"]
            averages=data.groupby(["source","mother","arm"]).end_U.mean().groupby(["source","arm"]).mean().groupby("arm").mean()
            ref=averages[EXT].idxmax()
            def from_to(left,right,metric="U60"):
                return effects[(effects.N==n)&(effects.left==left+"/fixed")&(effects.right==right+"/fixed")&
                               (effects.metric==metric)].iloc[0]
            strong=from_to(primary,ref)
            loss=costs[(costs.N==n)&(costs.left==primary+"/fixed")&(costs.right==ref+"/fixed")].iloc[0]
            result.append(dict(name=title,N=n,mothers=data.mother.nunique(),income=averages[primary],ref=LABEL[ref],
                               vs_v1=from_to(primary,"v1")["mean"],vs_v2=from_to(primary,"current_v2")["mean"],
                               own=from_to(primary,"economic")["mean"],strong=strong["mean"],lo=strong.lo,hi=strong.hi,
                               wins=strong.wins,ties=strong.ties,losses=strong.losses,loss_cut=loss.relative_loss_reduction_pct,
                               heat_initial=from_to("heatmap_start",primary,"start_U")["mean"],
                               heat_final=from_to("heatmap_start",primary)["mean"],
                               nearest_initial=from_to("nearest_start",primary,"start_U")["mean"],
                               nearest_final=from_to("nearest_start",primary)["mean"]))
    return pd.DataFrame(result)


def main():
    a=fixed()
    a.to_csv(HERE/"headline.csv",index=False)
    e=HERE/"extended/extended01"
    test=json.loads((e/"audit.json").read_text())
    decomposed=pd.read_csv(e/"primary_by_mother.csv").mean(numeric_only=True)
    ext=pd.read_csv(e/"effects.csv")
    primary="reuse_spatial18/fixed"
    def contrast(l,r,metric):
        return ext[(ext.left==l)&(ext.right==r)&(ext.metric==metric)].iloc[0]
    strong=contrast(primary,"cached_ALNS/fixed","U60")
    economic=contrast(primary,"economic/fixed","U60")
    heat=contrast("heatmap_start/fixed",primary,"U60")
    perm=contrast("heatmap_start/fixed","permuted_heat/fixed","U60")
    t=pd.read_csv(HERE/"adaptive_summary.csv")
    exact=pd.read_csv(HERE/"external_sign_tests.csv")
    bounds=pd.read_csv(HERE/"bounds/fresh_gaps.csv")
    tighter=pd.read_csv(HERE/"bounds/fragments/gap100.csv")
    new100=tighter[tighter.panel=="fresh"].set_index("case")
    for col in ("benefit_upper_U","loss_gap_pct"):
        hundred=bounds.N==100
        bounds.loc[hundred,col]=bounds.loc[hundred,"case"].map(new100[col])
    rates=bounds.groupby("N").loss_gap_pct.mean()
    negative=bounds[bounds.benefit_upper_U<0]
    passing=exact[exact.holm_p<=.05]
    findings="、".join(f"{r.source.replace('fresh','XLTW').replace('field','Routific')} {r.N} 客" for r in passing.itertuples()) or "无"
    lines=["# MASKCO V2 多规模冷链优化结果","",
           "百客使用经济构造和最近邻两次开局，各分配 30 秒。500、1000 客从严格经济初解出发，复用不变路线的定价，并在停滞时选择随机锚及其十七个最近客户重启。所有规模均独立读取原始实例，ALNS 仅用于外部对照。","",
           f"单列的 500 客主检验覆盖 30 个此前未入组的 XLTW 母例。与全程严格重插的缓存 ALNS 相比，"
           f"全配方平均 {strong['mean']:+,.2f} U（母例分层 95% 描述区间 [{strong.lo:+,.2f}, {strong.hi:+,.2f}]），"
           f"{test['wins']} 胜、{30-test['non_ties']} 平、{test['non_ties']-test['wins']} 负，预登记单侧精确符号检验 p={test['exact_one_sided_p']:.4g}。"
           f"两臂从同一个经济初解开始时，本轮配方相对改动前经济搜索仍提高 {economic['mean']:,.2f} U，{economic.wins:.0f}/30 个母例改善。"
           f"用真实热图替换同配方的经济开局，60 秒差额 {heat['mean']:+,.2f} U。真实热图对打乱热图为 {perm['mean']:+,.2f} U。"
           "[独立 30 母例与热图负对照](extended/RESULTS.md) · [30 母例配对图](extended/paired_mothers.pdf)","",
           "## 两个新面板的固定 60 秒结果","",
           "各母例先平均两颗种子，XLTW 的两个母例尺寸层等权。相同母例的三个顺序前缀分档解释。表中差额为新 V2 减去各对照的严格车队净效益，U 为冻结模型的价值单位。等价损失成本为品质折损、里程费和制冷费之和。每个实例必须送达全部订单，因此减少 1 U 损失就能增加 1 U 净效益，表中百分比以对照组的损失成本为基数。500、1000 客的 V1 对照沿用冻结检查点与求解策略并适配输入规模。改动前经济配方已从原始实例独立构造，故该列衡量本轮新增模块。","",
           "| 来源 | 客数 | 母例 | 新 V2 净效益 U | 对冻结 V1 ΔU | 对原四近邻 V2 ΔU | 对改动前经济配方 ΔU | 最强外部对照 | 对最强外部 ΔU | 胜/平/负 | 等价损失成本降幅 |",
           "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
    for x in a.itertuples(index=False):
        lines.append(f"| {x.name} | {x.N} | {x.mothers} | {x.income:,.2f} | {x.vs_v1:+,.2f} | {x.vs_v2:+,.2f} | "
                     f"{x.own:+,.2f} | {x.ref} | {x.strong:+,.2f} | {int(x.wins)}/{int(x.ties)}/{int(x.losses)} | {x.loss_cut:+.2f}% |")
    lines+=["",f"三十个额外 XLTW 母例相对缓存 ALNS 的 {strong['mean']:,.2f} U 增益中，减少里程费 {decomposed.distance_cost:,.2f} U、"
            f"品质折损 {decomposed.quality_loss:,.2f} U、制冷费 {decomposed.cold:,.2f} U，平均少用 {decomposed.vehicles:.2f} 辆车。"
            "在 Routific 的 500 客主批，同一对照下 V2 则平均多派 1.75 辆车，以缩短货龄、降低品质折损，获得 234.02 U 净增益。"
            "[三十母例成本分解](extended/extended01/primary_by_mother.csv) · [运营实例成本分解](field/RESULTS.md)","",
            "固定各法已经得到的车队，让货值、每公里费用、每分钟制冷费用分别上浮或下浮 20%。每种价格下从四项登记的外部方法中重新选出最强对照，两个面板的三个规模在八种组合下都维持平均领先。Routific 百客的平均优势介于 11.85 和 17.77 U。该分析衡量已得车队对价格的敏感性。"
            "[六组价格敏感性及解质量上界](前瞻验证明细.md)"]
    lines+=["","最强外部对照按每个面板、每个规模从增强 ALNS、缓存 ALNS、NDS-Econ 和 PyVRP-HGS 中取同预算平均净效益最高者。"
            "三档对照使用同一评价器。PyVRP 在候选生成时使用距离与行驶时长费用，输出车队再按冷链总净效益复算。"
            f"Routific 运营实例只覆盖三个仓库地理组。对每个规模要求同时胜过四个外部对照，并对六项规模与来源主张作 Holm 校正，校正后通过 0.05 水平的组合为{findings}。"
            "[两面板效应量与区间](前瞻验证明细.md) · [按母例或地理组的检验](external_sign_tests.csv) · [配对图](paired_effects.pdf)","",
            "固定主批在区组开始时共享库、模型和参考算法的实例特定预热，各臂重新从原始客户计 60 秒。为测量无需实例预求解时的表现，另用新种子做了 70 个直接计时端点。"
            "对缓存 ALNS，XLTW 的 100、500、1000 客分别提高 113.69、1,599.82、3,896.30 U，Routific 分别提高 17.72、240.27、352.56 U。"
            "该批计入实际构造与搜索，通用库和尺寸函数的装载另计。[原始输入直接计时](deployment/RESULTS.md) · [主批准备时长与方法](前瞻验证明细.md)","",
            "## 什么改进了终点","",
            "在八个开放母例上，定价复用让 500 客达到原经济内核 60 秒终值的中位时间从 57.36 降到 34.65 秒。两臂均跑满 60 秒，100 客逐种子持平，500、1000 客分别增加 104.28、615.80 U。"
            "在单独的组合试验中，把复用后的随机小组改成纯空间十八客，500、1000 客再提高 715.43、1,597.94 U。前者少用 3.69 辆车、少付 1,159.85 U 里程费，同时增加 549.75 U 品质折损。后者对应少用 5.31 辆车、少付 1,758.35 U 里程费、增加 336.03 U 品质折损。"
            "各数值来自各自配对的独立种子批次。[内核消融](kernel/RESULTS.md) · [重启消融](combined/RESULTS.md)","",
            "在八个新 XLTW 母例上，固定复用内核，纯空间十八客相对原有小组重启在 500、1000 客分别增加 772.50、1,636.82 U，两档均 8/8 胜。"
            "同样采用十八客时，纯空间组相对混合线路组分别为 −95.60、−27.19 U，两个区间均跨零。当前证据支持扩大停滞重启的规模，分组细则仍有优化空间。[新母例组件对照](fresh/RESULTS.md)","",
            "### 开局和学习的独立贡献","",
            "| 来源 | 客数 | 最近邻对经济初解 ΔU | 最近邻对经济 60 秒 ΔU | 冻结热图对经济初解 ΔU | 冻结热图对经济 60 秒 ΔU |",
            "|---|---:|---:|---:|---:|---:|"]
    for x in a.itertuples(index=False):
        lines.append(f"| {x.name} | {x.N} | {x.nearest_initial:+,.2f} | {x.nearest_final:+,.2f} | {x.heat_initial:+,.2f} | {x.heat_final:+,.2f} |")
    lines+=["","三臂只改变第一次构造，共用同一后段搜索与严格评价器。500 客的 185,668 个插入标签中，加入冻结热图将网络的单步遗憾从 2.61 降至 2.06 U，自主初解对纯经济网络提高 139.49 U，但相对解析经济排序低 117.90 U。"
            "另在独立整局比较中，对同一候选实算后八客，使初解相对距离构造提高 2,832.06 U，60 秒反降 209.72 U。对齐后续搜索时长，仍低 202.15 U。"
            "同父解选组模型虽能改善离线标签，整局对同计算量的第一候选落后 153.56 U（0/8 胜）。"
            "[学习插入消融](insertion/RESULTS.md) · [初解收益保留](lookahead/RESULTS.md) · [整局选组](policy/RESULTS.md) · [百客第三次热图开局](portfolio_heat/RESULTS.md)","",
            "末两秒用历史可行路线做集合划分，在开放 500、1000 客相对正常搜索分别高 5.23、35.33 U，未满足两个来源同时改善的条件。"
            "[末段重组](terminal_pool/RESULTS.md) · [两客严格经济分组](pair_group/RESULTS.md)","",
            "## 自适应和实际运营条件","",
            "共同停机规则从第 60 秒开始，每 15 秒为一窗，连续三窗各改善至多 0.1 U/客即停，最长 180 秒。下表为逐母例配对的返回时间差中位数，以及自适应终值减自身固定 180 秒终值。","",
            "| 面板 | 客数 | 中位返回秒数 | 中位节时秒数 | 对自身固定 180 秒 ΔU | 同规则对缓存 ALNS ΔU |",
            "|---|---:|---:|---:|---:|---:|"]
    for x in t[t.arm=="reuse_spatial18"].itertuples(index=False):
        lines.append(f"| {x.panel} | {x.N} | {x.adaptive_median_wall_s:.2f} | {x.median_seconds_saved:.2f} | "
                     f"{x.mean_utility_vs_fixed180:+,.2f} | {x.vs_cached_adaptive_U:+,.2f} |")
    lines+=["","两次计时各自从原实例开始。停止时刻说明继续计算的边际收益，不证明全局最优。"
            "[完整停止实验](自适应结果.md) · [可证净效益上界](bounds/BOUND.md)","",
            "Routific 来自真实配送订单与班次，四个运营母例有三个匿名仓库地理组。千客档只有三个母例。每个实例所有客户的需求相同，千客合计 15.40–19.27 吨，低于一辆 20 吨车的容量。"
            "在直接计时批次，500 客对缓存 ALNS 的平均优势 240.27 U 对应多用 1.50 辆车。每辆新增出车费达到 160.18 U 时，两组已得车队的平均净效益持平。"
            "两种子主批的运营实例上，500、1000 客对当档最强外部法分别少损失 264.45、322.91 U 的品质价值，平均多用 1.75、2.17 辆车。"
            "用来源的有向道路行驶时长重新排定原车队，100、500、1000 客可行的 V2 完整车队仅为 3/4、1/4、0/3。"
            "[派车成本](派车成本.md) · [道路时长复核](field/道路时长复核.md) · [原始数据](https://github.com/routific/route-quality-benchmark/tree/ab0f89e0b24c00d5888379c8bdf81e4626b3bf6c/datasets/public-benchmark)","",
            "## 投稿判断与改进优先级","",
            "以严格经济目标下的冷链优化为主线，当前已具备方法实现、同预算外部比较、跨规模终值和运营迁移诊断。若论文要主张 MASKCO 的学习部件是主要创新，需要在同一强搜索下给出可重复的独立终值增益。较好的初解、单步预测或整套 V2 对旧 V1 的优势不能替代此项证据。","",
            "1. **把道路限车版本带到新运营商。** 在原始有向路网时间、实际可用车辆数和出车费用下，同时报告完整可行率及净效益。获取实际公斤、路线公里、班次与费用，匹配交付时的品质或货损、车载温度和制冷能耗。按运营区域或配送日留外确认。雅典公开药品运营数据含真实公斤与道路矩阵，九个自然规模配送日可作补充来源。"
            "[运营数据核对](data_scope/雅典运营数据.md)","",
            "2. **先在 500 客学习何时并线、何时分车保质。** 以已通过验证的十八客空间重启为参照，在同一停滞车队上分别尝试并车省里程、拆分高货值或紧时窗客户。两臂使用相同剩余时间与随机流，标签取共同截止点的完整车队净效益差。记录时窗余量、受影响货量、可用车数、固定出车费和预计里程变化，增加即时收益较低但后续反超的训练状态。用新的开发母例训练，保留解析经济排序、纯空间、无热图和打乱热图对照。冻结权重后，用另一个独立来源检验含推理开销的 60 秒终值。","",
            "3. **收紧解质量与外部比较。** 百客已有可验证的分段界，仍需原目标的精确解或更紧上下界。在 HGS 的候选移动中直接评价品质折损与冷费，并与缓存 ALNS、目标对齐的 OR-Tools 一起在实际道路与车数限制下比较。报告可证界与车辆、品质、运输、制冷分项。"
            "真实区域数是目前限制应用外推的主要样本量。新增随机种子只衡量同一母例的算法波动。"
            "[文献、统计功效与研究定位](研究定位.md) · [可复现实验入口](运行说明.md)","",
            "历史 Solomon 九个聚类时窗情景中，第164轮经济配方平均仍低于冻结 V1 21.14 U，低于原四近邻 V2 28.76 U。C1、C2 组内坐标高度重叠。历史含 ALNS 前缀的千客结果保留其原身份。"
            "[历史跨数据集结果](../round164/RESULTS.md)"]
    pos=lines.index("## 投稿判断与改进优先级")
    road=pd.read_csv(HERE/"road/main01/effects.csv")
    cap=pd.read_csv(HERE/"road/cap_main01/effects.csv")
    grids=["### 在有向道路时长和实际车辆上限内重新求解","",
           "两颗新种子下，V2 与缓存 ALNS 在同一物理核各跑 60 秒。道路行驶时间用于构造、时窗、品质、制冷及返仓。几何公里用于运输收费。原经济开局在 pb-0068 的千客户两种子均超出 14 辆车上限。"
           "限车版在同一时间内比较最近邻与经济初解，并限制严格重插可用的车数。四个运营母例中 pb-0068 用于补救开发，其余母例单列。","",
           "| 客数 | 原道路 V2 可行/运行 | 限车 V2 可行/运行 | 缓存 ALNS 可行/运行 | 限车 V2 对 ALNS ΔU | 仅独立运营母例 ΔU（完整母例数） |",
           "|---:|---:|---:|---:|---:|---:|"]
    for n in (100,500,1000):
        def read(tab,scope,ref):
            return tab[(tab.N==n)&(tab.scope==scope)&(tab.t==60)&(tab.reference==ref)].iloc[0]
        old=read(road,"all","cached_ALNS")
        corrected=read(cap,"all","cached_ALNS")
        held=read(cap,"independent","cached_ALNS")
        grids.append(f"| {n} | {old.arm_feasible}/{old.blocks} | {corrected.arm_feasible}/{corrected.blocks} | "
                     f"{old.reference_feasible}/{old.blocks} | {corrected.mean_delta_U:+,.2f} | {held.mean_delta_U:+,.2f}（{held.complete_mothers}） |")
    grids+=["","净效益在双臂、两颗种子均有合法终点的母例上计算，失败始终计入可行率分母。"
            "[原始道路比较、限车修复及逐例结果](road/RESULTS.md) · [开发和独立母例划分](road/CAP_PROTOCOL.md)",""]
    lines[pos:pos]=grids
    ablation=pd.read_csv(HERE/"road/cap_ablation01/effects.csv")
    ab=ablation[(ablation.scope=="all")&(ablation.t==60)&(ablation.arm=="K_V2")&
                (ablation.reference=="dual_open")].set_index("N")
    road_text="、".join(f"{n} 客 {ab.loc[n,'mean_delta_U']:+,.2f} U" for n in (100,500,1000))
    pos=lines.index("## 投稿判断与改进优先级")
    lines[pos:pos]=[f"固定最近邻、经济两次开局的输入车队，再单独切换后续重插对车辆数的限制，两种搜索的终值差分别为{road_text}。"
                    f"千客两臂各有 {ab.loc[1000,'arm_feasible']:.0f}/{ab.loc[1000,'blocks']:.0f}、"
                    f"{ab.loc[1000,'reference_feasible']:.0f}/{ab.loc[1000,'blocks']:.0f} 个完整可行终点。"
                    "先选择合法开局已恢复完整覆盖。剔除开发母例，后续严格限车在两个千客母例上平均低 12.99 U。"
                    "[同开局限车消融](road/RESULTS.md)",""]
    cp=pd.read_csv(HERE/"or_economic/main01/effects.csv").set_index("panel")
    pos=lines.index("## 什么改进了终点")
    lines[pos:pos]=[f"另在本机同核复跑百客 V2，并与在搜索内部同时计入客户货龄、制冷时间及里程的 OR-Tools 比较。"
                    f"XLTW 上 V2 平均 {cp.loc['fresh','mean']:+,.2f} U（{cp.loc['fresh','wins']:.0f}/8 胜），"
                    f"Routific 上 {cp.loc['field','mean']:+,.2f} U（{cp.loc['field','wins']:.0f}/4 胜）。"
                    "该批采用一个新种子，单列于主矩阵的四项外部比较之外。[目标对齐的 OR-Tools 对照](or_economic/RESULTS.md)",""]
    external_sizes=[]
    for n in (500,1000):
        folder=HERE/"or_economic"
        with gzip.open(next((folder/f"open{n}").glob("*.json.gz")),"rt") as f:
            probe=json.load(f)
        if len(probe["history"])>1 and probe["objectives_reconstructed"]:
            effect=pd.read_csv(folder/f"xltw{n}/effects.csv").iloc[0]
            external_sizes.append(f"{n} 客在八个 XLTW 母例的同核比较中，V2 相对 OR-Tools 平均 {effect['mean']:+,.2f} U"
                                  f"（{effect.wins:.0f} 胜、{effect.ties:.0f} 平、{effect.losses:.0f} 负）。"
                                  f"OR-Tools 有 {effect.or_improved:.0f}/8 个母例优于自身最近邻初解。"
                                  f"[{n} 客目标对齐实验](or_economic/RESULTS_{n}.md)")
            if effect.or_improved==0:
                external_sizes[-1]+=f" 该实现的 {n} 客终点全部停在起始车队，其差额反映了 V2 相对最近邻开局的提升。该规模在同预算下更有区分力的外部对照是全程严格重插的缓存 ALNS。"
        else:
            external_sizes.append(f"{n} 客 OR-Tools 在 GH 开放母例 30 秒开发试验获得 {len(probe['history'])-1} 个严格改善、"
                                  f"{probe['objectives_reconstructed']} 次可重算的内部目标，未满足另测八个母例的条件。"
                                  f"[开发端点](or_economic/open{n}/)")
    pos=lines.index("## 什么改进了终点")
    lines[pos:pos]=[" ".join(external_sizes),""]
    split=pd.read_csv(HERE/"end_split/effects.csv").set_index(["design","panel"])
    oper=split.loc[("live","field")]
    replica=split.loc[("held_replay","extended")]
    new_cases=split.loc[("live","fresh")]
    pos=lines.index("## 自适应和实际运营条件")
    lines[pos:pos]=["### 百客为何落后目标对齐的 OR-Tools","",
                    "本机同核的四个运营母例中，原 V2 平均少用一辆车。省下的里程费和制冷费分别为 31.63、3.07 U，品质折损多 45.30 U，最终净效益低 10.60 U，四例全部落后。"
                    "针对这个缺口，在最后一秒沿已得访问次序使用既有严格经济 Split 重新分车。",
                    f"从原始实例重跑，四个开发运营母例相对原 V2 平均 {oper.mean_U:+,.2f} U，对 OR-Tools 为 {oper.vs_OR_U:+,.2f} U。"
                    f"八个单列 XLTW 母例完整实跑相对原 V2 为 {new_cases.mean_U:+,.2f} U。另三十个 XLTW 母例只用 59 秒父解配对回放，"
                    f"相对原 60 秒终值 {replica.mean_U:+,.2f} U（{replica.wins:.0f} 胜、{replica.ties:.0f} 平、{replica.losses:.0f} 负）。"
                    "主表沿用在验证前锁定的双开局配方。[末段分车与完整实跑](end_split/RESULTS.md)",""]
    neural_folder=HERE/"heat100/heat100_01"
    confirm=json.loads((neural_folder/"decision.json").read_text())
    neural=pd.read_csv(neural_folder/"learning_tests.csv").set_index("reference")
    actual,shuffled=neural.loc["reuse"],neural.loc["permuted_heat"]
    verdict=("达到" if confirm["learning_gate"] else "未达到")+"预登记的百客学习贡献条件"
    opening=("百客热图在三十个独立母例的首次构造中取得可重复的终值收益。"
             if confirm["learning_gate"] else
             "百客热图在三十个独立母例上未同时通过无热图与打乱热图两项对照。")
    lines[2:2]=["**投稿判断。** 现有结果支持以中大规模静态冷链经济搜索为主线撰写方法论文。"
                +opening+"把 MASKCO 学习表征写成跨规模主创新，尚缺少稳定的整局净收益。"
                "面向实际运营的结论还需要另一运营来源的载重、行驶费用与温控观测。",""]
    pos=lines.index("### 百客为何落后目标对齐的 OR-Tools")
    lines[pos:pos]=[
        f"前八个 XLTW 母例提示百客首次构造有正收益。另取三十个不同母例的百客前缀，真实热图对无热图的初解、60 秒分别为 "
        f"{actual.initial_U:+,.2f}、{actual.U60:+,.2f} U（{actual.wins:.0f} 胜、{actual.ties:.0f} 平、{actual.losses:.0f} 负）。"
        f"相对同计算量的打乱热图分别为 {shuffled.initial_U:+,.2f}、{shuffled.U60:+,.2f} U"
        f"（{shuffled.wins:.0f} 胜、{shuffled.ties:.0f} 平、{shuffled.losses:.0f} 负）。"
        f"两项对照的联合检验 p={confirm['joint_p']:.4g}，{verdict}。该组与扩展 500 客试验共用三十个母例。"
        "[百客首次热图确认](heat100/RESULTS.md)","",
        "在原八个新 XLTW 千客母例，热图使初解平均提高 1,825.02 U，但多花 5.43 秒构造。两臂截在相同的后续搜索时间，热图车队已落后 178.15 U。计回各自余下的实际预算，差额再降低 142.98 U，最终落后 321.13 U。由此，缩短推理只能解决这批千客例子中的一部分差距。"
        "[构造与搜索配时分解](fresh/verify01/construction_retention_summary.csv)","",
        "在百客另分配第三个开局时，真实热图相对打乱热图在 Gehring–Homberger、XLTW 分别为 −14.05、−23.67 U。"
        "在开放 500 客母例，按两客严格经济节省排序的重启组相对纯空间组，在这两个来源分别为 +356.15、−106.44 U。"
        "两项消融均保留原空间和原开局配方。[第三次开局](portfolio_heat/RESULTS.md) · [经济分组](pair_group/RESULTS.md)",""]
    pos=lines.index("## 投稿判断与改进优先级")
    lines[pos:pos]=[f"以全图指派与容量割建立净效益上界，百客另加连续两次配送的分段界。在 XLTW 新面板上 100、500、1000 客解距真实最优的平均可证上限，分别为当前等价损失成本的 "
                    f"{rates.loc[100]:.1f}%、{rates.loc[500]:.1f}%、{rates.loc[1000]:.1f}%。这是上限，真实差距可更小。"
                    f"在其中 {len(negative)}/24 个投影，连理论净效益上界也低于零。按当前货值、费用和强制全部送达的业务定义，改进算法可减少亏损，无法使这些投影盈利。"
                    "[百客分段界、可行值与整数证书](bounds/fragments/RESULTS.md) · [三规模指派与容量割](bounds/fresh_gaps.csv)",""]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
