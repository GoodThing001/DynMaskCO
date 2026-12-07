# 经济界驱动的访问顺序—车辆切分联合优化

状态：**LOCAL_ACCEPTANCE / PREPARED_NOT_AUTHORIZED**。本包为唯一固定版本。380项全部禁用，未连接服务器、未加载权重、未评价真实路线、未创建数值输出或ACTIVE scope。

P固定C实际返回解的切点，只调长度≤4段的内部顺序；E/J在原规范序列的相同连续段排列域内联合优化。E按固定位置顺序精化，J用经济界安排下一条弧，其他排列、缓存、提交、审计与时间规则相同。新J的实际标识是`OFS_J_BOUND`，实际工作器调用`ofs_search`，不调用旧整车分流J分支。

每单元独立运行60秒。前8个B接受机会先执行原C；C正常返回后的全部增量工作计入`min(t_C+0.5秒, 全局截止)`。专项接受路径先完成独立审计，再检查双截止与1e−7 U改善容差，最后写history。未闭合弧不提交中途见证，正常截断保留已接受完整解。同步操作越界如实计时，迟到候选不接受。

## 交付入口

所有文件位于本目录，绝对根为：
`D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/order_flexible_split_prepared_20261108/`

|文件|用途|
|---|---|
|RECIPE.md、recipe_DISABLED.json|最终五臂及固定门槛；机器定义进入实际计划校验|
|MATHEMATICS.md|服务年龄/MST经济界、DAG覆盖、有限域上下界及浮点限制|
|plan_DISABLED.json、matrix_380_DISABLED.csv|38例fold0/train、8300/8301、五臂，共380项新跑；预平衡轮换臂序|
|runtime/ofs_core.py、runtime/ofs_search.py|段内精化、共同C入口、专项双截止接受器|
|runtime/canonical_split_entry.py|实际单次工作器，加载、独立单元、后处理及失败费用|
|runtime/dispatch.py、runtime/finalize_delivery.py|本地唯一调度、退出确认、一次归档回收与最终报告|
|ENTRY_RECOVERY_CONTRACT.md、DEPENDENCY_MAP.json|绝对路径、检查点与载荷依赖、失败和回收合同|
|LOCAL_ACCEPTANCE.json、LOCAL_ACCEPTANCE.md、targeted_acceptance_*.json|人工验收及受影响回归记录|
|BUDGET.md、REQUEST_BUDGET_DISABLED.json、HISTORICAL_COST_BASIS.json|旧实际消耗依据、组合推导、单元/阶段/全局整数上限|
|activity.json|本专项累计准备实耗、未来总余额|
|CONTINUE_DISABLED.txt、EXEC_TOOL_REQUEST_DISABLED.json|未来明确授权后的一次连续执行命令及工具参数|

## 预先判定

每例先平均两个种子的配对差，再对RC、R分别等权，二几何再等权。继续条件全部满足：RC的J−C≥25 U；至少10/15例改善且最差≥−25 U；R的J−C均值不下降；二几何等权J−P和J−E都严格为正；380项、独立审计、费用及原件回收完整。效率单列，不要求J总模块耗时低于E。

完整未通过为`COMPLETE / STOP_FIXED_RECIPE`；完整通过仅为`DEVELOPMENT_CANDIDATE`；缺项、工程错误、审计或费用/回收缺口为`NOT_COMPLETE`。不依据部分矩阵判断收益，不自动改推P/E或扩大候选域。

## 待远端确认

本地验收使用人工接口与文件，验证实际控制分支；真实JAX/Flax与ALNS依赖、共享GPU和单CPU资源、源文件及检查点远端可读性仍为`PENDING`。未来按同一入口一次核验，不以本轮人工结果替代远端资格。C/P/E/J沿用共享GPU推理、单CPU线程口径，ALNS为单CPU且不加载神经检查点，不能称为全部纯CPU。

浮点经济界没有保守认证，只作精化优先级，`gap=UNKNOWN`。E/J的自适应轨迹会分叉，运行级费用差不等于相同状态的严格提速比。25 U是开发实用筛选门槛，不是统计显著性声明。

METHOD_FINAL、12份终点、基础16/5/4/4及旧STOP保持原身份。正式测试关闭，监控PAUSED，无提交或推送。本轮准备完成即停止。
