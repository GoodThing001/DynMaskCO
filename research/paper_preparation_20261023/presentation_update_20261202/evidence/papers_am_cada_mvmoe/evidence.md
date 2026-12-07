# AM、CaDA、MVMoE：论文出处与汇报内容

核对日期：2026-12-02。方法说明依据用户桌面 PDF 正文；发表信息依据作者原文档案及会议正式出版记录。三篇均为会议论文。PMLR 是会议论文集系列，不能将 ICML 写成期刊。

## 出处核对

| 方法 | 正式标题与作者 | 发表记录 | 本地文件对应关系 |
|---|---|---|---|
| AM | *Attention, Learn to Solve Routing Problems!*；Wouter Kool、Herke van Hoof、Max Welling | ICLR 2019；[作者 arXiv 档案](https://arxiv.org/abs/1803.08475)、[OpenReview 记录](https://openreview.net/forum?id=ByxBFsRqYm)、[作者代码](https://github.com/wouterkool/attention-learn-to-route) | `AM_ICLR2019_arXiv1803.08475.pdf`，25 页；标题、作者、ICLR 2019 页眉、2019-02-07 版本日期一致。2018 是预印本首发年，会议引用采用 2019。 |
| CaDA | *CaDA: Cross-Problem Routing Solver with Constraint-Aware Dual-Attention*；Han Li、Fei Liu、Zhi Zheng、Yu Zhang、Zhenkun Wang | ICML 2025；PMLR **267:35438–35456**；[正式出版页](https://proceedings.mlr.press/v267/li25bi.html)、[官方 PDF](https://raw.githubusercontent.com/mlresearch/v267/main/assets/li25bi/li25bi.pdf) | `CaDA_ICML2025_li25bi.pdf`，19 页；标题、作者和 PMLR 卷年与官方记录相符。 |
| MVMoE | *MVMoE: Multi-Task Vehicle Routing Solver with Mixture-of-Experts*；Jianan Zhou、Zhiguang Cao、Yaoxin Wu、Wen Song、Yining Ma、Jie Zhang、Chi Xu | ICML 2024；PMLR **235:61804–61824**；[正式出版页](https://proceedings.mlr.press/v235/zhou24c.html)、[官方 PDF](https://raw.githubusercontent.com/mlresearch/v235/main/assets/zhou24c/zhou24c.pdf) | `MVMoE_ICML2024_zhou24c.pdf`，21 页；标题、正文和卷年相符。作者展示按 PDF 首页；PMLR 网页末位姓名字段为 Xu Chi，PDF 为 Chi Xu。简式引用使用 Zhou et al.。 |

本地 PDF 所在目录：`C:\Users\mmc\OneDrive\桌面\MASKCO_对比算法论文\`。CCF 分类由整套汇报的统一分类核对表填写；本文件只确认论文本身与正式发表记录。

## 原图交付

全部图像直接渲染自用户提供的本地 PDF，432 dpi，保留原图文字、结构、箭头和图例。图注独立列在 `methods.json`，适合排版到 PPT 底部。坐标、页码、尺寸和原始文件路径记录于 `figure_sources.json`。

| 文件 | 原论文位置 | 尺寸 | PPT 用法 |
|---|---|---|---|
| `AM_fig1_encoder_original.png` | Figure 1，PDF 第 3 页 | 1194×432 | 编码器结构，与 Figure 2 配对 |
| `AM_fig2_decoder_original.png` | Figure 2，PDF 第 4 页 | 2394×570 | 解码主图；图示问题为 TSP |
| `CaDA_fig2_pipeline_original.png` | Figure 2，PDF 第 4 页 | 2934×1218 | 完整总框架主图 |
| `MVMoE_fig2_model_original.png` | Figure 2，PDF 第 4 页 | 2808×816 | 完整总框架主图 |
| `MVMoE_fig4_hierarchical_gating_original.png` | Figure 4，PDF 第 5 页 | 1296×666 | 分层门控细节补图 |

AM 没有把编码和解码放在同一张总框架图中。使用原图 1+2 可以完整解释其架构；原图 2 的 TSP 示例不能标成冷链 VRP 原图。CaDA 的 Figure 2 同时包含训练损失位置；MVMoE 的 Figure 2 展示总体结构，Figure 4 更直接解释其分层门控创新。

## 每页可直接使用的内容

### AM：注意力编码与逐点构造路线

**出处**：Kool, van Hoof & Welling，ICLR 2019，会议论文。

**摘要**：AM用多头注意力编码客户与图信息，再依据路径状态和可行性掩码逐点构造路线。训练采用REINFORCE与确定性贪心rollout基线；同一框架可适配TSP、VRP等任务，各任务分别定义输入、约束和目标。

**流程**：节点特征 → 注意力编码 → 节点与图嵌入 → 路径状态及可行性掩码 → 逐点解码 → 完整路线。训练以路线代价和贪心 rollout 基线计算策略梯度。

**创新点**：① 无位置编码的多头注意力捕捉节点关系；② 图信息、当前路径状态与问题特定掩码共同驱动构造；③ 确定性贪心 rollout 基线改善策略梯度训练。

**与本项目的差异**：AM学习“下一点选谁”；MaskCO–OrderSplit在已有解上重构跨车顺序，并按冷链净效益决定路线划分。

**证据位置**：第 3 页 §3.1 说明编码器、无位置编码、节点与图嵌入；第 3–4 页 §3.2 说明自回归解码、状态和掩码；第 5 页 §4 说明 REINFORCE 与贪心 rollout 基线；第 6 页 §5 说明不同问题适配及实验设置。

### CaDA：约束提示与全局—稀疏双注意力

**出处**：Li et al.，ICML 2025，PMLR 267:35438–35456，会议论文。

**摘要**：CaDA将容量、开放路线、时窗、路长和回程取货等约束编码为提示，在编码器中融合全局注意力与Top-k稀疏注意力，再由自回归解码器构造路线。其目标是让统一模型识别不同约束组合，提升跨问题求解能力。

**流程**：节点与约束标签 → 约束提示 → 全局/稀疏双分支逐层融合 → 最终节点表示 → 动态状态及可行性掩码 → 自回归路线构造。

**创新点**：① 可学习约束提示显式区分任务；② 全局分支与Top-k稀疏分支兼顾整体结构和关键关联；③ 逐层交互融合两类信息，形成面向约束组合的节点表示。

**与本项目的差异**：CaDA让模型“知道当前有哪些约束”；本项目让跨车顺序重构与分车决策直接服务于品质价值、距离和制冷费用共同决定的净效益。

**证据位置**：第 3 页定义问题和训练框架；第 4 页 Figure 2 与 §3.2 给出约束提示；第 4–5 页 §3.3 给出双注意力与信息融合；第 5 页解释动态状态和解码。

### MVMoE：多任务专家混合与分层门控

**出处**：Zhou et al.，ICML 2024，PMLR 235:61804–61824，会议论文。

**摘要**：MVMoE用统一节点与动态状态特征表示多类VRP，在注意力编码器和解码器中引入稀疏专家混合。分层门控先选择稀疏专家或稠密层，再选择参与计算的专家，在模型容量与计算开销之间取得平衡，并学习跨约束组合的策略。

**流程**：统一多任务特征 → 自注意力与专家混合编码 → 分层门控解码 → 可行性掩码与下一节点选择 → 状态更新 → 完整路线。训练联合优化策略梯度与专家负载均衡损失。

**创新点**：① 在统一VRP编码器与解码器中采用稀疏专家混合；② 用统一静态/动态特征支持多任务策略与未见约束组合迁移；③ 通过问题级稀疏/稠密选择及节点级专家选择，平衡容量和计算开销。

**与本项目的差异**：MVMoE决定“由哪些专家求解不同任务”；本项目决定“如何改进冷链访问顺序与车辆划分”。

**证据位置**：第 3–4 页 §3、§4.1 定义多任务特征和模型；第 4 页 Figure 2 展示编码器、解码器和MoE；第 5–6 页 §4.2 与 Figure 4 解释分层门控；第 6–7 页实验区分已见与未见任务。

## 结尾比较页

| 方法 | 主问题 | 决策机制 | 与本项目的联系 |
|---|---|---|---|
| AM | 学习路径构造策略 | 注意力编码 + 下一节点选择 | 提供注意力神经路径求解的重要基础 |
| CaDA | 统一应对约束组合 | 约束提示 + 双注意力 + 自回归构造 | 展示约束条件化表示的路线 |
| MVMoE | 多任务容量与迁移 | 稀疏专家 + 分层门控 + 自回归构造 | 展示专家化计算与跨任务求解的路线 |
| MaskCO–OrderSplit | 静态冷链总净效益最大化 | 掩码重构 + 跨车顺序搜索 + 经济动态规划分车 | 将访问顺序与路线划分纳入一致的经济评价 |

**本项目贡献表述**：面向静态冷链总净效益，将跨车访问顺序重构与经济动态规划分车结合，使候选生成、车队划分和严格业务评价形成一致的搜索过程。

**优势表述**：在当前百客静态冷链任务上，用已完成的同预算方法比较、同期消融和情景结果说明实测收益。改进来自顺序重构与经济分车组合的任务针对性。具体数值从汇报的实验主表引用，避免将外部论文的原生任务结果与本项目的适配结果混为同一口径。

对本项目的描述以 `research/paper_preparation_20261023/manuscript_cie_20261130/METHOD_FREEZE.md` 为准：20吨、百客、单仓、同质多车、全部客户强制服务，品质折算价值减距离与制冷费用；容量、时窗、品质、回仓与覆盖为硬约束；模型就绪后60秒、单物理核。

## 已知边界

- AM是统一方法框架，不能将“跨问题使用相同超参数”表述成“一份权重零样本解决全部问题”。AM的可行性动作掩码和本项目的掩码重构是不同概念。
- CaDA的POMO式多起点共享基线有既有来源；其创新集中于约束提示和双注意力。不能仅凭Top-k分支名称推导整个模型具有特定稀疏复杂度。
- MVMoE的零样本结果针对未见VRP约束组合；不等同于冷链品质和制冷物理模型的直接泛化。论文主要在解码器使用分层门控。
- 三篇原文均未以本项目的静态冷链品质价值减费用目标建立同一实验证据。原始算法、冻结适配实现和本项目实验结果应分别保留各自身份。
- 本项目贡献不扩张为注意力架构、专家混合或动态规划Split本身的首次提出；学习增量与规模泛化依现有实验边界表述。

## 文件接口

`methods.json`：三方法完整字段、摘要、流程、创新点、原图图注、差异、讲稿备注与证据页码。

`figure_sources.json`：原图路径、PDF页码、图号、裁剪框和像素尺寸。

`export_original_figures.py`：从原始PDF直接导出上述原图的脚本。

`AM_fulltext.txt`、`CaDA_fulltext.txt`、`MVMoE_fulltext.txt`：逐PDF页的文本摘录，供后续查证。
