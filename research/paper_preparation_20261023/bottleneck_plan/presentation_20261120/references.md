# 方法与数据来源

截至 2026-11-20，最新完整预留面板包含 13 法：7 个外部方法适配、ORDER_SPLIT 与 HYBRID 两个神经候选及各自距离消融、DIST 与 DIST_SLOT 两个距离参照。期刊、会议、数据集和本项目实现分别标注。

## 外部比较方法

| 展示名称 | 原论文 | 作者简写 | 发表载体与年份 | 原方法定位 | 本项目实现身份 | 一手来源 |
|---|---|---|---|---|---|---|
| ALNS | An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows | Ropke & Pisinger | **Transportation Science（期刊），2006**，40(4):455–472 | 自适应选择破坏、修复算子的大邻域搜索 | 项目全净效益破坏/修复算子，使用公开 ALNS 框架；并非原取送任务完整复现 | [出版社论文](https://pubsonline.informs.org/doi/abs/10.1287/trsc.1050.0135) |
| ALNS 软件 | ALNS: a Python implementation of the adaptive large neighbourhood search metaheuristic | Wouda & Lan | **Journal of Open Source Software（期刊），2023**，8(81):5028 | 通用 Python ALNS 实现 | 本项目使用的软件来源，与 2006 年算法来源并列引用 | [JOSS 原页](https://joss.theoj.org/papers/10.21105/joss.05028) · [作者代码](https://github.com/N-Wouda/ALNS) |
| VNS | Variable neighborhood search | Mladenović & Hansen | **Computers & Operations Research（期刊），1997**，24(11):1097–1100 | 系统切换邻域的元启发式 | 项目实现的冷链净效益 VNS；该文为方法思想来源 | [作者机构记录](https://researchrepository.mi.sanu.ac.rs/handle/123456789/2568) · [DOI](https://doi.org/10.1016/S0305-0548(97)00031-2) |
| NDS-Econ | Neural Deconstruction Search for Vehicle Routing Problems | Hottung, Wong-Chung & Tierney | **Transactions on Machine Learning Research（期刊），2025** | 学习破坏客户集合，配合贪心重建的迭代搜索 | 本项目命名为 NDS-Econ；复用作者 VRPTW100 epoch2000 权重，每掩码 15 客、单核每轮 5 掩码；重建改为严格冷链全插位经济贪心，采用退火接受 | [正式论文](https://openreview.net/forum?id=bCmEP1Ltwq) · [作者代码及引文](https://github.com/ahottung/NDS) |
| CaR | Towards Efficient Constraint Handling in Neural Solvers for Routing Problems | Bi et al. | **ICLR（会议），2026** | Construct-and-Refine：学习构造与轻量可行性改进联合训练 | 项目冷链适配，冻结 epoch50 权重；保留构造与改进机制，约束及评分按本任务接入 | [ICLR 正式论文页](https://proceedings.iclr.cc/paper_files/paper/2026/hash/1413fbda783a5bad7947c2f7396ba64b-Abstract-Conference.html) · [作者代码](https://github.com/jieyibi/CaR-constraint) |
| DeepACO | DeepACO: Neural-enhanced Ant Systems for Combinatorial Optimization | Ye et al. | **NeurIPS（会议），2023** | 用神经网络学习启发信息增强蚁群搜索 | 项目冷链适配，冻结 epoch50 权重；以严格冷链目标评价与保留可行解 | [NeurIPS 正式全文](https://proceedings.neurips.cc/paper_files/paper/2023/file/883105b282fe15275991b411e6b200c5-Paper-Conference.pdf) · [作者代码](https://github.com/henry-yeh/DeepACO) |
| POMO | POMO: Policy Optimization with Multiple Optima for Reinforcement Learning | Kwon et al. | **NeurIPS（会议），2020**，卷 33 | 利用多起点、多最优表示及共享基线的策略优化 | 项目冷链适配，冻结 epoch50 权重；在同一严格可行解与 60 秒协议下比较 | [NeurIPS 正式论文页](https://proceedings.neurips.cc/paper_files/paper/2020/hash/f231f2107df69eab0a3862d50018a9b2-Abstract.html) · [作者代码](https://github.com/yd-kwon/POMO) |
| AttentionModel / AM | Attention, Learn to Solve Routing Problems! | Kool, van Hoof & Welling | **ICLR（会议），2019** | 注意力自回归构造，REINFORCE 与贪心 rollout 基线 | 项目冷链适配，冻结 epoch50 权重；严格可行性及业务评价按本任务接入 | [正式论文](https://openreview.net/forum?id=ByxBFsRqYm) · [作者代码及引文](https://github.com/wouterkool/attention-learn-to-route) |

CaR 的前作 PIP 发表在 NeurIPS 2024；本项目使用的 CaR 对应 ICLR 2026。NDS 仓库使用 “Neural Destruction Search” 作标题，正式发表题名为 “Neural Deconstruction Search for Vehicle Routing Problems”。NDS-Econ 是项目适配名称。

AM、POMO、DeepACO、CaR 的本项目冻结权重各训练 11,400 次更新；MASKCO 为 1,440 次更新。各方法训练任务和训练量不同。最新比较统一在线单物理核、每格 60 秒、共同初解与独立冷链评价，不属于相同离线训练预算比较。

本项目适配记录：[跨数据集协议](../maskco_cross_dataset_20261119/protocol.md) · [权重与计算身份](../maskco_heatmap_calibration_20261119/RESULTS.md#数据和方法范围) · [13 法完整面板](../maskco_perishable_external_20261119/reserved_validation/RESULTS.md)。

## 基础模型与经济分车依据

| 名称 | 论文题名 | 作者 | 发表载体与年份 | 与本项目的关系 | 一手来源 |
|---|---|---|---|---|---|
| MaskCO | MaskCO: Masked Generation Drives Effective Representation Learning and Exploiting for Combinatorial Optimization | Lvda Chen, Yang Li, Junchi Yan | **ICLR（会议），2026** | 基础掩码生成与残缺解重构框架；本项目以冷链数据、约束和净效益评价进行任务适配，最新候选继续复用固定 f0_r0 权重 | [ICLR 正式论文页](https://proceedings.iclr.cc/paper_files/paper/2026/hash/d85816bf41e54d9b0847e02249f4fcc6-Abstract-Conference.html) · [作者代码](https://github.com/Thinklab-SJTU/MaskCO) |
| Route-first / Split 思想 | Route First—Cluster Second Methods for Vehicle Routing | J. E. Beasley | **Omega（期刊），1983**，11(4):403–408 | 给定访问顺序，求最优路线切分的经典依据 | [作者保存的正式全文](https://people.brunel.ac.uk/~mastjjb/jeb/papers/omega_83.pdf) · [DOI](https://doi.org/10.1016/0305-0483(83)90033-6) |
| Split 技术算法 | Technical note: Split algorithm in O(n) for the capacitated vehicle routing problem | Thibaut Vidal | **Computers & Operations Research（期刊），2016**，69:40–47 | 固定巨环顺序的分车/DAG 解码依据；原文线性复杂度依赖 CVRP 特定结构，本项目的等待、品质和制冷弧评价不沿用该复杂度结论 | [出版社原页](https://www.sciencedirect.com/science/article/pii/S0305054815002798) · [作者预印本](https://arxiv.org/abs/1508.02759) |

ORDER_SPLIT、ORDER_SPLIT_D、HYBRID、HYBRID_D、DIST、DIST_SLOT 均为本项目方法或消融名称，发表载体栏写“本项目实现”。ORDER_SPLIT 用 MASKCO 提出客户顺序，再按真实冷链路线净效益动态规划分车；可归因的研究对象是这套在线组合及其同时间收益。

## 数据来源与年代

| 数据名称 | 论文或发布条目 | 作者简写 | 年份与载体 | 本项目数据身份 | 一手来源 |
|---|---|---|---|---|---|
| Solomon | Algorithms for the Vehicle Routing and Scheduling Problems with Time Window Constraints | M. M. Solomon | **1987，Operations Research（期刊）**，35(2):254–265 | 经典 100 客户时窗布局；本项目主要读 VRPTWQ 作者转换后的原件 | [INFORMS 论文](https://pubsonline.informs.org/doi/epdf/10.1287/opre.35.2.254) |
| VRPTWQ-Solomon | An Exact Algorithm for the Vehicle Routing Problem with Time Windows and Perishable Products | Hülagü, Ciancio, Dabia & Dullaert | **2026，Transportation Science（期刊）**；2026-05-04 在线发表 | 56 个 100 客户公开转换实例；作者坐标、需求、时域映射作为来源，本项目净效益目标另行定义 | [出版社原页](https://pubsonline.informs.org/doi/abs/10.1287/trsc.2025.0262) · [作者机构记录](https://research.vu.nl/en/publications/an-exact-algorithm-for-the-vehicle-routing-problem-with-time-wind/) · [作者数据](https://github.com/SelinHulagu/vrptwq-solomon-instances) |
| XTW | Generation of the XTW and XLTW Instances | Uchoa, Malheiros, Queiroga, Martinelli & Subramanian | **2026，CVRPLIB 技术说明与基准发布**；说明日期 10 月 31 日，XTW 于 11 月 2 日发布 | 从 X 系列增加时窗、服务时间、时域与容量；本项目取原仓库与前 100 客户并统一冷链单位，记 XTW-p100 | [官方生成说明](https://galgos.inf.puc-rio.br/cvrplib/uploads/files/vrptw_challenge/instances.pdf) · [CVRPLIB 原件入口](https://galgos.inf.puc-rio.br/cvrplib/en/instances) |
| XTW 的 X 底座 | New benchmark instances for the Capacitated Vehicle Routing Problem | Uchoa et al. | **2017，European Journal of Operational Research（期刊）**，257(3):845–858 | X 系列坐标与需求底座；2017 不是 XTW 发布年份 | [出版社原页](https://www.sciencedirect.com/science/article/pii/S0377221716306270) |
| Gehring–Homberger / GH | Two Evolutionary Metaheuristics for the Vehicle Routing Problem with Time Windows；A two-phase hybrid metaheuristic for the vehicle routing problem with time windows | Homberger & Gehring | **1999，INFOR（期刊）**，37(3):297–318；**2005，European Journal of Operational Research（期刊）**，162(1):220–238 | 经典 Solomon 扩展基准，原始规模 200–1,000；本项目使用 GH200/400/600/800 等原件的固定 100 客户投影。精简年份标签可写“GH：1999 / 2005” | [1999 出版社原页](https://www.tandfonline.com/doi/abs/10.1080/03155986.1999.11732386) · [作者机构书目](https://www.hft-stuttgart.de/p/joerg-homberger) · [2005 DOI](https://doi.org/10.1016/j.ejor.2004.01.027) · [SINTEF 官方托管](https://www.sintef.no/projectweb/top/vrptw/homberger-benchmark/) |
| PDPCDPG 直接原件 | Dynamic PDPCDPG with Rolling-Horizon | E. Nisyrios；数据说明关联 Nisyrios & Gkiotsalitis | **2026，Mendeley Data V2（数据集）**，2026-07-14，DOI 10.17632/93w8ynrk59.2 | 本项目使用数据包静态实例的配送阶段，记 PDPCDPG-D100；米转公里，按 33 托盘口径映射容量；两批请求属于同一组 a–e 母实例 | [作者数据 V2](https://data.mendeley.com/datasets/93w8ynrk59/2) |
| PDPCDPG 的丹麦底座 | Vehicle Routing with Cross-Docking | Wen, Larsen, Clausen, Cordeau & Laporte | **2009，Journal of the Operational Research Society（期刊）**，60(12):1708–1718；DTU 数据 DOI 10.11583/DTU.11786763.v1 | 原跨仓转运业务数据基础。配送投影保留来源，不等同完整取送、同步和跨仓原任务 | [DTU 论文记录](https://orbit.dtu.dk/en/publications/vehicle-routing-with-cross-docking-2/) · [DTU 数据](https://orbit.dtu.dk/en/datasets/vehicle-routing-with-cross-docking/) |
| VRPPDL（下一批来源） | The Vehicle Routing Problem with Pickups, Deliveries, and Scheduled Linehauls | Bazelmans et al. | **2026，European Journal of Operational Research（期刊）**，330(3):995–1008；2025-08-23 提前在线发表 | 荷兰/比利时 2023 年一般零担配送订单，各 24 日，地点及货量经轻微扰动；本项目拟作统一冷链模型下的配送投影，不是原始生鲜冷链实测 | [作者机构正式卷期](https://research.tue.nl/nl/publications/the-vehicle-routing-problem-with-pickups-deliveries-and-scheduled/) · [DOI](https://doi.org/10.1016/j.ejor.2025.07.070) · [作者数据和算法](https://github.com/siemterbraake/vrppdl-algorithms-instances) |

PDPCDPG V2 页面关联题名为 *The dynamic pickup and delivery problem for perishable goods with crossdock and time-windows using an event-based rolling-horizon approach*，当前可靠入口明确核实的是数据集发布及作者说明，未据此赋予关联论文未经核实的期刊与卷期。

VRPPDL 的作者仓库引文保留提前在线年份 2025，正式卷期为 2026。VRPTWQ 论文 DOI 中的 `2025` 是标识的一部分，其正式发表年份为 2026。GH 1999 论文在 Taylor & Francis 页显示的 2016 在线日期是数字化上线日期，卷期年份仍为 1999。

本项目数据映射与使用范围：[来源输入对照](../maskco_perishable_external_20261119/来源输入对照.md) · [补充来源与准入](../maskco_perishable_external_20261119/补充来源与准入.md) · [研究设计](../maskco_perishable_external_20261119/研究设计.md)。

## 汇报页简写

| 对象 | 建议脚注 |
|---|---|
| 经典参比 | ALNS — Ropke & Pisinger, Transportation Science, 2006；实现 Wouda & Lan, JOSS, 2023。VNS — Mladenović & Hansen, COR, 1997。 |
| 学习参比 | AM — ICLR 2019；POMO — NeurIPS 2020；DeepACO — NeurIPS 2023；NDS — TMLR 2025；CaR — ICLR 2026。 |
| 基础与分车 | MaskCO — ICLR 2026；Split — Beasley, Omega 1983；Vidal, COR 2016。 |
| 数据 | Solomon 1987 → VRPTWQ 2026；X 2017 → XTW 2026；GH 1999 / 2005；丹麦 VRPCD 2009 → PDPCDPG 数据 V2 2026；VRPPDL 正式卷期 2026。 |

