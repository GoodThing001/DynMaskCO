# TAIL_LABELLED 独立几何确认准入

2026-11-11。**方法已锁定；数据状态 `DATA_ADMISSION_NOT_MET`；确认执行 `NOT_STARTED`。** 本轮检索与核查的来源中，准入新几何为 0。这个数量表示已满足全部条件的来源为空，不表示世界上不存在合格数据。原 380 项 `COMPLETE / DEVELOPMENT_CANDIDATE` 保持。

[方法锁定](method_lock.json) · [来源逐项记录](source_review.json) · [来源对照 CSV](source_review.csv) · [所缺原件与说明](REQUIRED_DATA.md) · [本轮费用](activity_close.json)

## 冻结口径

确认对象是已完成开发批的 `TAIL_LABELLED`，采用同一 f0_r0、训练种子 2000、1440 步终点、C55 后的原生尾段，以及原严格评价和独立审计。实现以原批的源码、启动原件及已记录的依赖身份为准，不选择其他轮次的最好配方。[开发批原件](../fixed_count_regroup_20261110/round13_native_online/launch_intent.json)

业务仍为 100 客户、20,000 kg、单仓静态配送、强制完整覆盖、K≤100、原硬窗与规范连续出库；品质按本车出库后的交付年龄计算。冻结的主品质、价值、速度及制冷参数继续适用，不新增车辆启用费。[业务配置](../../../../C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json)

数据不必预先使用本项目的目标函数，也不必自带本项目品质公式。它必须提供能够按冻结单位解释的客户、需求、时间窗、服务及仓库信息，并允许保持原物理量接入。来源仅以最少车辆或最短距离求解，不单独构成排除理由；缺字段、单位不明，或必须改写原业务约束才可接入，才是阻断。

“独立几何”要求隔离既有四个空间族及其父来源。改变窗口、需求、种子、文件名、坐标尺度，或者从旧实例裁出客户子集，都不能登记成独立空间确认。候选尚未通过字段与许可核对时，不把来源叙述当作已经完成了坐标独立性比对。

## 本轮最接近的来源

### XTW：新几何线索，物理单位未闭合

CVRPLIB 于 2026 年公布 XTW，为原 X 集增加时间窗。官方清单的 `XTW-n101` 恰有 100 客户；原文件写明 `DIMENSION=101`、`CAPACITY=634`、`EUC_2D`，包含服务和时间窗段。官方规则采用逐边取整欧氏距离、旅行时间等于距离。[官方说明](https://galgos.inf.puc-rio.br/cvrplib/en/challenges/vrptw/overview) · [清单](https://galgos.inf.puc-rio.br/cvrplib/index.php/en/vrptw/instances) · [原文](https://galgos.inf.puc-rio.br/cvrplib/index.php/en/download/instance/736)

该来源有研究使用许可；再分发另受数据说明约束。不能笼统称为“没有许可”。但核对到的说明没有给出本项目需要的 kg、km、min 和 20 吨映射。把 634 重新解释为 20,000 kg，或另设坐标、时间比例，均不是本轮可做的单位换算。生成说明 PDF 未能取得，因此未声称读过其完整生成过程。原始坐标与四族的精确隔离尚未核验；不同来源只构成独立性线索。[使用条款](https://galgos.inf.puc-rio.br/cvrplib/en/register/terms)

结论：保留为可继续向持有人核实的来源，当前不准入。新文件和当前20吨协议之间缺少有来源依据的物理解释。

### 上海冷链实证：有 100 客户组，但持有人无权共享

Chen 等的研究以企业 191 客户、5 配送中心构造不同规模组，其中 100 客户组使用 4 个仓库。原文数据声明明确表示作者无权分享数据；公开论文的可读性不构成原始数据许可。其经纬度/Haversine、多仓和混合车队也不能直接作为本包的单仓原件。[作者机构全文，表3、5.1节和数据声明](https://pure.tue.nl/ws/portalfiles/portal/309283747/1-s2.0-S0957417423014811-main.pdf)

结论：需要数据权利人提供现成、允许研究复用的单仓100客户任务与原始物理字段。不能从论文表格重造实例，不能删除仓库或温控结构得到替代任务。

### SVRPBench：有 100 客户档，单位及静态兼容性未证明

作者仓库和数据卡列出 100 客户、单/多仓、时间窗与容量变体，标为 MIT。数据卡同时要求登录并接受共享账户信息的访问条件。公开结构包含可选时间窗/旅行时间，没有在所读说明中闭合原文件的质量单位、客户服务时长及 20 吨静态映射。实际独立几何数量、具体100客户文件是否满足字段，均为 `UNKNOWN`。[作者说明](https://github.com/yehias21/svrpbench) · [数据卡及访问条件](https://huggingface.co/datasets/Yahias21/vrp_benchmark) · [接口字段](https://raw.githubusercontent.com/yehias21/svrpbench/main/vrp_bench/core/instance.py)

结论：不能通过取某个随机实现、补服务时长或假定需求单位来直接准入。本轮未接受账户信息共享条件，也未取得受限文件。

### JD100：真实城市来源线索，缺硬窗、单位及许可闭合

原论文报告北京 JD100，并指向作者仓库；仓库公开列表含 `jd instances.rar` 和两个 XLS。论文采用时变路网、Haversine距离；本轮所读元数据与说明尚不足以确认100个强制配送客户的完整双边硬窗、服务时长、kg需求及20吨兼容性。仓库未见明确数据许可，原城市几何与既有训练曝光也未做精确核对。[原论文](https://www.mdpi.com/2071-1050/15/4/3208) · [作者仓库](https://github.com/JinYuanzhi/CVRPrni)

结论：取得持有人关于原任务字段和许可的说明之前，不解读文件名中的100为完整准入，不把时变路网平均化后冒充冻结问题。

## 其余来源的确定差异

- **现有 Hülagü VRPTWQ**：100客户、kg/km/min及20吨定义齐全，但仍是当前四族的 Solomon 变换；56个文件不是56个新几何。本轮重新读作者说明，未复算旧实例。[作者来源](https://github.com/SelinHulagu/vrptwq-solomon-instances)
- **Gehring–Homberger**：官方扩展为200/400/600/800/1000客户；不能裁成100客户后登记本协议确认。[维护机构](https://www.sintef.no/projectweb/top/vrptw/homberger-benchmark/)
- **Delivering Data**：真实希腊药品配送，9天各60—85个请求；质量kg、时间min、距离km在论文有定义，但原地址不公开，采用道路距离和交通场景矩阵。不能合并不同日订单凑100客户；文章许可与数据许可另记，Zenodo页面未解析出完整数据许可文本。[原论文](https://pmc.ncbi.nlm.nih.gov/articles/PMC12206052/) · [数据原库](https://zenodo.org/records/15310106)
- **深圳两级协作数据**：MIT，说明为3供应商、7门店、140客户，两级分配身份明确；坐标和需求的物理映射未闭合。删去上层或抽100客户会改变任务。[作者说明](https://raw.githubusercontent.com/Merrill-Han/2E-MOCVRPTW-dataset/main/README.md)
- **MVRDC 2026**：作者公开目录为10/15/20/200客户，原任务有鲜/冻分舱、frigobox和异构车；未见100客户目录，容量含体积语义，数据许可未确认。[作者实例目录及说明](https://github.com/Masmoudi-Amine/MVRDC-/tree/main/Instances)
- **Southampton D2926**：机构记录说明为 split pickup/delivery with cross-docks，按订单、供应商及配送点组织，CC0。不是现成的100客户单仓纯配送数据；不能仅因另一论文称其可用于VRPTW而忽略原库身份。本轮原库直开返回403，采用机构页面可检索正文，未读取压缩原件。[机构原记录](https://eprints.soton.ac.uk/487169/)
- **Vienna 2026 易腐库存路径**：公开9个文件名为 `r112_30p_40c` 的多期/需求情景，文件表并非100客户静态任务。许可及精确几何未闭合，不把名称中的r112直接当成已完成坐标匹配。[原库](https://zenodo.org/records/21625562)
- **VRSP-OAPRL**：CC BY4.0；100可指订单数，示例仅20个客户，每客户多订单；温度窗口、拒单、到期和寿命不是本包全部强制客户的双边服务硬窗。[原库v3](https://data.mendeley.com/datasets/yrdc5d6j93/3)
- **Dynamic PDPCDPG**：CC BY4.0，来自Wen/DTU的动态取送和越库扩展。不能删除取货、越库及动态到达后声称是同一原任务；100客户、kg/km/min及精确独立几何仍未知。[原库v2](https://data.mendeley.com/datasets/93w8ynrk59/2)

## 缺口与后续顺序

缺少的是至少一批**现成、可研究使用、字段与物理单位完整且空间未暴露**的100客户单仓静态任务；不是缺少能下载的VRP文件。

取得原件后，先核来源与许可、完整客户计数和物理字段，再隔离已有四空间族及其父几何；不能按TAIL_LABELLED收益筛选数据。只有准入通过，才锁定确认清单、独立空间样本数、种子、60秒对照、统计与实用门槛、整数调用池和含回收预留的总预算。统计单位必须是独立几何；同几何的窗口或种子先内部汇总。不能把开发批的R/RC门槛机械改写成新来源的空间确认门槛。

本轮没有满足准入的源，因此未生成可启动数值计划、ACTIVE scope或确认输出目录，也未连接5090、加载权重或评价路线。未来符合条件时仍使用受审批的 `require_escalated` 调度、同一服务器单CPU资源口径；资格/工程/审计/资源触限停止后续启动，同次保存并回收已有原件，零数值重试。

## 证据与费用范围

来源核查使用公开原库、作者说明及可访问论文，不是穷尽性全球数据综述。网页访问失败及没有读取的压缩内容单列为未知；文件存在不冒称字段审查通过。原始XTW文本仅用于核实格式与单位，没有路线评价、单客可行性计算或方法分数。

本包调研活动独立记账。启动记录之前的初读未有单调计时，完整实耗保留 `UNKNOWN`；当前用户消息的会话时间戳为完整本轮起点上界，结合关账时间登记保守墙钟上界。另列已测单调区间，不将该区间冒称完整准备实耗。旧专项费用和已结束的总保护不转入本包。[关账记录](activity_close.json)

## 后续原件核查 source_file_review01

已取得XTW完整生成说明与n101原文件，以及SVRPBench作者机构公开Parquet。XTW恰为100客户的实例只有1个；SVRPBench公开文件缺少窗口、服务与旅行时间字段，单仓100客户TW组10行仅2套坐标。已排除这些100客户坐标与旧四族的相似复制，但原物理准入仍未满足。TAIL_LABELLED保持锁定，派生数值任务建议尚未应用，实验未启动。5090无法运行时可选3080，整批配对仍需同机。[原件核查](source_file_review01/REPORT.md) · [最小修订建议](source_file_review01/PROTOCOL_REVISION_PROPOSAL.md)
