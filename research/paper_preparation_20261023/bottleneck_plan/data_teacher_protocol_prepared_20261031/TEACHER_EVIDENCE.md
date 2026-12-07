# 经济教师证据与唯一处理

**TEACHER_ADMISSION_NOT_ESTABLISHED_FOR_NEW_GEOMETRIES。** 原基础已有完整经济教师训练及全池升级。新数据未准入，尚无新train全池C0/C1质量差额，不能以旧四标签或历史升级替代。

## 现有合法train证据

只读取历史task身份、生成元数据及已存evaluation，不重新评价路线。当前冻结训练按3动力学×2品质阈值、名义货值形成六条件；同一实例六条件并非六个独立几何。所有下列记录均在各自折role=train内合法，不因某实例也是另一折的test标签而把历史合法训练改写为违规，也不据此解锁原outer-test。

|历史教师池|实例/条件记录|生成及预算|已存平均提升U|最差提升U|提升/已存审计标记|已存生成耗时s|
|---|---:|---|---:|---:|---|---:|
|fold0全池升级|38/228|旧同折经济VNS标签→单调ALNS1秒/≤100000迭代，seed1000；旧VNS首代精确时限本包未定位|5232.722217|2669.360919|228/228；228条independently_audited=True|229.681218（升级阶段）|
|fold1|20/120|VNS0.2秒/≤1000迭代→ALNS1秒/≤100000迭代，seed1000|5265.705968|2210.598533|120/120；120条True|131.605161（生成阶段）|
|fold2|9/54|同fold1固定配方|6433.636148|3575.766665|54/54；54条True|58.878289|
|fold3|27/162|同fold1固定配方|4807.666310|2881.949153|162/162；162条True|177.819065|

汇总是对保存金额的减法和均值，不是新增审计。[teacher_evidence_summary.csv](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/teacher_evidence_summary.csv)给出原件路径。四池有跨折重叠，564条不能当564个独立任务或几何；原成本也不能因本轮引用再入账。

fold0原件为[teacher_refinement.json](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/algorithm_dev_20261021/remote_3080/dev03/outputs/teacher_upgrade/teacher_refinement.json)。其228条before/after、gain_U、iterations和elapsed_s保留完整，outer_test_cases_used=0。dev09的[old_teachers](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/old_teachers/train/teachers.json)与[upgraded_teachers](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/algorithm_dev_20261021/remote/dev09/outputs/upgraded_teachers/train/teachers.json)task逐项相同，保存评分独立给出同一升级幅度。生成路径为[teacher_upgrade.py](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/teacher_upgrade.py)。fold1—3原件位于[既有生成输出](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/algorithm_crossfold_20261021/teachers_3080_attempt03/outputs)，实际配方可见[crossfold.py的teachers函数](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/crossfold.py)。源码只读未执行。

保存的True证明原生产路径进行了相应严格/独立审计；它不等于本轮复核每条路线，也不补齐旧接口请求、缓存miss、直接计算、独立计算的全分账。这些旧教师阶段分池计数目前UNKNOWN，不能填0或拿迭代数代替精评数。跨硬件生成秒数不能直接作为未来保护上限。

[METHOD_FINAL](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json)与[12终点来源表](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/data_teacher_protocol_prepared_20261031/checkpoint_training_sources.csv)绑定的是这些已升级池。repeat03已经完成12终点和705次求解；本轮不训练、不换教师、不加载检查点。

## 已有替换研究的边界

[四教师配对训练](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/docs/static_delivery_research_20261021/MASKCO四教师配对训练_v1.md)只改228中的索引2/74/140/188，其余224条相同。四条来自预定原ALNS60秒路线，标签均值+306.768181 U；两个学生共享初始化与采样/掩码，1440步中实际不同批次26次。学生60秒−13.887784 U、2/4改善，方案STOP。它不证明完整新几何教师升级无效，也不提供重跑四条的资格。

旧全池升级回答了“同折经济VNS弱标签经1秒ALNS升级后可用于基础训练”；不是当前新协议的空白。原偏好采集未过门槛、训练NOT_TRAINED，目标和数据类型均不同。本研究不得恢复偏好训练或旧D/F、有向头、校准、序列、前瞻、SWAP*、档案。

## 唯一候选教师配方（DRAFT，待审批）

数据准入后，每个新合法train实例保留全部六条件，不用测试/确认成绩挑教师，不按教师收益删困难实例：

1. **C0原质量档**：从冻结共同确定性初解出发，使用现行经济VNS0.2秒/1000迭代、seed1000，再用现行完整目标ALNS1秒/100000迭代、seed1000；完整严格评价与独立审计。此档明确采用现有crossfold生成配方，不把历史fold0首代未知时限补成已知。
2. **C1高质量档**：从对应C0完整路线出发，追加唯一一次冻结完整目标ALNS60秒、至多1000000迭代、固定seed8300，保留在预算内审计通过的最好可行路线；无改善则保留C0。每条件一次，不搜索算法、时限、种子或标签版本。使用ALNS既有行为，不修改其算子/接受规则。
3. 生成与接受前审计计入各自规定搜索时钟；加载/JIT、有限收尾和独立后处理另设池，迟到结果不替代教师。生成器所有实际严格调用、缓存、直接计算、独立复算及失败均计费。上述1.2+60秒为搜索名义预算，不是整个教师流程硬墙钟，完整外层及各调用池尚待数据规模落实后批准。

C0/C1数据身份、条件数量、模型架构/输入/损失/优化器/掩码/更新数和在线B完全相同，仅路线标签质量不同。C0与C1离线生成成本分别披露；给教师更多计算不是学生在线加速或总成本更低的证据。

与旧工作的新增可辨识问题是：在未用于本轮选型的独立几何角色下，**全部预定train条件**的1秒档→60秒档升级，能否通过三根配对从头训练转为封存确认的60秒收益。不是首次经济监督、首次全骨干训练或新架构。若来源最终仍只有四旧几何、4条替换或同一旧配方重复，标REPEATED_TREATMENT_NOT_ADMITTED，不准备启动。新全池质量优势和学习转移目前都未建立。

## 训练前教师准入门槛（候选值，需一次审批）

先锁定完整train清单及六条件分母，然后对每条计算已审计真实ΔU=C1−C0。均值先实例内六条件平均、再几何内窗口平均、最后train几何等权。

|要求|候选规则|
|---|---|
|覆盖|预定train实例×六条件100%成对完成；无缺失、无角色污染、无择优删行|
|平均提升|train几何等权平均ΔU≥100 U|
|提升覆盖|至少ceil(2G_train/3)个train几何均值>1e−7|
|最差退化|每个条件ΔU≥−1e−7；来自单调保留C0，但仍独立核验|
|审计|全部教师覆盖/容量/硬窗/品质/回仓合格，独立金额最大绝对差≤1e−7 U；与原审计容差若不一致须在审批前统一并写明|
|费用|生成、审计、所有失败成本与分池账闭合；任何保护触限为NOT_COMPLETE|

100 U及2/3是新协议实用筛查建议，不是从新数据估计的效果或沿用旧通过标签。旧全池/四条成绩只能说明门槛需独立审批，不能保证达到。完整教师未过为TEACHER_ADMISSION_NOT_MET，六次学生训练一项也不启动；任何不完整/可信度失败保持NOT_COMPLETE。禁止靠延长、补种子或改另一教师算法补救。
