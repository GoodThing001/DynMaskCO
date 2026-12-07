# 动作收益校准T1＋T2：本次执行结果

**T1：PASS，21项无数据测试通过。T2：NOT_STARTED_SSH_CHANNEL_TIMEOUT；数值准入NOT_COMPLETE。**

SSH连接后，在请求第一个远端执行通道时出现 `SSHException: Timeout opening channel.`。异常位于身份选择命令发送之前；未上传载荷，未运行远端预检、资源准入或T2工作器。主数值作业启动0次，未自动重试。

这不是校准模型的数值负结果，也不能判为通过。阶段B原STOP_PHASE_B_RULE保持；MASKCO改进项目没有据此结束。

## 实现与无数据测试

新增实现位于扩展目录：

- `scripts/static_profit/action_utility_calibration.py`：原五维特征、实例／上下文／客户集合等权的中心化均方误差、固定0.01正则、10U目标尺度、四个留一实例映射，以及包含归档合法singleton的动作遗憾。
- `scripts/static_profit/action_calibration_admission.py`：仅四例train的T2工作器，16次前向、12次拟合、900秒总保护和加载／JIT／前向300秒上限。禁止路线评价、初解、搜索及优化器更新。
- `scripts/tests/test_action_utility_calibration.py`：显式白名单 `CalibrationTests`，21项数学／接口／范围／截止测试。
- `tools/action_calibration_study.py`：独立目录的一次部署与回收入口；本次在上传前停止。

测试覆盖五维计算、原可见邻接而非删除后捷径邻接、遮蔽标记与timestep、输入无训练标签、singleton同时进入oracle和短名单、已有位置遗憾的缺失分母、稳定平分、留一参数及标准化隔离、跨目标映射拒绝、去H消融、固定正则解的梯度校核、空方差、16次前向计数和假时钟边界。测试未读取真实实例、权重或调用模型。

通用 `partial_batch` 会调用源完整解评价，不能用于本次T2。新增纯输入函数按基础16通道和原可见边规则构造网络输入；动作特征使用当前可见部分路线，所有候选真值及singleton均只读归档，不调用路线评价器。本实现及实际ZIP的远端导入资格尚未完成验证。

## 固定参数与目标实例映射

|目标实例|C／N／A允许拟合与标准化的实例|实际参数／标准化统计|
|---|---|---|
|r101|r201、rc101、rc201|未生成|
|r201|r101、rc101、rc201|未生成|
|rc101|r101、r201、rc201|未生成|
|rc201|r101、r201、rc101|未生成|

C为真实ΔU标签，N为集合内固定种子54000打乱标签，A去掉H维。共四个主排序器与八个消融，计划拟合12次；没有全数据重拟合，也没有可部署的最终排序器。固定定义及实际缺失状态见 `target_mapping.json`。

唯一拟读检查点是原清单的f0_r0、seed2000、1440步。只读取了其本地元数据身份，没有读取权重／优化器二进制，没有使用旧dev09的H_priority冒充f0_r0输出。

## 数量、指标与资源

|项目|本次实际|
|---|---|
|本地无数据测试|21项通过|
|部署尝试|1次；SSH执行通道超时|
|上传／远端预检／资源准入|0／0／0次|
|T2主作业启动|0次|
|模型权重加载／前向／线性拟合|0／0／0次|
|新动作／路线评价／搜索／神经更新|0／0／0／0|
|H、C、N、A逐实例数值指标|未测量，均为NA；不填0|
|准入门槛判定|NOT_COMPLETE，既不能PASS也不能认定数值STOP|
|实际GPU UUID、显存、RAM、磁盘和共享负载|未取得快照；不推定资源充足或不足|
|T2数值阶段／加载前向耗时|未启动，不作为已测耗时|

部署命令预定CPU3，资源选择命令没有成功发送；没有可证明已运行的远端自有作业树。网络等待不计入尚未开始的900秒T2阶段。部署等待单列于机器报告，不解释为模型计算时间。

原门槛保持：H平均动作遗憾>0.4U；C较同次H下降至少20%且至少0.4U，至少3/4实例下降，无可行短名单集合数不增加。oracle和短名单均包含归档合法singleton；已有位置遗憾、最佳位置覆盖及无可行短名单数另列。没有改变门槛或放宽缺失处理。

## 原件与结束状态

`authorization.json`、`T1_local_tests.json`、`deployment_failure.json`为本次原始记录；`failure_trace.log`保存本地部署异常栈。`report_summary.json`区分部署尝试、主启动和数值缺失；源码与本次材料另存独立ZIP及逐件摘要，未覆盖历史封存。

已执行命令：

```powershell
python -B -m unittest -v test_action_utility_calibration.CalibrationTests
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_study.py execute
```

前者在仅扩展static_profit和tests路径下运行，未使用通用discover。后者已消耗本次部署尝试，不能照抄重跑。没有执行status/pull，也没有以新连接补做资源探测。

按失败零自动重试结束本次尝试。恢复须另行明确授权并保留当前原件；没有启动64项搜索或4小时全流程。METHOD_FINAL、12份1440步终点、基础预算16/5/4/4及既有STOP保持，validation、正式测试、CPU资格和108项继续关闭，监控PAUSED，未提交或推送。

