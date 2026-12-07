# CaR 与 RRNCO：方法页内容与原图来源

核对日期：2026-12-03。两篇均已收录 ICLR 2026 正式会议论文集，属于会议论文。桌面文件的题名、作者、首页出处与正式论文集相符。原图以完整的 ICLR 官方 PDF 为直接来源。

## CaR｜Towards Efficient Constraint Handling in Neural Solvers for Routing Problems

**作者：** Jieyi Bi, Zhiguang Cao, Jianan Zhou, Wen Song, Yaoxin Wu, Jie Zhang, Yining Ma, Cathy Wu。

**出处：** ICLR 2026；会议现行分级为 CCF A（2026 第七版）。

[ICLR 正式论文集](https://proceedings.iclr.cc/paper_files/paper/2026/hash/1413fbda783a5bad7947c2f7396ba64b-Abstract-Conference.html) · [官方 PDF](https://proceedings.iclr.cc/paper_files/paper/2026/file/1413fbda783a5bad7947c2f7396ba64b-Paper-Conference.pdf) · [OpenReview](https://openreview.net/forum?id=raDFGuQxvD) · [作者代码](https://github.com/jieyibi/CaR-constraint)

### 单页可用正文

**方法摘要（111 字符）：** 面向复杂路径约束，CaR将神经构造与轻量精修端到端联合训练。构造模块产生多样化候选，精修模块以少量步骤改善可行性与路径质量；优质精修解反向监督构造，共享编码器促进两类策略的信息交换，在多种硬约束任务中兼顾解质量与推理效率。

**总体流程：** 实例进入共享编码器，构造策略并行产生多样候选 → 按目标与违约代价选择 Top-p 候选 → 精修策略执行短时域局部改进，输出更好的可行解 → 强化学习、多样性损失和精修解监督联合更新两类策略。

**创新点：**

- 显式学习可行性精修，补充约束掩码与隐式可行性感知。
- 联合训练构造与短时域精修，以多样性损失和优解监督对齐两阶段。
- 统一编码器共享节点与解表示，保留构造、精修各自的解码器。

**与 MaskCO–OrderSplit 的差异：** CaR 重在构造/精修策略的端到端联合训练；MaskCO–OrderSplit 复用冻结的掩码模型，通过跨车顺序重构与经济动态规划分车协同搜索。 百客静态冷链中品质折算价值减距离与制冷成本的总净效益，全部客户强制服务。。

### 原始图与来源

- 主图：Figure 1，PDF 与印刷页码均为第 5 页；2376×696 像素、432 dpi。文件：`figures/CaR_Figure1_page5_framework.png`。
  原图注：Overall framework of CaR, where the construction module provides diverse and high-quality solutions for the refinement module to generate better solutions.
- 补充图：Figure 2，PDF 与印刷页码均为第 6 页；2376×828 像素、432 dpi。文件：`figures/CaR_Figure2_page6_unified_network.png`。
  原图注：Overview of the unified network architecture in CaR. Blue dashed arrows indicate information flow specific to refinement, while purple dashed arrows indicate flow exclusive to construction.

**正文依据：** 第 4–6 页方法、图 1–2；第 7–10 页主实验与消融；附录含约束、实现和扩展实验。

**比较边界：** 原文 GPU 批量推理时间不与本项目单实例单物理核 60 秒直接比较。CaR 并非在所有任务上理论保证零违约；TSPTW 表中仍存在非零不可行率。

## RRNCO｜RRNCO: Towards Real-World Routing with Neural Combinatorial Optimization

**作者：** Jiwoo Son, Zhikai Zhao, Federico Berto, Chuanbo Hua, Zhiguang Cao, Changhyun Kwon, Jinkyoo Park。

**出处：** ICLR 2026；会议现行分级为 CCF A（2026 第七版）。

[ICLR 正式论文集](https://proceedings.iclr.cc/paper_files/paper/2026/hash/9446c291a8744a125a0bda5b18f4d5a1-Abstract-Conference.html) · [官方 PDF](https://proceedings.iclr.cc/paper_files/paper/2026/file/9446c291a8744a125a0bda5b18f4d5a1-Paper-Conference.pdf) · [OpenReview](https://openreview.net/forum?id=sKvo9ZZfpe) · [作者代码](https://github.com/ai4co/real-routing-nco)

### 单页可用正文

**方法摘要（106 字符）：** RRNCO面向真实路网中的非对称距离与行驶时间，用自适应节点嵌入融合坐标和采样距离，以神经自适应偏置联合编码距离、时长和方向角，再自回归生成路线。作者还构建了覆盖100座城市的路网基准，评估跨城市与聚簇分布泛化。

**总体流程：** 输入坐标、客户属性、非对称距离矩阵及可用的时长矩阵 → ANE 用距离采样与上下文门控生成行、列双节点表示 → NAB 融合距离、方向角与时长，经 AAFM 编码非对称关系 → 解码器结合当前路线与容量等状态，逐点选择可行客户。

**创新点：**

- ANE：对坐标与距离特征自适应门控，形成适合非对称关系的行列双表示。
- NAB：学习融合距离、时长和方向角，代替手工指定的注意力偏置。
- 真实路网基准：基于 OSRM 构建 100 城市的距离/时长矩阵及实例采样流程。

**与 MaskCO–OrderSplit 的差异：** RRNCO 以节点和边的表征增强自回归路线构造；MaskCO–OrderSplit 以学习引导的顺序重构和经济分车动态规划改进已有解。 品质衰减与制冷费用下的静态冷链净效益和多车协同分配。。

### 原始图与来源

- 主图：Figure 2，PDF 与印刷页码均为第 4 页；2334×1014 像素、432 dpi。文件：`figures/RRNCO_Figure2_page4_architecture.png`。
  原图注：Our proposed RRNCO model for real-world routing.
- 补充图：Figure 3，PDF 与印刷页码均为第 7 页；2376×1104 像素、432 dpi。文件：`figures/RRNCO_Figure3_page7_data_generation.png`。
  原图注：Overview of our RRNCO real-world data generation and sampling framework. We generate a dataset of real-world cities with coordinates and respective distance and duration matrices obtained via OSRM. Then, we efficiently subsample instances as a set of coordinates and their matrices from the city map dataset with additional generated VRP features.

**正文依据：** 第 4–6 页方法、图 2；第 6–7 页 100 城市基准与图 3；第 8–10 页实验与消融；附录说明生成、训练及随机时变扩展。

**比较边界：** RRNCO 原论文 100 城市基准与本项目 RWVRP 8 城市零售面板不是同一数据集；本项目任务适配结果不称原论文复现。

## 文件与复用说明

- `methods.json`：两篇方法的一页正文、流程、创新点、差异、正式出处及主图路径。
- `figure_sources.json`：全部 6 张图的原图注、页码、原 PDF、裁剪坐标与尺寸。
- `CaR_ICLR2026_official.pdf`：ICLR 正式全文，30 页；`RRNCO_ICLR2026_official.pdf`：ICLR 正式全文，25 页。
- `*_official_fulltext.txt`：完整正式 PDF 的逐页文本。
- `CaR_author_arxiv_2602.16012.pdf` 与 `RRNCO_author_arxiv_2503.16159.pdf`：作者公开存档副本，分别对应 arXiv v1 与 v2。
- 桌面原文件保留原状；因原文件部分页面无法完整解析，图像采用单独保存的完整官方 PDF。
- 图像仅裁切及高分辨率渲染，未重画、改字或更改图形内容。

## 本项目差异定位

MaskCO–OrderSplit 的主贡献是跨车访问顺序重构与经济动态规划分车的组合：品质折算交付价值减距离与制冷费用，容量、时窗、品质、回仓及覆盖为硬约束。冻结模型为 f0_r0、1440 更新；统一主评估为模型就绪后 60 秒、单物理核。CaR 提供联合构造和可行性精修的研究参照，RRNCO 提供真实非对称路网表示的研究参照。本文方法的优势由本项目统一任务、评价器及预算的实验结果说明，外部论文中的 GPU 批量时间和原生目标不直接混入本项目排名。

对应项目范围：`research/paper_preparation_20261023/manuscript_cie_20261130/METHOD_FREEZE.md`。
