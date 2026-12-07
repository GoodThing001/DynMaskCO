> WM训练机制已于2026-10-22 08:44:39（北京时间）在空闲5090物理卡1启动一次；CPU[91]，独立tmux，12600秒上限，结果待完成及独立核验。启动前UUID/驻留进程/CPU和SHA已复查并保存快照，未共享GPU；排队不计实验时长。96单元与预算不变，监控PAUSED。以下未启动条目保留为历史。

> 当前新增：WM训练集机制96单元已独立登记，36项数据无关测试通过；尚未启动主实验，等待符合要求的空闲5090。执行入口：docs/static_delivery_research_20261021/WM训练集机制执行_v1.md。只允许四例fold0/train，新增训练与validation均0；m1仍STOP，基础预算12/12，监控PAUSED。以下已完成结果及草案状态是历史记录。

> 最新已完成：方法核对与下一阶段设计（无新实验）。22项数据无关门禁测试＋4项CLI拒绝检查通过；m1继续STOP。MASKCO作者机制与适配差异已逐项核对；GVNS仅规格，唯一WM工作解策略仅未启用草案。第0折基础仍12/12，正式测试和监控关闭。入口：docs/static_delivery_research_20261021/方法身份核对与下一阶段设计_v1.md。以下历史记录保留。

> 最新已完成：MASKCO引导ALNS训练集机制诊断，64有效主单元＋64对同状态探针独立核验。热图排序有贡献，但60秒低于基础MASKCO17.35 U，预登记门槛未通过，停止当前候选；附带旧测试存在范围偏离。结果：results/static_delivery/alns_mechanism_20261021/RESULTS.md。新增训练/验证配置均0，正式测试关闭，监控仍暂停。v3仍为最新完整跨折开发基线；以下执行中条目保留历史身份。

> 当前新增：MASKCO引导ALNS的第0折train机制诊断（执行中），不重训、不增加validation配置、不恢复周期监控。入口：docs/static_delivery_research_20261021/MASKCO引导ALNS训练机制_v1.md。v3仍为最新完整开发基线，百分比口径另有追加更正。

> 2026-10-21 v3已完成独立核验并追加封存。完整结果：results/static_delivery/algorithm_crossfold_20261021/RESULTS.md；累计预算v4。尚无独立改进方法，正式测试仍关闭。以下执行中状态为保留的历史记录。

> 2026-10-21 v3执行中：v3固定配方跨折开发验证已预登记并启动；完整结果尚未完成。方法身份：尚无独立改进方法。
> 预登记：configs/static_delivery/crossfold_prereg_v1.json；累计预算：results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json。已追加训练精度纠错记录，dev17排除、新dev20执行折1；正式测试关闭。

# 项目当前状态：静态多车冷链MASKCO总净效益优化

**本轮已完成并核验（dev11＋dev12）：**[诊断与训练选择](docs/static_delivery_research_20261021/算法诊断与续训结果_v1.md)、[当前训练README](scripts/static_profit/README.md)、[选定配方与检查点](results/static_delivery/algorithm_diagnostics_20261021/selected_recipe.json)。557份下载报告SHA、448份固定重建、56项墙钟和2185个神经incumbent通过独立审计；20项测试通过，72项科研冻结与780份只读Python原件SHA未变。第0折保留基础版1440步/mask20，搜索remove10/top-8；两个2880步候选均退步，D仍未证明优于基础。本折基础预算12/12，D10/12，严禁继续新增基础配置。正式方法/各折权重尚未封存，未用正式种子或外层测试，未提交/推送。下文“运行中/待核验”为阶段记录。

**最新已完成：**[贡献诊断结果](docs/static_delivery_research_20261021/算法诊断与续训结果_v1.md)独立核验384份固定工作量、48项墙钟结果和1757个有效incumbent，449报告SHA。基础热图对打乱/未训练控制有可辨认排序收益；D固定工作量3/4实例低于基础，仍为候选。本轮只续训基础版dev12，1440→2880，keep20/switch10配对；[v2预算](results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json)已计基础12/12、D10/12，其他三折未用。下条“dev11运行中”是启动阶段记录。

**当前任务：神经贡献诊断与实验基础完善。** 最新完整结果为[dev09＋dev10](docs/static_delivery_research_20261021/dev09_dev10完整结果.md)，32份验证路线已重算并封存为v1；基础适配是性能参照，D仍为候选。后续[诊断登记](configs/static_delivery/diagnostic_prereg_v1.json)已在dev11启动，只用第0折train/validation、种子1000。最新预算以[逐配置账本](results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v1.json)为准：基础/D历史各4组，诊断各6组，剩余各2组；功能验证没有免计，补跑同配置没有重复计。研究冻结72项与20项现行测试通过。下述首轮开发、旧“1组配置”和启动状态均为历史记录。

**5090首轮开发比较已完成**：[实跑结果](docs/static_delivery_research_20261021/5090首轮算法结果.md)。完整骨干四变体各240步，第0折4份验证原实例共24份路线独立复算通过；63份报告SHA核验。仅方向模块D相对基础适配均值+2798.17 U，F＋D均值−546.71 U；D仍低于ALNS/VNS，未建立方法优胜。单开发种子、单验证几何、短预算，正式测试尚未执行。此前启动/功能检查说明按阶段保留。

**当前阶段（2026-10-21）：科研模型已正式封存，算法开发和5090实验已开始。** 权威算法入口为[算法阶段v0](docs/static_delivery_research_20261021/算法阶段_v0.md)、[新训练/推理入口](scripts/static_profit/run.py)和[开发结果](results/static_delivery/algorithm_dev_20261021/README.md)。唯一业务目标为所有车辆合计的品质折算交付价值减距离与制冷费用；覆盖、容量、时间窗、完成时品质、回仓等为硬约束。候选方法增加可见部分路线品质上下文与方向去噪模块，四种变体配合同目标ALNS/VNS核验。

72项科研封存保持不变，封存SHA为`ad52f0fd475ebb22d187ce6dad3579f2f147a541fc7a82312941060d196692f9`。本地真实骨干小模型训练、检查点/优化器恢复和四臂独立审计已通过，10项语义检查通过。RTX5090及JAX真实CUDA梯度已核验，完整16+6层/256维骨干在独立目录执行。**算法仅训练/验证，尚无正式测试或方法优胜结论**；不能用三步功能检查证明算法效果。

以下保留选型、冻结前后及旧RRP阶段的历史记录；其中“未训练”“待冻结”和年化欧元描述只代表对应阶段，当前状态以上述算法入口为准。

文档版本：[全项目文档索引](docs/文档索引与版本状态.md)，区分当前v3与历史研究记录。

**2026-10-21科研复核与正式冻结已完成**：[科研冻结审查v1](docs/static_delivery_research_20261021/科研冻结审查_v1.md)、[分析计划](configs/static_delivery/publication_experiment_freeze_v1.json)、[冻结清单](results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json)。基础模型参数与原数据不变；94条路线独立LP最优排程吻合，39条品质不可行及9例原路由冲突确认，141组货值排程检查通过。新增严格评分入口拒绝非有限时刻且禁止正式评分关闭品质约束。冻结八种测试条件、四组几何划分、60s墙钟/十个独立训练重复及限定统计解释；不把四组坐标当空间显著性证据。模型/数据/分析规则已封存，方法实现与验证集内选参、训练检查点仍须在正式测试前单独锁定；没有新训练或算法优势结果。

当前已选定并冻结[组合模型与数据尺度v1](docs/static_delivery_research_20261021/组合模型与数据尺度_v1.md)：作者100客户VRPTWQ原文件、20吨/60kmh/90min服务/24h，恒温275K零阶品质、主阈值80%，最大运输净效益，统一虚拟货币U。允许各车择时出库，以运输品质保持率计龄；货值按RCR货值/距离费比转移，运输制冷费用保留作者比例，组合假设逐项公开。56例逐件匹配原ZIP；47例有完整可行路线，9例保留不可行证据；4组几何四折隔离，188份完整路线集合独立重算。39例有品质约束作用证书，47例均排除一客一车最优退化；均为协议预检，尚无新神经训练/算法优势。新配置独立于下述旧RRP和旧经济情景，不覆盖原结果。

2026-10-21研究优先级已按用户最新指令调整为**算法论文数值实验**：[论文模型、双分区与实验协议](docs/static_delivery_research_20261021/论文实验协议.md)。核对RCR货币损失/制冷费用、IJPE 80%与EJOR 90%—93%研究阈值；单位建议分钟/kg/km/人民币单次配送，允许全部货币项同比例归一化。真实企业价格/车型实测不再阻塞主算法实验，番茄和鲻鱼保留为扩展证据。2025版中科院1区表有原件逐行证据；JCR及部分2区仅高校标注，非2026最新官方认证。已完成2份新增全文、6张原页及换算核验；组合数据尺度与品质计时规则待冻结，未启用新配置、未新增训练/路线或方法优势结论。

最新数据/商品选型：[11篇冷链路由原始研究对照](docs/static_delivery_research_20261020/dataset_product_review/README.md)。多篇研究采用Solomon改编＋通用易腐商品数值设定，也有牛奶、鲜切蔬菜和鲜肉案例；不宣称全领域某商品最常用。已新增7客户鲜切蔬菜案例的发表距离/需求/有向速度表转录与有出处的成本数值候选。建议主实验用经典体系＋明确通用商品损失会计，食品案例另列；这是选型建议，尚未切换实验配置。完整实测品质—价值映射仍未闭合，没有新路线、利润或训练。

最新证据裁定：[同商品价值参数与制冷单位](docs/static_delivery_research_20261020/direct_value_evidence/README.md)。新增藤熟番茄运输论文的1600 USD/托盘参考价、低质/高质比0.4—0.8与源品质阈值55，完成9组单位计算和6项检查；55不能当TA55%，0.6仅为区间中点。完整同指标品质动力学及共同币种仍缺，未替换成新路线利润。下述72次搜索保留为假设研究，通用rho不再推荐为番茄校准默认。

2026-10-20后续用户指令：新研究目标为最大单次配送净效益，鱼选冷藏鲻鱼片，番茄/鱼品质与价格、车辆功率均需论文证据。最新进展见[文献数值情景净效益结果](docs/static_delivery_research_20261020/net_benefit_scenario/README.md)：6个完整100客户作者改编例，4种价值设定×3种子共72次ALNS搜索＋6个共同OR-Tools初解，78份路线/财务独立重算与10项新语义检查通过。中心假设18个配对中17正1负，未建立正式统计优势。TA到价格是显式新增假设，番茄可售阈值未配置，制冷采用稳态热负荷费用代理，不能称实际业务利润或完整食品品质合格；鲻鱼只做感官品质反事实，不计货币收益。原作者56例中9例在本轮明确时域存在必要条件冲突，原件不改，选择六类首个通过检查的实例。

前一阶段[论文证据与经典初步结果](docs/static_delivery_research_20261020/README.md)、[参数来源补查](docs/static_delivery_research_20261020/parameter_origins_followup/README.md)及[独立静态对比源码](comparisons/static_coldchain/README.md)保留：20项重点证据、7个官方仓库8份源码快照、两套56例；12份原Solomon经典解和30项品质参考计算保持原结果。文献初值与经济设定已找到候选，实际批次/市场校准仍缺；未运行新MaskCO净效益训练或效果比较。

以下是已实现的RRP v3冷冻基准状态，保留其原目标、检查点和结论，不将其年化成本冒充番茄/鲻鱼净效益。

2026-10-20，按用户批准的公开单车RRP→多车路线实施。当前为订单预先已知、−20°C配送；每车只装分配货物，逐客卸货，空载回仓。原动态取货和负结果为历史证据。

[当前说明与命令](docs/static_delivery/README.md) · [参数公式](docs/static_delivery/参数与公式.md) · [本轮执行记录](docs/static_delivery_followup_20261020/执行记录.md) · [论文审计](docs/static_delivery_followup_20261020/paper_standard_audit.md) · [历史归档](archive/transition_20261020/README.md)

当前协议v3，默认`rrp_mip_dimensional_v1/source_day_domain`：论文式(20)系数2、MIP等待传热、表1的σ乘法。9h总tour为另一个显式运行域；论文内部差异与仍缺前作全文/积分表头都已标注，不能称全文所有公式完全一致。

本地68/68测试通过；实际小模型3步训练每步37组更新，权重/优化器重载预测完全一致；单车和多车三臂均可行。30参考在主一天域均完整可行，9h域28份；全部参考成本仍未一致。全部30原实例×两种时域的60次近邻路序Split检查可行，每域22例用1车、8例用2车。功能结果没有建立正收益或泛化。

多车独立时钟、装载和托盘位置，全局恰好一次，成本逐车求和。原订单和33托盘容量不变；K为显式实验上限，Split仅优化给定排列/等待下连续分割。不是作者原生多车基准复现，也没有学习分车头。

服务器run06已完成当前v3完整16+6层256维骨干的3步训练，每步237组参数更新，重载预测完全一致，单/多车小例三臂和全量扫描通过。run07只读加载该检查点，对原n34实例的三个方法均实际使用2车；逐车载量/全局覆盖/空载返仓与本地独立成本重算通过。两个run退出0，10份输出SHA核验通过；当前检查点为results/static_delivery/remote/run06/outputs/followup/train/checkpoint。旧run05仅属历史v2。

当前活动区为`scripts/static_delivery/`、`configs/static_delivery/`、`data/public_sources_20261020/`和`results/static_delivery/`。原61文件与两归档包SHA复核一致，19保护记录、用户原4项Git状态保持，上游只读。番茄/鱼品质和多温舱pilot未启用；旧取货/NO-GO及证据缺口不改写。最终核验见`results/static_delivery/followup_20261020/verification_final.json`。
