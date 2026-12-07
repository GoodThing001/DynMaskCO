> GVNS训练资格未完成：3进程在实例加载前因打包缺MASKCO布局退出1，21单元未启动，0有效性能结果；原登记禁止自动重试。41项执行前数据无关测试通过；补充测试发现截止声明缺陷，独立修复仅数据无关验证。结果：results/static_delivery/gvns_qualification_20261022/RESULTS.md。WM/m1仍STOP，validation/正式测试及监控关闭。以下历史记录保留。

> 最新已完成：WM工作解训练机制96单元独立核验；停止WM，不追加补救实验；验证仍关闭。结果：results/static_delivery/wm_mechanism_20261021/RESULTS.md。m1仍STOP，基础fold0仍12/12，监控PAUSED。以下历史记录保留。

> WM训练机制已于2026-10-22 08:44:39（北京时间）在空闲5090物理卡1启动一次；CPU[91]，独立tmux，12600秒上限，结果待完成及独立核验。启动前UUID/驻留进程/CPU和SHA已复查并保存快照，未共享GPU；排队不计实验时长。96单元与预算不变，监控PAUSED。以下未启动条目保留为历史。

> 当前新增：WM训练集机制96单元已独立登记，36项数据无关测试通过；尚未启动主实验，等待符合要求的空闲5090。执行入口：docs/static_delivery_research_20261021/WM训练集机制执行_v1.md。只允许四例fold0/train，新增训练与validation均0；m1仍STOP，基础预算12/12，监控PAUSED。以下已完成结果及草案状态是历史记录。

> 最新已完成：方法核对与下一阶段设计（无新实验）。22项数据无关门禁测试＋4项CLI拒绝检查通过；m1继续STOP。MASKCO作者机制与适配差异已逐项核对；GVNS仅规格，唯一WM工作解策略仅未启用草案。第0折基础仍12/12，正式测试和监控关闭。入口：docs/static_delivery_research_20261021/方法身份核对与下一阶段设计_v1.md。以下历史记录保留。

> 最新已完成：MASKCO引导ALNS训练集机制诊断，64有效主单元＋64对同状态探针独立核验。热图排序有贡献，但60秒低于基础MASKCO17.35 U，预登记门槛未通过，停止当前候选；附带旧测试存在范围偏离。结果：results/static_delivery/alns_mechanism_20261021/RESULTS.md。新增训练/验证配置均0，正式测试关闭，监控仍暂停。v3仍为最新完整跨折开发基线；以下执行中条目保留历史身份。

> 当前新增：MASKCO引导ALNS的第0折train机制诊断（执行中），不重训、不增加validation配置、不恢复周期监控。入口：docs/static_delivery_research_20261021/MASKCO引导ALNS训练机制_v1.md。v3仍为最新完整开发基线，百分比口径另有追加更正。

> 2026-10-21 v3已完成独立核验并追加封存。完整结果：results/static_delivery/algorithm_crossfold_20261021/RESULTS.md；累计预算v4。尚无独立改进方法，正式测试仍关闭。以下执行中状态为保留的历史记录。

> 2026-10-21 v3执行中：当前新增执行入口：固定配方跨折验证v3；v2仍为最新完整封存结果，v3待全部核验。
> 预登记：configs/static_delivery/crossfold_prereg_v1.json；累计预算：results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json。已追加训练精度纠错记录，dev17排除、新dev20执行折1；正式测试关闭。

# 全项目文档索引与版本状态

最新完成入口：[算法诊断与续训结果](static_delivery_research_20261021/算法诊断与续训结果_v1.md)、[训练README](../scripts/static_profit/README.md)、[最终核验凭证](../results/static_delivery/algorithm_diagnostics_20261021/final_delivery.json)。dev11/dev12均完成，448固定/56墙钟/2185有效incumbent独立核验；保留第0折基础1440步/mask20，D候选不续训。72项科研冻结未变；第0折基础预算已满12，不能重置。以下启动阶段条目为历史。

最新结果：[算法诊断与续训](static_delivery_research_20261021/算法诊断与续训结果_v1.md)、[诊断审计](../results/static_delivery/algorithm_diagnostics_20261021/diagnostic_audit.json)、[v2配置账本](../results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json)。dev11贡献诊断已完成，D未通过续训门槛，dev12仅基础版两分支正在执行。以下登记/启动阶段描述保留，以本条和训练README为准。

最新任务：[神经贡献诊断登记](../configs/static_delivery/diagnostic_prereg_v1.json)、[验证预算账本](../results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v1.json)、[最新完整dev09＋dev10结果](static_delivery_research_20261021/dev09_dev10完整结果.md)。dev11运行配对排序/筛选/墙钟对照；固定20客户训练遮蔽与搜索10/20的匹配问题按登记考察，后续训练有条件且预算受限。旧开发账本快照保留，当前基础版/D各剩2组训练候选空间，正式外层测试关闭。以下首轮“已启动/待核验”的条目保留历史身份，以本条及当前训练README为准。

对比方法目录按用户确认的7项重构：[CC_Compare](../../CC_Compare/README.md)、[方法资格](../../CC_Compare/configs/methods.json)、[迁移与核验](../results/cc_compare_organization_20261021/README.md)。此前20项适用性审查是历史候选池，不等于当前文件夹保留清单；评分、训练与冻结路径保持不变。

目录整理入口：[工作区导航](../../工作区导航.md)、[工具分类](../tools/README.md)、[结果分类](../results/README.md)、[迁移与核验](../results/workspace_organization_20261021/README.md)。历史运行清单保留原路径；资料工具重新运行使用分类后的新路径。

最新开发：[耗时与教师改进](static_delivery_research_20261021/耗时与教师改进.md)。同精度GPU固定工作量优化、180份路线审计、228份教师改进已完成；旧/新教师1440步配对训练开发对照已启动，结果尚待核验。科研封存及正式测试门槛不变。

训练策略与参数入口：[静态净效益算法README](../scripts/static_profit/README.md)。区分dev04已验证的开发配置与正式待定项；科研协议已冻结，训练策略及超参数尚未最终冻结。

最新算法证据：[5090四变体首轮结果](static_delivery_research_20261021/5090首轮算法结果.md)。四变体完整骨干各240步、4验证例×6方法=24份路线本地独立复算通过，63份报告SHA；D对基础均值+2798.17 U，组合−546.71 U，均未证明胜过传统方法。仅开发验证，正式测试关闭。

**当前算法阶段（2026-10-21）**：[静态多车总净效益MASKCO候选与边界](static_delivery_research_20261021/算法阶段_v0.md)、[当前代码](../scripts/static_profit/run.py)、[开发核验](../results/static_delivery/algorithm_dev_20261021/README.md)。科研72项正式封存，算法train/validation开发已经开始，5090及JAX CUDA梯度已核验。四种模块变体与ALNS/VNS均适配同一冻结目标。尚未达到方法与检查点正式锁定门槛，不开放外层测试，不宣称优胜。下述“未训练”“待冻结”及RRP v3表属于此前阶段，不能覆盖本条。

科研冻结权威入口：[v1审查与冻结决定](static_delivery_research_20261021/科研冻结审查_v1.md)、[预先分析计划](../configs/static_delivery/publication_experiment_freeze_v1.json)、[独立审查结果](../results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/audit_summary.json)、[封存清单](../results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json)。94条最优排程LP、39条品质冲突、九例路由冲突、141组货值排程及47例等价目标恒等式通过；基础模型SHA未变。新增严格评价边界，正式方法测试须满足执行门槛。此前“已选定”记录为冻结前预检阶段。

当前选定研究协议：[组合模型与数据尺度v1](static_delivery_research_20261021/组合模型与数据尺度_v1.md)、[冻结配置](../configs/static_delivery/publication_model_v1.json)、[实算预检](../results/static_delivery/publication_protocol_v1_preflight_20261021/summary.json)。56份作者100客户原数据、47例可行/9例证据排除，275K零阶品质和80%阈值、虚拟U最大净效益；4组几何四折，188份路线集合独立重算。恒温、择时出库、相对货值转移均为明确模型选择，不是同一原论文完整复现；未新增神经训练或方法优胜结论。

2026-10-21最新研究入口：[面向静态冷链MaskCO论文的模型证据与实验协议](static_delivery_research_20261021/论文实验协议.md)、[原件与单位核验](static_delivery_research_20261021/verification.json)。以可引用数值模型推进算法实验，真实业务校准不再作为主线前置要求；同时列中科院/JCR证据年份与未认证范围。既有RRP基准及历史结果不改。本次无新训练或方法胜出结果。

同步日期：2026-10-20（含本轮用户授权的GitHub发布范围更新）。当前使用文档已同步到**协议v3、68项本地测试、服务器run06/run07**。研究快照和历史记录保留原阶段事实，文首明确适用范围；历史中的v2、44项、pending等不代表当前状态。

后续研究更新：用户已指定最大单次配送净效益、番茄和冷藏鲻鱼片、参数必须有论文来源；暂无价格，先做经典路由与品质变化。最新入口为[本轮证据包](static_delivery_research_20261020/README.md)、[初步结果](static_delivery_research_20261020/initial_results.md)、[参数与价值关系](static_delivery_research_20261020/论文参数与价值关系.md)、[新静态对比目录](../comparisons/static_coldchain/README.md)。12个经典路由解与9项新检查不等同于旧68项RRP验收，也不是新净效益结果。以下表保留已实现RRP v3基准的事实。

## 此前研究阶段的事实与依据

最新选型审查：[其他冷链论文的数据和商品](static_delivery_research_20261020/dataset_product_review/README.md)。11篇原始路由研究分清经典改编、作者假设与企业案例；4份新增原文、6张原页核对；7客户/3产品公开鲜切蔬菜表转录。文献数值候选与真实食品校准分开，不改变既有实验配置、客户原件和历史成绩。

最新证据审查：[同商品价值与制冷单位](static_delivery_research_20261020/direct_value_evidence/README.md)。藤熟番茄论文分级价格及接受指数不能替代樱桃番茄TA映射；9组单位计算与6项检查独立记录。旧72次ALNS假设结果保留，未新增利润或神经训练。

最新计算阶段：[文献数值情景净效益](static_delivery_research_20261020/net_benefit_scenario/README.md)。72次ALNS＋6共同初解、78份路由/财务重算、10项新语义检查；属于带新价值映射假设的数值研究。番茄验收阈值与真实物理/市场校准未闭合，未启动MaskCO新目标训练。既有RRP68项与经典路由9项检查按原阶段分别保留。

新增参数来源核查：[其他论文如何给初值、价格与随机算例](static_delivery_research_20261020/parameter_origins_followup/README.md)。区分实验读图初值、文献数值设定、市场调查和随机规则，已纠正鲻鱼约9分初值的过严表述；当时的调研候选部分已进入后续独立情景配置，旧v1配置/结果SHA不变。

| 项目 | 当前状态 | 可复核依据 |
|---|---|---|
| 任务 | 静态、−20°C、单仓配送；原单车RRP+同型多车方法扩展 | [使用说明](static_delivery/README.md) |
| 主协议 | `rrp_mip_dimensional_v1/source_day_domain`，式(20)系数2、MIP等待传热、表1量纲修正 | [参数公式](static_delivery/参数与公式.md)、[配置](../configs/static_delivery/rrp_source.json) |
| 9h | 显式`operational_tour_9h`总tour运行域；不与驾驶9h混用 | [论文审计](static_delivery_followup_20261020/paper_standard_audit.md) |
| 原数据 | 固定commit，原30实例/30参考及README，61文件SHA；需求/矩阵/33托盘容量不变 | [原清单](../data/public_sources_20261020/refrigerated_routing_rrp/download_manifest.json) |
| 参考审计 | 主一天域30份可行，显式9h域28份；全部参考成本仍未一致 | [run06原始审计](../results/static_delivery/remote/run06/outputs/followup/audit/reference_audit.json) |
| 等待标签 | 论文服务前统一索引；D1-n9原8值保留，完整等式唯一证明的9零向量另记派生 | [当前加载说明](static_delivery/README.md) |
| 本地测试 | 68项通过、0失败/错误 | [测试XML](../results/static_delivery/followup_20261020/tests_final.xml) |
| 服务器完整骨干 | run06：16+6层、256维8头，3步各237组更新，重载预测一致 | [run06验收](../results/static_delivery/followup_20261020/server_run06_verification.json) |
| 全量分车 | 原30实例×两域60次检查可行，每域22例1车、8例2车 | [run06扫描](../results/static_delivery/remote/run06/outputs/followup/fleet_scan/scan.json) |
| 实际两车 | run07：原n34三个方法均2车，覆盖/载量/成本独立重算通过 | [run07验收](../results/static_delivery/followup_20261020/server_run07_verification.json) |
| 审批状态 | 早先阻塞已经恢复，两个run退出0，合计10份输出SHA通过 | [当前执行记录](static_delivery_followup_20261020/执行记录.md) |
| 科学边界 | 未复现作者完整LAHC/MIP/CP；未建立方法收益/正式泛化，模型本次未胜局部搜索 | [当前交付](static_delivery_migration_20261020/交付与自主判断.md) |
| 未启用 | 番茄/鱼品质、多温舱pilot及无来源固定车费 | [产品候选及缺项](static_delivery_migration_20261020/参数论文核验.md) |

## 当前使用与工程入口

- [本地对照方法资料](../comparisons/static_coldchain/README.md)（源码保留，不属于本轮RRP验收）。
- [GitHub同步与本地文件范围](../../GITHUB_SYNC.md)、[静态结果入口](../results/static_delivery/README.md)。用户已授权本轮提交与正常快进推送；大型本地归档、模型和私有配置不在Git镜像范围。

- [根README](../../README.md)、[工作区导航](../../工作区导航.md)、[工程规则AGENTS](../../AGENTS.md)、[根CLAUDE入口](../../CLAUDE.md)。
- [扩展README](../README.md)、[项目当前状态](../项目当前状态.md)、[扩展导航](../00_项目导航.md)、[扩展CLAUDE入口](../CLAUDE.md)。
- [运行说明](static_delivery/README.md)、[启用参数和公式](static_delivery/参数与公式.md)。
- [本轮资料入口](static_delivery_followup_20261020/README.md)、[已完成实施计划](static_delivery_followup_20261020/实施设计与计划.md)、[顺序执行记录](static_delivery_followup_20261020/执行记录.md)。
- [迁移资料导航](static_delivery_migration_20261020/README.md)、[当前交付与实施判断](static_delivery_migration_20261020/交付与自主判断.md)。
- [本文同步核验](static_delivery_followup_20261020/文档同步核验.md)。

## 研究快照与历史文件

以下资料保留研究者当时可见的证据、路径和工作范围；文首已标明它们的身份，不能从“未运行”“单车首轮”推断当前实现仍未完成。

| 文件 | 适用范围 |
|---|---|
| [已批准原设计](static_delivery_migration_20261020/静态冷链配送迁移设计.md) | 首轮单车设计基线，工程已实现；后续v3/多车由补充计划细化 |
| [原实施计划](static_delivery_migration_20261020/实施计划.md) | 已执行的首轮计划，不是当前待办 |
| [清理前本地盘点](static_delivery_migration_20261020/本地依赖与归档盘点.md) | 旧文件数量/路径快照，不作为当前运行入口 |
| [首轮独立审查](static_delivery_migration_20261020/独立审查与修复.md) | v1/v2的41/44项阶段测试；当前68项及后续修复另见本轮记录 |
| [原迁移账本](static_delivery_migration_20261020/执行记录.md) | 顺序保留历史，文首当前状态优先 |
| [首轮参数研究](static_delivery_migration_20261020/参数论文核验.md) | 产品候选和原代数研究，旧RRP解释由v3标准取代 |
| [首轮公开数据研究](static_delivery_migration_20261020/公开数据集核验.md) | 候选来源/许可；未启用候选和中心清单已归档 |
| [论文逐式核查](static_delivery_followup_20261020/paper_standard_audit.md) | 来源判断与内部冲突；建议标准已落实，旧实现描述有阶段标签 |
| [多车候选研究](static_delivery_followup_20261020/multi_public_data.md) | 未发现完整原生多车冷链公开包；推荐的原RRP方法扩展已落实 |
| [服务器搜寻快照](static_delivery_followup_20261020/server_recovery.md) | 未找回独立缺项原件；不把后续同源run当新资料来源 |
| [历史保全与恢复](../archive/transition_20261020/README.md) | 保留原取货/NO-GO，不改写其裁决，不作为当前方法数据 |

## 版本与保全规则

当前以文首静态多车净效益科研冻结和算法入口为准；下表RRP v3及其检查点保留各自历史身份。历史原稿、PDF、原JSON/TXT、原失败及原归档SHA不修改。v2检查点run05及更早run不用于v3推理，旧RRP权重不充当新净效益模型权重。

本次同步前26份Markdown原字节另存于`archive/transition_20261020/documentation_before_sync_20261020.zip`，内含逐件SHA清单，不改写原取货/负结果两个ZIP。文档同步只更新导航、状态和版本说明，不修改代码、数据或实验数值。逐文件类别、哈希和链接检查见[机器核验](../results/static_delivery/followup_20261020/documentation_audit.json)。
