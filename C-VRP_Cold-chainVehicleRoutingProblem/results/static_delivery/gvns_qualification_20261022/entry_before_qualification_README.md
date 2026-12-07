> 最新已完成：WM工作解训练机制96单元独立核验；停止WM，不追加补救实验；验证仍关闭。结果：results/static_delivery/wm_mechanism_20261021/RESULTS.md。m1仍STOP，基础fold0仍12/12，监控PAUSED。以下历史记录保留。

> WM训练机制已于2026-10-22 08:44:39（北京时间）在空闲5090物理卡1启动一次；CPU[91]，独立tmux，12600秒上限，结果待完成及独立核验。启动前UUID/驻留进程/CPU和SHA已复查并保存快照，未共享GPU；排队不计实验时长。96单元与预算不变，监控PAUSED。以下未启动条目保留为历史。

> 当前新增：WM训练集机制96单元已独立登记，36项数据无关测试通过；尚未启动主实验，等待符合要求的空闲5090。执行入口：docs/static_delivery_research_20261021/WM训练集机制执行_v1.md。只允许四例fold0/train，新增训练与validation均0；m1仍STOP，基础预算12/12，监控PAUSED。以下已完成结果及草案状态是历史记录。

> 最新已完成：方法核对与下一阶段设计（无新实验）。22项数据无关门禁测试＋4项CLI拒绝检查通过；m1继续STOP。MASKCO作者机制与适配差异已逐项核对；GVNS仅规格，唯一WM工作解策略仅未启用草案。第0折基础仍12/12，正式测试和监控关闭。入口：docs/static_delivery_research_20261021/方法身份核对与下一阶段设计_v1.md。以下历史记录保留。

> 最新已完成：MASKCO引导ALNS训练集机制诊断，64有效主单元＋64对同状态探针独立核验。热图排序有贡献，但60秒低于基础MASKCO17.35 U，预登记门槛未通过，停止当前候选；附带旧测试存在范围偏离。结果：results/static_delivery/alns_mechanism_20261021/RESULTS.md。新增训练/验证配置均0，正式测试关闭，监控仍暂停。v3仍为最新完整跨折开发基线；以下执行中条目保留历史身份。

> 当前新增：MASKCO引导ALNS的第0折train机制诊断（执行中），不重训、不增加validation配置、不恢复周期监控。入口：docs/static_delivery_research_20261021/MASKCO引导ALNS训练机制_v1.md。v3仍为最新完整开发基线，百分比口径另有追加更正。

> 2026-10-21 v3已完成独立核验并追加封存。完整结果：results/static_delivery/algorithm_crossfold_20261021/RESULTS.md；累计预算v4。尚无独立改进方法，正式测试仍关闭。以下执行中状态为保留的历史记录。

> 2026-10-21 v3执行中：本轮执行v3固定配方跨折开发验证，详见 docs/static_delivery_research_20261021/固定配方跨折验证_v3.md；不重复诊断或续训。
> 预登记：configs/static_delivery/crossfold_prereg_v1.json；累计预算：results/static_delivery/algorithm_crossfold_20261021/validation_configuration_registry_v4.json。已追加训练精度纠错记录，dev17排除、新dev20执行折1；正式测试关闭。

# 静态多车冷链MASKCO：训练策略与参数

更新：2026-10-21。**状态：本轮诊断和配对续训已全部核验；第0折开发选择为基础版1440步、mask20。正式跨折方法与检查点尚未冻结。**

最新结果：[诊断与续训](../../docs/static_delivery_research_20261021/算法诊断与续训结果_v1.md)、[选择记录](../../results/static_delivery/algorithm_diagnostics_20261021/selected_recipe.json)。dev11/dev12均退出0，557份下载报告SHA、448份固定重建、56项墙钟结果和2185个神经incumbent独立核验通过。训练热图在等候选数下优于打乱/未训练控制；D尚未超过基础。两个2880步候选均低于1440步参照，按预先规则保留1440步。基础预算12/12、D10/12，按[v2账本](../../results/static_delivery/algorithm_diagnostics_20261021/validation_configuration_registry_v2.json)执行，不再添加基础配置。

严格CLI入口新增`--timing-policy strict`，需单CPU亲和性及`--threads 1`；神经推理另需`--predictor compiled --matmul-precision highest --repair-implementation vectorized`，使用登记的top-8无额外回退修复和独立验证截止。legacy默认保留历史语义。严格模式已在训练r101完成CLI和独立评分检查，不能据此声称新增正式验证成绩或越过预算。

本轮[设计与计时契约](../../docs/static_delivery_research_20261021/算法诊断与计时_v1.md)在运行前登记。训练/打乱/未训练/均匀top-8控制与全位置臂完整保留，D负结果不删除。当前20项测试通过，72项科研冻结原件与780份只读Python源码SHA未变，正式外层测试继续关闭。

## 本轮第0折开发配方

| 项目 | 选择 |
|---|---|
| 模型 | MASKCO基础任务适配；16编码＋6解码、256维、8头、16输入通道 |
| 教师 | 升级教师228份；38个原训练实例×6品质条件，名义价格 |
| 训练 | 从头初始化；1440步，batch1；种子1000，教师步序打乱seed1001 |
| 遮蔽 | 全1440步遮蔽20个客户，未采用后半段切换10 |
| 优化器 | AdamW，lr1e−4，wd1e−4，全局范数裁剪1；恒定学习率 |
| 搜索 | 每次移除10客户；top-8、精确遗憾修复、无额外全位置回退 |
| 推理 | compiled/highest/vectorized；训练数据预热；验证solve单CPU＋一张5090 |
| 检查点 | dev09升级教师组基础版1440步；权重SHA见selected_recipe.json，NPZ仍在服务器 |
| 选择证据 | 严格10秒均值：1440=276249.63 U；2880/keep20=276048.16 U；2880/switch10=276077.66 U |

这里选择的是本轮配对候选中的第0折开发参照，不代表所有折的训练策略已正式锁定。训练交叉熵下降，但2880步的固定工作量重建在4/4实例均退步；不能以loss降低代替业务收益。D只保留候选，不作为已验证有效模块。

已建立[对比基线与迭代规则](../../docs/static_delivery_research_20261021/对比基线与迭代.md)：dev04封存为v0，dev09＋dev10完整比较追加封存为v1，历史结果保留。本轮监控已完成，不重复通知旧任务。

上一阶段基线：[dev09＋dev10完整结果](../../docs/static_delivery_research_20261021/dev09_dev10完整结果.md)。四模型均1440步，原dev09总任务超时124，dev10只补9项验证并退出0；136份下载报告SHA、456教师与32份验证路线核验通过。旧4核/回退修复与本轮严格1核/无回退契约不同，不能将两轮小额差异归因于某个模块。[dev09阶段结果](../../docs/static_delivery_research_20261021/dev09阶段结果.md)及[耗时与教师改进](../../docs/static_delivery_research_20261021/耗时与教师改进.md)保留历史身份。

已正式封存的是[科研模型](../../configs/static_delivery/publication_model_v1.json)、原始数据与[分析计划](../../configs/static_delivery/publication_experiment_freeze_v1.json)，共72项。封存SHA：`ad52f0fd475ebb22d187ce6dad3579f2f147a541fc7a82312941060d196692f9`。算法候选、240步训练和开发检查点不能据此称为最终方法。

## 任务与目标

静态、单仓、多车、必须完成全部订单的冷链配送。所有车辆合计净效益为唯一业务目标：

`最大化 Π = Σ(P × 需求质量 × 交付品质保持率) − 总距离费用 − 总制冷费用`。

单位为分钟、kg、km和虚拟货币U。主条件P＝5/3 U/kg、距离费用1 U/km、制冷费用0.0972 U/车·min、275 K、品质阈值0.8；容量20吨，原实例100客户，K≤100。覆盖、容量、服务开始时间窗、交付完成时品质、回仓及闭合路线均为硬约束。具体来源和适用边界以冻结配置为准。

## 当前训练方式

使用真实只读MASKCO骨干，从头初始化，做**教师路线监督的掩码去噪学习**。dev04教师路线由同目标VNS从共同在线近邻初解构造；新增改进教师从这些路线继续ALNS并保留最好可行解。二者都必须满足全部硬约束。当前不是直接以利润梯度训练的强化学习：神经训练损失为交叉熵；教师构造、路线重建与最终比较使用上述净效益。

每个训练样本保留全部原100客户和仓库，随机遮蔽20个客户相关边；模型预测邻接/后继关系。已保留边以及可见部分路线用于输入，隐藏教师的完整时刻不作为特征。客户行参与损失，仓库行权重为0；基础版使用无向邻接分布，方向版使用有向后继分布，原始交叉熵不能跨这两种标签直接排名。

## 历史开发配置：dev04（不是当前选择）

下表描述已完成的开发运行，**不是验证选参后的最终推荐值**。没有加载原作者预训练权重，也没有新增或扰动客户实例。

| 项目 | dev04实际配置 |
|---|---|
| 数据划分 | 几何隔离第0折；38份训练原实例，4份C2验证实例 |
| 训练条件 | slow/main/fast三种动力学×阈值0.8/0.85，共6种，名义P |
| 教师数量 | 38×6＝228份；每个实例/条件一份 |
| 教师搜索 | 同目标VNS，目标0.2s，最多1000轮；收尾审计另有耗时 |
| 教师与样本顺序 | 按实例/条件顺序轮转，未打乱；240步超过228份的部分重新轮转 |
| 配对控制 | 四变体共享教师文件、掩码序列、种子和训练步数 |
| 完整骨干 | 16编码层＋6解码层，256维，8头，输入16通道，float32 |
| 优化器 | AdamW；学习率1e−4，权重衰减1e−4 |
| 梯度处理 | 全局范数裁剪1.0 |
| 批量/累积 | batch size＝1；无梯度累积 |
| 学习率调度 | 恒定；当前无调度、早停或验证集最佳检查点选择 |
| 训练长度 | 每变体240个有效更新步；另做1步恢复核验，不计入保存权重 |
| 掩码 | 每步无放回均匀选择20个原客户；每次运行由种子重现 |
| 开发种子 | 1000；不冒充正式101—110训练重复 |
| 检查点 | 第240步保存权重、优化器、模型/数据/源码身份和SHA；推理重载该步 |
| 硬件与环境 | RTX5090 GPU0、限定4个CPU核；Python3.10.19，JAX/JAXLIB0.6.2、Flax0.10.4、Optax0.2.4 |
| GPU设置 | 导入JAX前指定CUDA；禁止静默回退CPU，关闭显存预分配，自动调优4，私有编译缓存 |

四种变体为`maskco_base`、`quality_only`（F）、`directed_only`（D）、`quality_directed`（F＋D）。F是可见部分路线的品质派生上下文；D同时包含有向上下文、后继监督和非对称输出，不能解释成只有一个线性头的消融。见[算法说明](../../docs/static_delivery_research_20261021/算法阶段_v0.md)。

## 历史推理与验证记录（dev04—dev09）

新增开发选项为`--predictor compiled --matmul-precision highest --repair-implementation vectorized`。同精度固定工作量中，合计阶段均值633.05→65.69ms，60份批量修复路线与原修复完全一致，180份路线独立复算通过；不宣称跨平台普遍加速或净效益已经提高。默认精度编译曾失败，不能直接省略`highest`。

共同可行初解→随机移除10个客户→神经热图筛选插入位置（top-k＝8）→按真实净效益增量做遗憾修复→严格完整评分。只用更好的完整可行解替换最优解；各方法使用独立评价缓存。

dev04只验证主品质条件和名义P，在c205—c208上比较四种神经变体及ALNS/VNS。目标每方法10s，迭代上限100000；包含收尾审计的实测略超10s，不称为严格截止实验。正式60s、1/10/60s结果记录、单CPU对照及完整计算核算仍需落实。

四模型均完成240步，重载预测与优化器恢复一致；63份报告SHA及24份验证路线本地独立复算通过。D比基础版平均高2798.17 U，但仍低于ALNS1332.76 U；F＋D比基础版低546.71 U。仅一个开发种子、一个验证几何，不能宣称正式优胜或泛化。见[完整结果](../../docs/static_delivery_research_20261021/5090首轮算法结果.md)。

## 正式固定前尚需确定

`train --teacher-file <已审计教师JSON> --sample-order shuffled --steps 1440`是新增对照入口。加载器核验来源SHA、折/角色、原100客户硬约束和六条件完整性；每轮打乱种子为训练种子＋1，掩码随机流不变。教师来源、采样顺序、具体步序和源码身份均保存，使用新输出目录，不覆盖dev04。

| 待定项 | 完成标准 |
|---|---|
| 最终模块 | 依据允许的验证集选择，并保留所有单模块消融及负结果；当前D仅是较有希望的候选 |
| 教师策略与强度 | 核验教师质量，确定生成预算和是否更新教师；0.2s不是最终认定值 |
| 训练长度、批量、掩码和优化器配置 | 在每折验证集内选择并记录预算，240步不视为已收敛 |
| 推理与重建参数 | 分别测量特征、前向、候选筛选和修复耗时，再验证共同实现及搜索参数 |
| 检查点选择与重复 | 明确选择规则，为每折、每正式种子从头训练并封存权重身份 |
| 公平计时和方法封存 | 落实冻结分析计划，固定源码、依赖、对照配置和全部方法/检查点清单 |

每方法每折最多12组验证配置，只使用该折允许的训练/验证几何；不能看外层测试再改架构或选参。当前入口只开放`train/validation`角色，正式测试仍关闭。上述项目完成后，才把本README改为“正式训练策略已冻结”并关联独立方法封存清单。

## 运行与复核

从扩展根目录`C-VRP_Cold-chainVehicleRoutingProblem`运行，使用`python -B`；默认小模型/三步参数只用于功能检查，正式骨干必须显式指定`--profile maskco_256`。任何新运行必须使用新的输出目录，不覆盖dev04。

复核已下载开发结果：

```powershell
python -B tools/verify_static_profit_panel.py --label dev04
python -B tools/audit_and_seal_publication_protocol_v1.py
```

服务器新面板使用`tools/static_profit_remote.py`的`stage/start/status/pull`；`start --job panel --steps 240 --profile maskco_256 --backend cuda --gpu-index 0 --gpu-autotune-level 4`可执行当前开发配置，须搭配未使用的`--label`且先检查资源。该助手当前固定第0折开发面板，不能当作四折正式实验入口。凭据留在现有私有配置，不复制进README或上传包。

源码：[训练入口](run.py)、[真实骨干与优化器](profit_neural.py)、[任务与特征](profit_core.py)、[重建和搜索](profit_search.py)。实跑依据：[dev04命令与资源](../../results/static_delivery/algorithm_dev_20261021/remote/dev04/started.json)、[训练运行身份](../../results/static_delivery/algorithm_dev_20261021/remote/dev04/outputs/train/run_identity.json)、[独立审计](../../results/static_delivery/algorithm_dev_20261021/remote/dev04/local_panel_verification.json)。
