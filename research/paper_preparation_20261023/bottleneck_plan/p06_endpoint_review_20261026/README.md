# p06 rc101/1006端点不一致复盘

状态：**READ_ONLY_REVIEW_COMPLETE / REPAIR_DRAFT_NOT_APPLIED**。

不一致发生在原生HiGHS内部，早于Python读回和路线映射。归档向量与接口返回目标一致，端点弧映射也正确。实际构建`222cce7`中存在一处具体的保存顺序缺陷：候选恢复到原空间后，先覆盖原空间已保存解，再由调用方检查该候选是否仍改善搜索上界；不再改善时，上界保留旧值，解向量却可能已经变差。这个源码机制与本批原生日志完全相符，但归档没有内部候选逐次追踪，不能确定是哪次候选或哪次内部修复触发。

## 1. 三层证据

|层次|核对结果|结论|
|---|---|---|
|原生求解器总结|primal bound=27028.9611676；同一总结中返回解objective=27242.7072005|不一致在C++日志中已存在|
|接口与向量|归档返回向量的原成本点乘=27242.70720053611，恰等于归档getInfo.objective_function_value|Python没有把27028改成27242；它读回的是原生实际保存的另一向量|
|端点映射|从归档向量独立读取启用槽与有向弧，所得36条路线与returned_routes.json、endpoint.json逐项相同|不是列错位、方向翻转或路线重建错误|
|原业务审计|原已完成严格/独立审计的U=260090.62613231075，低于B 213.74603340774775U|负结果真实保留，本轮没有重新评价路线|

原生向量层损失差为213.7460329212554，已足以解释主要差距。不是把目标正负号或名义常数弄反：V0=287333.3333333334，模型目标一直是最小化损失J，U=V0−J。

原始文件：

- [原生日志](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p06_5090/download/outputs/contexts/rc101_1006_wall60_U_iteration1112/native_highs.log:22)：启动解采纳消息；末尾68—83行保留不一致及Repair LPs记录。
- [原接口结果](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p06_5090/download/outputs/contexts/rc101_1006_wall60_U_iteration1112/solver_result.json)：fun=27242.70720053611，模型状态kTimeLimit、run状态kWarning、info.valid=true。
- [原p06读取与保存路径](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026/p06_5090/download/source/fixed_skeleton_gap_remote.py:217)：同一对象run之后直接getSolution，223—225行将col_value保存为returned_endpoint.npz；252—254行按该向量解码并审计，没有B替换。
- 本目录vector_evidence.json与changed_arc_incidence.csv仅由已有向量、模型数组和路线JSON生成；没有导入优化入口、业务模型或路线评价器。

## 2. 对应实际构建的源码链

使用运行记录中的HiGHS1.8.0/**222cce7**。此前能力说明引用的v1.8.0发布标签与该构建源码有差异，不能仅按版本号引用行号。本目录只读保存官方仓库222cce7源码及MIT许可证，不安装、编译或替换任何包；来源URL见source_records.json。

1. **启动解确实进入原生状态。** `HighsMipSolver`构造器把完整输入列向量和计算目标保存为`solution_`、`solution_objective_`；`runSetup`将其转入缩减空间，打印可行启动消息并更新`upper_bound`。[构造器](source_222cce7/src/mip/HighsMipSolver.cpp:46)，[runSetup](source_222cce7/src/mip/HighsMipSolverData.cpp:696)。
2. **候选在后变换/修复前被判为可能改善。** `addIncumbent`先以缩减空间`solobj < upper_bound`决定`possibly_store_as_new_incumbent`，然后调用`transformNewIntegerFeasibleSolution`。[源码](source_222cce7/src/mip/HighsMipSolverData.cpp:1419)。
3. **原空间向量提前覆盖。** transform先undoPrimal并计算原空间目标；必要时内部固定整数变量做修复。只要转换后的候选可行且possibly_store为true，就写入`mipsolver.solution_`及`solution_objective_`，此处未与已有可行解的原空间目标比较。[后变换](source_222cce7/src/mip/HighsMipSolverData.cpp:977)，[内部修复](source_222cce7/src/mip/HighsMipSolverData.cpp:1082)，[提前写入](source_222cce7/src/mip/HighsMipSolverData.cpp:1143)。
4. **变差后只拒绝上界更新。** transform返回后，调用方用转换后的目标再次比较；`solobj >= upper_bound`便直接返回false。此时没有撤销第3步已覆盖的解。因此可能出现`upper_bound`仍为27028.961...，`solution_objective_`却为27242.707...。[源码](source_222cce7/src/mip/HighsMipSolverData.cpp:1428)。
5. **两个不同成员分别进入日志和API。** cleanup从`mipdata_->upper_bound`计算primal_bound，日志另打印`solution_objective_`。[bound来源](source_222cce7/src/mip/HighsMipSolver.cpp:703)，[两个日志字段](source_222cce7/src/mip/HighsMipSolver.cpp:780)。Highs::callSolveMip把`solver.solution_`交给外部解对象，并将`solver.solution_objective_`写入info；getSolution直接返回该解对象。[C++导出](source_222cce7/src/lp_data/Highs.cpp:3905)，[info导出](source_222cce7/src/lp_data/Highs.cpp:3934)，[getSolution](source_222cce7/src/Highs.h:461)。

这条路径说明为何原生日志中的较好primal bound并不保证getSolution返回同一目标的向量。接口忠实导出原生已保存向量，不负责从bound反造路线。

可核查的官方固定构建链接：[HighsMipSolverData.cpp](https://github.com/ERGO-Code/HiGHS/blob/222cce7/src/mip/HighsMipSolverData.cpp#L977)、[HighsMipSolver.cpp](https://github.com/ERGO-Code/HiGHS/blob/222cce7/src/mip/HighsMipSolver.cpp#L668)、[Highs.cpp](https://github.com/ERGO-Code/HiGHS/blob/222cce7/src/lp_data/Highs.cpp#L3864)。

## 3. 已验证事实与尚不能定位的部分

**已验证：** B完整提交且被MIP声明可行；返回向量与B的整数弧不同（移除9条、增加8条，车辆37→36）；返回向量原成本点乘与API目标完全一致；原始矩阵与同规则归一化矩阵对返回向量的最大行违反量均为4.55e−13；原生总结自身的bound/解目标不一致；端点映射和原审计记录一致。

**源码层明确存在：** 先覆盖原空间解、后比较转换后目标的顺序，允许“拒绝更新bound但留下较差解”。这是实际构建中的可达保存逻辑缺陷，而不是对Python或路由算法的猜测。

**对本条最有依据的解释：** 一个在缩减空间看似改善的候选，经后变换或内部修复后变差，覆盖了B，而上界仍保留B。日志记录2次内部Repair LPs，进一步表明修复分支实际出现过；但没有候选级前后目标、触发节点和原空间向量快照，不能把最终覆盖确定归给某一次Repair LP，也不能量化归一化、小系数或具体约束对触发的作用。

本轮没有重放HiGHS、调用模型方法或读取新客户数据来补这一追踪缺口。

## 4. 单独记录的模型—业务桥接残差

返回向量的V0−cᵀx=260090.62613279728U；原归档规范出库业务值为260090.62613231075U，相差**4.865287337452173e−7U**。这高于1e−7，不能把它写成“原生模型目标与规范业务值在1e−7内等价”。它与原严格/独立路线评价之间的审计差是不同概念；后者原记录为0，本轮未重算。

该微小残差远小于213.746U，并且原生bound/解目标在路线映射前已经差213.7460329，不能以此桥接残差解释主要不一致。本报告保留原容差，不舍入抹平、不放宽标准。已有P0将MILP时刻视为外松弛、端点另行规范评分；本轮不进一步认证其端点桥接误差。

B向量投影的路线列表顺序与原B JSON不同，但有向路线集合完全相同，符合固定骨架槽与R-only新槽的排列方式；实际返回端点则连列表顺序也逐项相同。这不是此次端点金额偏差的来源。

## 5. 最小修复草案

### 原生保存逻辑

`native_storage_guard_DRAFT.patch`只在原空间可行分支的赋值前增加判断：只有当前无可行解，或候选原空间目标按原目标方向严格更好，才一起更新解向量、目标与可行性指标。后续上界比较保持原样，平分保留原已知可行解，不增加EPS、不改模型/目标/邻域/时限/求解参数。

补丁尚未应用、编译或测试，不修改共享SciPy包装器或安装包。真正验证需要另行批准隔离构建与最小测试；修改后的构建必须有独立身份，不能继续冒充原222cce7字节。当前准备不构成更换环境或新求解授权。

后续必要的无求解单元检查应聚焦保存不变量：转换后更差/相等的可行候选不覆盖B；转换后更好时保留现有更新行为；当前无可行解时仍能接收可行候选；向量、目标和可行性指标保持一致。这里只提出检查设计，没有执行模拟求解或创建新客户实例。

### 项目侧的最小准入修订，待审批

独立适配的未来版本应在任何业务端点评价之前，额外核对原向量成本点乘、有效info目标、原生总结primal bound，以及已确认可行启动解的目标。若返回向量模型损失高于B且超过原1e−7尺度，或与最终primal bound不一致，应保存原始端点并标`NATIVE_RETURNED_INCUMBENT_INCONSISTENT`，停止后续启动；不能只凭info.valid、value_valid和启动采纳消息将返回接口判为正常。

这道检查只识别并隔离本类异常，不能修复原生向量。不得将`min(B,returned)`当作求解返回结果；B只能作为独立已知基线保留。模型—规范业务值差另列字段，不用它覆盖模型层一致性检查。任何准入规则修订均须先批准，不能追溯修改p06的原判据或结果。

## 6. 交付边界

本目录只有只读复盘、归档线性代数结果、对应现有构建的源码副本和未启用补丁。新增求解、装模、预处理、路线评价、前向、训练和在线搜索均0；没有远端执行、环境变更、提交或推送。p06原件及COMPLETE/UNKNOWN、p05、METHOD_FINAL、12终点、16/5/4/4与全部STOP保持；正式测试关闭、监控PAUSED。
